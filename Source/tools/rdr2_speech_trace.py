#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""RDR2 随机事件「台词调用链」求解器（2026-11-30）。

背景
----
旧版 `rdr2_speech_link.py` 只抓 `joaat("SPEECH_PARAMS_...")` 同一行里的**字符串字面量**，
于是把

    func_31(ped, player, func_30("AGGRO"), ..., joaat("SPEECH_PARAMS_BEAT_SPOKEN_CLEAR"), ...)

里的 `"AGGRO"` 当成 speech name（真正的名字是运行时拼出来的
`RE_IR_LWL_V1_AGGRO`），造成 3,641 条 "no-yldb-key"。

本工具做的是**符号求值**：
  1. 找 speech sink：函数体里调用 `_CREATE_NEW_SCRIPTED_PED_AMBIENT_SPEECH`
     / `_PLAY_AMBIENT_SPEECH*` / `PLAY_PED_AMBIENT_SPEECH_NATIVE` 的函数；
  2. 从 sink 的 char* 参数反向追调用者（passthrough wrapper，如 func_31）；
  3. 在真正传值的那一层解析名字表达式：
       - 字面量
       - 构造器（`strcpy_s(...,"RE_")` + `strcat_s` 序列，如 func_164/func_497）
       - 选择器（`switch (...) { case N: return func_164("IR","LWL",sParam0,1); }`，如 func_30）
       - 局部变量 / 字符串数组的最近一次赋值
  4. 展开 `_V{1,2,3}` / `_ALL` 与上下文，得到**运行时真正的 speech name**；
  5. 记录调用点行号、所在函数、最近的分支标签（case/if），以及参数 hash。

输出
----
  export/story/beat_speech_trace.csv   一行一个「调用点 × 候选名字」
  export/story/beat_speech_trace.json  同上，带 expr / 分支 / 构造链
  export/story/speech_trace_stats.json 覆盖统计
"""
import argparse
import collections
import csv
import glob
import json
import os
import re
import sys

ROOT = os.environ.get('RDR2_ROOT') or r'D:/BrainMaker/大镖客2解包分析'
BEATS = os.path.join(ROOT, '大镖客2随机事件分析', '01_原材料', '01_游戏脚本')
OUT = os.path.join(ROOT, 'export', 'story')
DOSSIER = os.path.join(OUT, 'beats_dossier.csv')
LUA = os.path.join(ROOT, 'raw', 'story', 'speech', 'audio_banks.lua')
if not os.path.exists(LUA):
    LUA = os.path.join(ROOT, '_scratch', 'speech', 'audio_banks.lua')

SINK_NATIVES = (
    '_CREATE_NEW_SCRIPTED_PED_AMBIENT_SPEECH',
    '_PLAY_AMBIENT_SPEECH1',
    '_PLAY_AMBIENT_SPEECH_WITH_VOICE_PARAMS',
    'PLAY_PED_AMBIENT_SPEECH_NATIVE',
    '_PLAY_SOUND_FROM_SCRIPTED_PED_AMBIENT_SPEECH',
)

FUNC_SIG = re.compile(
    r'^(?P<ret>void|int|bool|float|char\s*\*|char\s*\[\s*\]|char\s*\[\d+\]|var|struct<[^>]+>)\s+'
    r'(?P<name>func_\d+|__SCRIPT)\s*\((?P<params>[^)]*)\)', re.M)

CASE_RE = re.compile(r'^\s*case\s+([^:]+):', re.M)
IF_RE = re.compile(r'^\s*(?:else\s+)?if\s*\((.+)\)\s*$', re.M)


# ---------------------------------------------------------------- 基础解析

class Func:
    __slots__ = ('name', 'start', 'end', 'params', 'body', 'name_idx', 'line')

    def __init__(self, name, start, end, params, body, line):
        self.name = name
        self.start = start
        self.end = end
        self.params = params          # [(type, name)]
        self.body = body
        self.line = line
        self.name_idx = None
        for i, (t, _n) in enumerate(params):
            if 'char' in t and '*' in t:
                self.name_idx = i
                break
        if self.name_idx is None:
            # 结构体式 sink（如 PLAY_PED_AMBIENT_SPEECH_NATIVE(ped,&struct)）没有 char* 形参，
            # 名字在 var/struct 形参指向的结构里；由调用点的 &struct 字段解析补上。
            for i, (t, _n) in enumerate(params):
                if 'var' in t or 'struct' in t:
                    self.name_idx = i
                    break


def split_top(s, sep=','):
    out, depth, cur = [], 0, []
    for ch in s:
        if ch in '([{':
            depth += 1
        elif ch in ')]}':
            depth -= 1
        if ch == sep and depth == 0:
            out.append(''.join(cur).strip())
            cur = []
        else:
            cur.append(ch)
    if ''.join(cur).strip():
        out.append(''.join(cur).strip())
    return out


def parse_funcs(text):
    funcs = {}
    for m in FUNC_SIG.finditer(text):
        i = text.find('{', m.end())
        if i < 0:
            continue
        depth = 0
        end = None
        for j in range(i, len(text)):
            if text[j] == '{':
                depth += 1
            elif text[j] == '}':
                depth -= 1
                if depth == 0:
                    end = j + 1
                    break
        if end is None:
            continue
        params = []
        for p in split_top(m.group('params')):
            p = p.strip()
            if not p or p == 'void':
                continue
            mm = re.match(r'(.+?)([A-Za-z_]\w*)$', p)
            if not mm:
                continue
            params.append((mm.group(1).strip(), mm.group(2)))
        line = text.count('\n', 0, m.start()) + 1
        funcs[m.group('name')] = Func(m.group('name'), m.start(), end, params,
                                      text[m.start():end], line)
    return funcs


def calls_in(body, callee):
    """返回 [(arg_list, offset_in_body)]，只匹配完整 token。"""
    out = []
    pat = re.compile(r'(?<![A-Za-z0-9_])' + re.escape(callee) + r'\s*\(')
    for m in pat.finditer(body):
        i = body.find('(', m.start())
        depth = 0
        for j in range(i, len(body)):
            if body[j] == '(':
                depth += 1
            elif body[j] == ')':
                depth -= 1
                if depth == 0:
                    out.append((split_top(body[i + 1:j]), m.start()))
                    break
    return out


def strip_comments(s):
    s = re.sub(r'/\*.*?\*/', '', s, flags=re.S)
    s = re.sub(r'//[^\n]*', '', s)
    return s.strip()


def line_of(body, off):
    return body.count('\n', 0, off) + 1


# ---------------------------------------------------------------- 构造器

def detect_constructor(func):
    """识别 RE_ 拼接构造器，返回 (parts, has_version_branch)。

    parts 里 `{i}` 是第 i 个形参，`{V}` 是版本分支（渲染成 `_V1` 或 `_ALL`）。
    期望：['RE_', '{0}', '_', '{1}', '{V}', '_', '{2}']
    """
    b = func.body
    if 'strcpy_s' not in b or '"RE_"' not in b or 'strcat_s' not in b:
        return None
    parts = []
    # strcpy_s 只用来建临时缓冲区映射
    tmp = {}
    for m in re.finditer(r'strcpy_s\s*\(\s*&(\w+)\s*,\s*\d+\s*,\s*([^)]+)\)', b):
        tmp[m.group(1)] = strip_comments(m.group(2))
        if strip_comments(m.group(2)) == '"RE_"':
            parts.append('RE_')
    has_ver = False
    for m in re.finditer(r'strcat_s\s*\([^,]+,\s*\d+\s*,\s*([^)]+)\)', b):
        tok = strip_comments(m.group(1))
        if tok.startswith('&'):
            tok = tmp.get(tok[1:].strip(), '')
            if not tok:
                continue
        if tok.startswith('"') and tok.endswith('"'):
            lit = tok[1:-1]
            if lit == '_V':
                parts.append('{V}')
                has_ver = True
            elif lit == '_ALL':
                continue
            else:
                parts.append(lit)
        else:
            for i, (_t, n) in enumerate(func.params):
                if tok == n:
                    parts.append('{%d}' % i)
                    break
    return parts, has_ver


def render_constructor(ctor, args, versions):
    parts, has_ver = ctor
    # 严格模式：所有 {i} 必须是字符串字面量，否则运行时名字不可静态确定，跳过。
    subs = {}
    for p in parts:
        if p.startswith('{') and p.endswith('}') and p != '{V}':
            idx = int(p[1:-1])
            a = strip_comments(args[idx]) if idx < len(args) else ''
            if not (a.startswith('"') and a.endswith('"')):
                return []
            subs[p] = a[1:-1]
    variants = []
    if has_ver:
        for v in versions:
            variants.append('_V%d' % v)
        variants.append('_ALL')
    else:
        variants.append('')
    out = []
    for vtxt in variants:
        s = ''
        for p in parts:
            if p == '{V}':
                s += vtxt
            elif p in subs:
                s += subs[p]
            else:
                s += p
        out.append(s)
    return out


# ---------------------------------------------------------------- 选择器

def detect_selector(func):
    """switch (...) { case N: return EXPR; } → [(case, expr, offset)]"""
    b = func.body
    if 'switch' not in b or 'return' not in b:
        return None
    items = []
    for m in re.finditer(r'case\s+([^:]+):(.*?)(?=case\s+[^:]+:|\})', b, re.S):
        case = m.group(1).strip()
        chunk = m.group(2)
        for r in re.finditer(r'return\s+([^;]+);', chunk):
            items.append((case, strip_comments(r.group(1)), m.start()))
    return items or None


# ---------------------------------------------------------------- 求值

class Resolver:
    def __init__(self, funcs):
        self.funcs = funcs
        self.ctors = {}
        self.selectors = {}
        for n, f in funcs.items():
            c = detect_constructor(f)
            if c:
                self.ctors[n] = c
            s = detect_selector(f)
            if s:
                self.selectors[n] = s

    def resolve_expr(self, expr, caller, depth=0, pos=None):
        """→ [(name, chain, case)]；pos = 调用点在 caller.body 内的偏移（用于取最近一次赋值）。"""
        if depth > 6:
            return []
        expr = strip_comments(expr).strip()
        if not expr:
            return []
        if expr.startswith('"') and expr.endswith('"'):
            return [(expr[1:-1], [], '')]
        m = re.match(r'^(func_\d+)\s*\((.*)\)$', expr, re.S)
        if m:
            fn, argstr = m.group(1), m.group(2)
            args = split_top(argstr)
            if fn in self.ctors:
                names = render_constructor(self.ctors[fn], args, [1, 2, 3])
                return [(n, ['%s(%s)' % (fn, argstr.strip())], '') for n in names]
            if fn in self.selectors and fn in self.funcs:
                out = []
                f = self.funcs[fn]
                items = self.selectors[fn]
                a0 = strip_comments(args[0]) if args else ''
                if re.fullmatch(r'-?\d+', a0):
                    hit = [it for it in items if it[0] == a0]
                    if hit:
                        items = hit
                for case, rexpr, roff in items:
                    sub = rexpr
                    for i, (_t, pn) in enumerate(f.params):
                        if i < len(args):
                            sub = re.sub(r'\b' + re.escape(pn) + r'\b', args[i], sub)
                    for n, ch, _ in self.resolve_expr(sub, f, depth + 1, roff):
                        out.append((n, ['%s[case %s]' % (fn, case)] + ch, case))
                return out
            f = self.funcs.get(fn)
            # 带参 passthrough 包装器：函数体只有一个 return <func_M(...)>，把形参代进去再解析。
            # 025 的 func_61(sParam0,iParam1) -> func_194("DJ","VAL",sParam0,iVar0) 就靠这条。
            if f:
                rets = [m for m in re.finditer(r'return\s+([^;]+);', f.body)]
                if len(rets) == 1:
                    ret = strip_comments(rets[0].group(1)).strip()
                    if re.match(r'^func_\d+\s*\(', ret):
                        sub = ret
                        for i, (_t, pn) in enumerate(f.params):
                            if i < len(args):
                                sub = re.sub(r'\b' + re.escape(pn) + r'\b', args[i], sub)
                        if sub != expr:
                            return [(n, [fn + '(...)'] + ch, '')
                                    for n, ch, _ in self.resolve_expr(sub, f, depth + 1, rets[0].start())]
            if f and not args:
                out = []
                for r in re.finditer(r'return\s+([^;]+);', f.body):
                    for n, ch, _ in self.resolve_expr(r.group(1), f, depth + 1, r.start()):
                        out.append((n, [fn + '()'] + ch, ''))
                return out
            return []
        if re.match(r'^[A-Za-z_]\w*(\[[^\]]+\])?(\.f_\d+)?$', expr):
            if caller:
                pat = re.compile(r'(?m)^\s*' + re.escape(expr) + r'\s*=\s*([^;]+);')
                assigns = [a for a in pat.finditer(caller.body)
                           if pos is None or a.start() < pos]
                if assigns:
                    return self.resolve_expr(assigns[-1].group(1), caller, depth + 1,
                                             assigns[-1].start())
                for f in self.funcs.values():
                    al = [a for a in pat.finditer(f.body) if pos is None or a.start() < pos]
                    if al:
                        return self.resolve_expr(al[-1].group(1), f, depth + 1, al[-1].start())
        return []


def nearest_branch(body, off):
    """返回 (branch_label, branch_line, case_label, if_label)。

    case：调用点之前最近的 `case N:`，且中间没有 `break;`（近似判断是否还在该 case 内）。
    if：调用点之前 30 行内最近的 `if (...)`。
    """
    case_label = ''
    case_line = 0
    for m in CASE_RE.finditer(body, 0, off):
        case_label = m.group(1).strip()
        case_line = line_of(body, m.start())
    if case_label:
        seg = body[body.rfind('case ', 0, off):off]
        if 'break;' in seg or 'return' in seg:
            case_label = ''
    if_label = ''
    if_line = 0
    for m in IF_RE.finditer(body, 0, off):
        ln = line_of(body, m.start())
        if line_of(body, off) - ln <= 30:
            if_label = m.group(1).strip()[:120]
            if_line = ln
    if case_label:
        return 'case %s' % case_label, case_line, case_label, if_label
    if if_label:
        return 'if (%s)' % if_label, if_line, '', if_label
    return '', 0, '', ''


# ---------------------------------------------------------------- 主流程

def extract_file(path):
    text = open(path, encoding='utf-8', errors='replace').read()
    funcs = parse_funcs(text)
    res = Resolver(funcs)
    rows = []
    sink_names = [n for n, f in funcs.items()
                  if any(s in f.body for s in SINK_NATIVES) and f.name_idx is not None]
    for sink in sink_names:
        sf = funcs[sink]
        idx = sf.name_idx
        seen = set()
        stack = [(sink, idx, 0, [])]
        while stack:
            target, argidx, depth, chain = stack.pop()
            if depth > 5:
                continue
            if target not in funcs:
                continue
            for other in funcs.values():
                if other.name == target:
                    continue
                for args, off in calls_in(other.body, target):
                    if argidx >= len(args):
                        continue
                    expr = strip_comments(args[argidx])
                    key = (other.name, off)
                    if key in seen:
                        continue
                    seen.add(key)
                    # 结构体包装器：func_661(ped,&sVar0) 这类把名字放进 &struct 的调用，
                    # 取该结构里**唯一**的字符串字段赋值（字面量或 char* 形参），再按 passthrough 追。
                    addr = re.match(r'^&\s*\(?\s*(\w+)\s*\)?$', expr)
                    if addr:
                        base = addr.group(1)
                        fields = re.findall(r'\b' + re.escape(base) + r'\.f_(\d+)\s*=\s*([^;]+);', other.body)
                        ctypes = {pn: t for t, pn in other.params}
                        str_like = []
                        for _idx, val in fields:
                            val = strip_comments(val).strip()
                            if val.startswith('"') and val.endswith('"'):
                                str_like.append(val)
                            elif re.fullmatch(r'\w+', val) and 'char' in ctypes.get(val, '') and '*' in ctypes.get(val, ''):
                                str_like.append(val)
                        if len(str_like) == 1:
                            expr = str_like[0]
                    passthrough = None
                    for i, (_t, pn) in enumerate(other.params):
                        if expr == pn:
                            passthrough = i
                            break
                    if passthrough is not None:
                        stack.append((other.name, passthrough, depth + 1,
                                      chain + [other.name]))
                        continue
                    names = res.resolve_expr(expr, other, pos=off)
                    if not names:
                        continue
                    branch, bline, case_label, if_label = nearest_branch(other.body, off)
                    abs_line = other.line + line_of(other.body, off) - 1
                    call_line = other.body.splitlines()[line_of(other.body, off) - 1]
                    pm = re.search(r'joaat\("(SPEECH_PARAMS_[A-Z0-9_]+)"\)', call_line)
                    params = pm.group(1) if pm else ''
                    ctxm = re.findall(r'"([A-Z0-9_]+)"', expr)
                    context = ctxm[-1] if ctxm else ''
                    speaker = args[0] if args else ''
                    for name, ch, case in names:
                        rows.append({
                            'line': abs_line,
                            'function': other.name,
                            'sink': sink,
                            'expr': expr[:200],
                            'name': name,
                            'context': context,
                            'params': params,
                            'speaker': speaker[:80],
                            'chain': ' -> '.join(chain + [other.name]),
                            'case': case or case_label,
                            'branch': branch,
                            'branch_line': other.line + bline - 1 if bline else 0,
                            'if_cond': if_label,
                        })
    return funcs, rows


def load_dossier():
    d = {}
    if not os.path.exists(DOSSIER):
        return d
    with open(DOSSIER, encoding='utf-8-sig', newline='') as f:
        for r in csv.DictReader(f):
            d[os.path.splitext(r['script'])[0]] = r
    return d


def load_yldb_index():
    idx = {}
    p = os.path.join(OUT, 'yldb_index.csv')
    if not os.path.exists(p):
        return idx
    with open(p, encoding='utf-8-sig', newline='') as f:
        for r in csv.DictReader(f):
            try:
                idx[int(r['key'], 16)] = (r['bank'], r['en'], r['zh'])
            except ValueError:
                pass
    return idx


def load_audio_names():
    names = {}
    if not os.path.exists(LUA):
        return names
    t = open(LUA, encoding='utf-8', errors='replace').read()
    for m in re.finditer(r'\["([A-Za-z0-9_]+)"\]\s*=\s*\{(.*?)\n\t\}', t, re.S):
        bank, body = m.group(1), m.group(2)
        for n in re.findall(r'"([A-Za-z0-9_]+)"', body):
            names.setdefault(n, bank)
    return names


def joaat(s):
    h = 0
    for ch in s.lower():
        h = (h + ord(ch)) & 0xFFFFFFFF
        h = (h + (h << 10)) & 0xFFFFFFFF
        h ^= h >> 6
    h = (h + (h << 3)) & 0xFFFFFFFF
    h ^= h >> 11
    h = (h + (h << 15)) & 0xFFFFFFFF
    return h


def variants(name):
    out = [name]
    for g in ('M', 'F'):
        for i in range(1, 10):
            out.append('%s_%s_%02d' % (name, g, i))
    for i in range(1, 10):
        out.append('%s_%02d' % (name, i))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--beat', default='', help='只跑一个 beat（不带 .c）')
    ap.add_argument('--json', action='store_true', help='只输出 JSON')
    ap.add_argument('--check', action='store_true', help='自检并退出')
    args = ap.parse_args(argv)

    beats = sorted(glob.glob(os.path.join(BEATS, 'beat_*.c')))
    if args.beat:
        beats = [p for p in beats if os.path.basename(p)[:-2] == args.beat]
    dossier = load_dossier()
    yldb = load_yldb_index()
    audio = load_audio_names()

    all_rows = []
    stats = collections.Counter()
    per_beat = {}
    for p in beats:
        beat = os.path.basename(p)[:-2]
        funcs, rows = extract_file(p)
        stats['scripts'] += 1
        stats['raw_calls'] += len(rows)
        for r in rows:
            r['beat'] = beat
            r['type_zh'] = dossier.get(beat, {}).get('type_zh', '')
            txt = yldb.get(joaat(r['name']))
            aud = audio.get(r['name'])
            if not txt:
                for v in variants(r['name']):
                    txt = yldb.get(joaat(v))
                    if txt:
                        r['name_variant'] = v
                        break
            if not aud:
                for v in variants(r['name']):
                    if v in audio:
                        aud = audio[v]
                        r['audio_variant'] = v
                        break
            r['text'] = txt[1] if txt else ''
            r['text_bank'] = txt[0] if txt else ''
            # 非 RE_ 的通用 bark 与 yldb 键的同名碰撞不是字幕证据（实测全部对不上语义），剔除
            if not r['name'].startswith('RE_'):
                r['text'] = ''
                r['text_bank'] = ''
            r['audio_bank'] = aud or ''
            all_rows.append(r)
        per_beat[beat] = len(rows)
        if rows:
            print('%-40s %4d calls' % (beat, len(rows)), flush=True)

    os.makedirs(OUT, exist_ok=True)
    suffix = '' if not args.beat else '_' + args.beat
    # 同一调用点 × 同一名字只留一条（不同 sink 路径会重复）
    uniq = {}
    for r in all_rows:
        uniq.setdefault((r['beat'], r['line'], r['name']), r)
    all_rows = list(uniq.values())
    # 只留能当 speech name 的串：全大写/数字/下划线
    name_ok = re.compile(r'^[A-Z0-9_]{4,}$')
    all_rows = [r for r in all_rows if name_ok.match(r['name'])]
    cols = ['beat', 'type_zh', 'line', 'function', 'branch', 'branch_line', 'case',
            'if_cond', 'expr', 'context', 'params', 'speaker', 'name', 'name_variant',
            'audio_bank', 'audio_variant', 'text_bank', 'text', 'sink', 'chain']
    with open(os.path.join(OUT, 'beat_speech_trace%s.csv' % suffix), 'w',
              encoding='utf-8-sig', newline='') as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction='ignore')
        w.writeheader()
        for r in sorted(all_rows, key=lambda x: (x['beat'], x['line'])):
            w.writerow(r)
    with open(os.path.join(OUT, 'beat_speech_trace%s.json' % suffix), 'w', encoding='utf-8') as f:
        json.dump(all_rows, f, ensure_ascii=False, indent=1)

    # 按调用点归并（一行一个 call site，名字用 | 连接）
    groups = collections.OrderedDict()
    for r in sorted(all_rows, key=lambda x: (x['beat'], x['line'], x['name'])):
        k = (r['beat'], r['line'], r['function'], r['expr'], r['params'])
        g = groups.setdefault(k, {
            'beat': r['beat'], 'type_zh': r['type_zh'], 'line': r['line'],
            'function': r['function'], 'branch': r['branch'],
            'branch_line': r['branch_line'], 'context': r['context'],
            'params': r['params'], 'speaker': r['speaker'], 'expr': r['expr'],
            'names': [], 'audio_banks': [],
        })
        g['names'].append(r['name'])
        if r['audio_bank'] and r['audio_bank'] not in g['audio_banks']:
            g['audio_banks'].append(r['audio_bank'])
    with open(os.path.join(OUT, 'beat_speech_callsites%s.csv' % suffix), 'w',
              encoding='utf-8-sig', newline='') as f:
        w = csv.writer(f)
        w.writerow(['beat', 'type_zh', 'line', 'function', 'branch', 'branch_line',
                    'context', 'params', 'speaker', 'expr', 'n_names', 'names',
                    'audio_banks'])
        for g in sorted(groups.values(), key=lambda x: (x['beat'], x['line'])):
            w.writerow([g['beat'], g['type_zh'], g['line'], g['function'], g['branch'],
                        g['branch_line'], g['context'], g['params'], g['speaker'],
                        g['expr'], len(g['names']), '|'.join(g['names']),
                        '|'.join(g['audio_banks'])])

    by_name = collections.Counter(r['name'] for r in all_rows)
    summary = {
        'scripts': stats['scripts'],
        'call_rows': len(all_rows),
        'call_sites': len(groups),
        'distinct_names': len(by_name),
        'with_text': sum(1 for r in all_rows if r['text']),
        'with_audio_bank': sum(1 for r in all_rows if r['audio_bank']),
        'beats': len([k for k, v in per_beat.items() if v]),
        'top_names': by_name.most_common(20),
    }
    if not args.beat:
        with open(os.path.join(OUT, 'speech_trace_stats.json'), 'w', encoding='utf-8') as f:
            json.dump(summary, f, ensure_ascii=False, indent=1)
    print('TOTAL calls=%d distinct=%d text=%d audio=%d beats=%d'
          % (len(all_rows), len(by_name), summary['with_text'],
             summary['with_audio_bank'], summary['beats']))
    print('top:', by_name.most_common(10))
    if args.check:
        bad = [r for r in all_rows if not r['name'] or not r['line'] or not r['function']]
        print('CHECK', 'PASS' if not bad else 'FAIL %d' % len(bad))
        return 0 if not bad else 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
