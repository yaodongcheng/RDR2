#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""RDR2 说话函数 → 本地化字幕 对应关系求解器（2026-11-28 实测口径）。

已证实的链路（本脚本实现的就是这条）：

    脚本 speech name（字符串，如 "BRT3_RIDEBANTER_1" / "RE_TWW_RHD_V3_CALLOVER"）
        │  joaat()
        ▼
    yldb hash 键  ──►  .yldb 里的英文/中文台词
        ▲
        │  x64/audio/conversations*.rpf 里的 .ymt 提供 [lineId, speechName] 明文对
        │  （行 ID 如 REDJ_AAAA；音频 wave 名 = lineID + "_01"）

用法：
    python -X utf8 tools/rdr2_speech_link.py index     # 建 yldb + conversations 索引（缓存）
    python -X utf8 tools/rdr2_speech_link.py beats     # 抽 116 个 beat 的说话函数调用点
    python -X utf8 tools/rdr2_speech_link.py link      # 合并成对应表 + 覆盖率报告
    python -X utf8 tools/rdr2_speech_link.py all       # 上面三步一次跑完

输入：
    raw/story/lang/american/*.yldb          （由 data_0.rpf → data/lang/american_rel.rpf 解出）
    raw/story/lang/chinesesimp/*.yldb       （同上，简体中文）
    raw/story/conversations/**/*.ymt        （由 x64/audio/conversations*.rpf 解出）
    大镖客2随机事件分析/01_原材料/01_游戏脚本/beat_*.c

输出（都在 export/story/ 下）：
    yldb_index.csv               ｜ bank,key,en,zh
    conversation_lines.csv       ｜ conv,line_id,speech_name,bank,key,en,zh
    beat_speech_calls.csv        ｜ beat,line,enclosing,speaker,speech_name,params,bank,key,en,zh,status
    speech_link_report.md        ｜ 覆盖率与结论
"""
import argparse
import collections
import csv
import glob
import json
import os
import re
import struct
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LANG_EN = os.path.join(ROOT, 'raw', 'story', 'lang', 'american')
LANG_ZH = os.path.join(ROOT, 'raw', 'story', 'lang', 'chinesesimp')
CONV = os.path.join(ROOT, 'raw', 'story', 'conversations')
BEATS = os.path.join(ROOT, '大镖客2随机事件分析', '01_原材料', '01_游戏脚本')
OUT = os.path.join(ROOT, 'export', 'story')

BASE = 0x50000000

LINE_ID_RE = re.compile(r'^[A-Z0-9]{3,6}_[A-Z]{4}$')
STR_RE = re.compile(rb'[\x20-\x7e]{4,}')


def joaat(name):
    h = 0
    for ch in name.lower():
        h = (h + ord(ch)) & 0xFFFFFFFF
        h = (h + (h << 10)) & 0xFFFFFFFF
        h ^= h >> 6
    h = (h + (h << 3)) & 0xFFFFFFFF
    h ^= h >> 11
    h = (h + (h << 15)) & 0xFFFFFFFF
    return h


# ---------------------------------------------------------------- yldb

def parse_yldb(data):
    """yldb → {hash: text}。结构：16 字节表项 (hash,0,node_ptr,0)，node+0x20=str_ptr, +0x28=len。"""
    n = len(data)
    out = {}
    for off in range(0, n - 16, 4):
        h = struct.unpack_from('<I', data, off)[0]
        if h == 0 or h in out:
            continue
        p1 = struct.unpack_from('<I', data, off + 4)[0]
        node = struct.unpack_from('<I', data, off + 8)[0]
        p2 = struct.unpack_from('<I', data, off + 12)[0]
        if p1 or p2 or not (BASE <= node < BASE + n):
            continue
        k = node - BASE
        if k + 0x30 > n:
            continue
        sp = struct.unpack_from('<I', data, k + 0x20)[0]
        ln = struct.unpack_from('<I', data, k + 0x28)[0]
        if not (BASE <= sp < BASE + n) or ln == 0 or ln > 200000:
            continue
        s = sp - BASE + 0x10
        if s + ln > n:
            continue
        raw = data[s:s + ln].lstrip(b'\x00').rstrip(b'\x00')
        out[h] = raw.decode('utf-8', 'replace')
    return out


def load_yldb_dir(path):
    idx = {}
    if not os.path.isdir(path):
        return idx
    for fn in sorted(os.listdir(path)):
        if not fn.endswith('.yldb'):
            continue
        idx[fn] = parse_yldb(open(os.path.join(path, fn), 'rb').read())
    return idx


# ---------------------------------------------------------------- conversations

def ymt_strings(data):
    """取 .ymt 里 NUL 结尾的可打印串（yldb/ped 名字都在这张表里）。"""
    out = []
    for m in STR_RE.finditer(data):
        s = m.group().decode('ascii', 'ignore').strip()
        if s and not s.startswith('ppp') and not s.startswith('PSIN'):
            out.append(s)
    return out


def conv_pairs(data):
    """配对 [lineId, speechName]：字符串表里某个行 ID 后面跟的 1~3 个非行 ID 串。

    实测布局：`REDJ_AAAA\\0REDJ_CNV_A_1\\0MUD3_ICAA\\0MUD3_STORE_YMD2_1\\0…`
    （有时一行会连着 2 个名字，所以往后看最多 3 个；遇下一个行 ID 即停。）
    """
    ss = ymt_strings(data)
    pairs = []
    for i, s in enumerate(ss):
        if not LINE_ID_RE.match(s):
            continue
        for j in range(i + 1, min(i + 4, len(ss))):
            if LINE_ID_RE.match(ss[j]):
                break
            if len(ss[j]) >= 6:
                pairs.append((s, ss[j]))
    return pairs


# ---------------------------------------------------------------- beats

ARR_ASSIGN = re.compile(r'(sLocal_\d+)\[(\d+)\s*(?:/\*\d+\*/)?\]\s*=\s*"([^"]+)"')
VAR_LIT = re.compile(r'^\s*(\w+)\s*=\s*"([^"]*)"\s*;')
VAR_ARR = re.compile(r'^\s*(\w+)\s*=\s*(sLocal_\d+)\[(\d+)\s*(?:/\*\d+\*/)?\]\s*;')
CALL_LINE = re.compile(r'joaat\("SPEECH_PARAMS_([A-Z0-9_]+)"\)')
STR_LIT = re.compile(r'"([^"]*)"')
FUNC_DEF = re.compile(r'^(?:void|int|bool|float|Vector3|char\*|var|struct<[^>]+>)\s+(func_\d+)\s*\(')
CALLEE_AT = re.compile(r'((?:[A-Z][A-Z0-9_]*::)?(?:func_\d+|_[A-Z0-9_]+|[A-Z][A-Z0-9_]{3,}))\s*\(')


def split_args(s):
    """按顶层逗号切参数。"""
    out, depth, cur = [], 0, []
    for ch in s:
        if ch in '([{':
            depth += 1
        elif ch in ')]}':
            depth -= 1
        if ch == ',' and depth == 0:
            out.append(''.join(cur).strip())
            cur = []
        else:
            cur.append(ch)
    if ''.join(cur).strip():
        out.append(''.join(cur).strip())
    return out


def call_arg0(line, callee_start):
    """从 callee 的 '(' 起配对括号，取第一个实参。"""
    i = line.find('(', callee_start)
    if i < 0:
        return ''
    depth = 0
    for j in range(i, len(line)):
        if line[j] == '(':
            depth += 1
        elif line[j] == ')':
            depth -= 1
            if depth == 0:
                args = split_args(line[i + 1:j])
                return args[0] if args else ''
    return ''


def extract_speech_calls(path):
    txt = open(path, encoding='utf-8', errors='replace').read()
    lines = txt.split('\n')
    arr = {}
    arr_all = {}
    for m in ARR_ASSIGN.finditer(txt):
        arr_all[(m.group(1), int(m.group(2)))] = m.group(3)
    arr.update(arr_all)          # 先给全量兜底，顺序扫描时再按"最近一次赋值"覆盖
    env = {}
    funcs = []
    for i, ln in enumerate(lines):
        m = FUNC_DEF.match(ln)
        if m:
            funcs.append((i, m.group(1)))
    funcs.sort()

    def enclosing(idx):
        name = ''
        for li, fn in funcs:
            if li <= idx:
                name = fn
            else:
                break
        return name

    calls = []
    for i, ln in enumerate(lines):
        m = CALL_LINE.search(ln)
        if not m:
            # 仍要跟踪赋值
            ma = ARR_ASSIGN.search(ln)
            if ma:
                arr[(ma.group(1), int(ma.group(2)))] = ma.group(3)
            mv = VAR_LIT.match(ln)
            if mv:
                env[mv.group(1)] = mv.group(2)
            else:
                mv = VAR_ARR.match(ln)
                if mv:
                    env[mv.group(1)] = arr.get((mv.group(2), int(mv.group(3))), '')
            continue
        params = 'SPEECH_PARAMS_' + m.group(1)
        # 找调用点（行内最后一个 SPEECH_PARAMS 之前的 '('，回溯到函数名）
        pos = ln.rfind('joaat("SPEECH_PARAMS')
        head = ln[:pos]
        cm = None
        for cm in CALLEE_AT.finditer(head):
            pass
        speaker = callee = ''
        if cm:
            callee = cm.group(1)
            speaker = call_arg0(ln, cm.start(1))[:70]
        # speech name：数组引用 > 字符串字面量 > 局部变量
        name = ''
        am = re.search(r'(sLocal_\d+)\[(\d+)\s*(?:/\*\d+\*/)?\]', ln)
        if am:
            name = arr.get((am.group(1), int(am.group(2))), '<%s[%d]>' % (am.group(1), int(am.group(2))))
        if not name:
            for sm in STR_LIT.finditer(ln):
                v = sm.group(1)
                if v.startswith('SPEECH_PARAMS_') or v.startswith('INPUT_') or not v:
                    continue
                name = v
                break
        if not name:
            for vm in re.finditer(r'&?\b([a-zA-Z_]\w*)\b', ln[:pos] if pos > 0 else ln):
                v = vm.group(1)
                if v in env and env[v]:
                    name = env[v]
                    break
        calls.append({
            'line': i + 1,
            'func': enclosing(i),
            'callee': callee,
            'speaker': speaker,
            'speech_name': name,
            'params': params,
        })
    return calls


# ---------------------------------------------------------------- 主流程

def cmd_index(args):
    os.makedirs(OUT, exist_ok=True)
    print('[1/3] 解析 yldb（英文 / 中文）…', flush=True)
    en = load_yldb_dir(LANG_EN)
    zh = load_yldb_dir(LANG_ZH)
    rows = 0
    with open(os.path.join(OUT, 'yldb_index.csv'), 'w', encoding='utf-8-sig', newline='') as f:
        w = csv.writer(f)
        w.writerow(['bank', 'key', 'en', 'zh'])
        for bank, d in en.items():
            zd = zh.get(bank, {})
            for k, v in d.items():
                w.writerow([bank, '%08X' % k, v, zd.get(k, '')])
                rows += 1
    print('    yldb 条目 %d（英文库 %d 个）' % (rows, len(en)), flush=True)
    with open(os.path.join(OUT, 'yldb_index_stats.json'), 'w', encoding='utf-8') as f:
        json.dump({'banks_en': len(en), 'banks_zh': len(zh), 'entries': rows}, f, ensure_ascii=False, indent=1)

    byhash = {}
    for bank, d in en.items():
        zd = zh.get(bank, {})
        for k, v in d.items():
            byhash[k] = (bank, v, zd.get(k, ''))

    print('[2/3] 解析 conversations（speech name → lineId）…', flush=True)
    files = sorted(glob.glob(os.path.join(CONV, '**', '*.ymt'), recursive=True))
    # 第一遍：抽 [lineId, speechName] 明文对 + 记录每个 name 来自哪个 ymt
    pair_of = {}
    src_of = {}
    pairs_total = 0
    for i, p in enumerate(files):
        data = open(p, 'rb').read()
        rel = os.path.relpath(p, CONV)
        for line_id, sp in conv_pairs(data):
            pair_of.setdefault(sp, (line_id, rel))
            pairs_total += 1
        for s in ymt_strings(data):
            if len(s) >= 6:
                src_of.setdefault(s, rel)
        if (i + 1) % 5000 == 0:
            print('    %d/%d files, pairs=%d, names=%d' % (i + 1, len(files), pairs_total, len(src_of)), flush=True)
    print('    conversations=%d, 明文对=%d, 不同候选名=%d' % (len(files), pairs_total, len(src_of)), flush=True)

    # 第二遍：把「能落到 yldb」的名字全部写出（这是 speech name 的完整名录）
    resolved = 0
    rows_out = 0
    with open(os.path.join(OUT, 'conversation_lines.csv'), 'w', encoding='utf-8-sig', newline='') as f:
        w = csv.writer(f)
        w.writerow(['conv', 'line_id', 'speech_name', 'bank', 'key', 'en', 'zh'])
        for sp, rel in src_of.items():
            h = joaat(sp)
            bank, en_t, zh_t = byhash.get(h, ('', '', ''))
            if not bank:
                continue
            to = pair_of.get(sp)
            line_id = to[0] if to else ''
            w.writerow([to[1] if to else rel, line_id, sp, bank, '%08X' % h, en_t, zh_t])
            resolved += 1
            rows_out += 1
    print('    speech name 落到字幕: %d（唯一名 %d）' % (resolved, len(src_of)), flush=True)
    with open(os.path.join(OUT, 'conversation_stats.json'), 'w', encoding='utf-8') as f:
        json.dump({'conv_files': len(files), 'pairs': pairs_total,
                   'candidate_names': len(src_of), 'resolved_names': rows_out}, f, ensure_ascii=False, indent=1)
    return 0


def cmd_beats(args):
    os.makedirs(OUT, exist_ok=True)
    files = sorted(glob.glob(os.path.join(BEATS, 'beat_*.c')))
    files = [f for f in files if os.path.basename(f)[:-2] not in
             ('beat_author', 'beat_diagnostics', 'beat_layout_editor')]
    print('[3/3] 抽 beat 说话调用点…（%d 个脚本）' % len(files), flush=True)
    all_calls = []
    per_beat = collections.Counter()
    for f in files:
        beat = os.path.basename(f)[:-2]
        try:
            calls = extract_speech_calls(f)
        except Exception as e:  # noqa: BLE001
            print('   ! %s: %s' % (beat, e), flush=True)
            continue
        per_beat[beat] = len(calls)
        for c in calls:
            c['beat'] = beat
            all_calls.append(c)
    with open(os.path.join(OUT, 'beat_speech_calls_raw.json'), 'w', encoding='utf-8') as f:
        json.dump(all_calls, f, ensure_ascii=False, indent=1)
    print('    调用点 %d，涉及 %d 个 beat' % (len(all_calls), len(per_beat)), flush=True)
    return 0


def cmd_link(args):
    en = load_yldb_dir(LANG_EN)
    zh = load_yldb_dir(LANG_ZH)
    # 全库 hash -> (bank, text) 反查表
    byhash = {}
    for bank, d in en.items():
        zd = zh.get(bank, {})
        for k, v in d.items():
            byhash[k] = (bank, v, zd.get(k, ''))

    raw = json.load(open(os.path.join(OUT, 'beat_speech_calls_raw.json'), encoding='utf-8'))
    rows = []
    hit = 0
    names = collections.Counter()
    for c in raw:
        n = c['speech_name']
        if not n:
            c['status'] = 'no-name'
        elif n.startswith('<'):
            c['status'] = 'array-unresolved'
        else:
            names[n] += 1
            h = joaat(n)
            if h in byhash:
                bank, en_t, zh_t = byhash[h]
                c.update({'bank': bank, 'key': '%08X' % h, 'en': en_t, 'zh': zh_t, 'status': 'linked'})
                hit += 1
            else:
                c.update({'bank': '', 'key': '%08X' % h, 'en': '', 'zh': '', 'status': 'no-yldb-key'})
        rows.append(c)

    with open(os.path.join(OUT, 'beat_speech_calls.csv'), 'w', encoding='utf-8-sig', newline='') as f:
        w = csv.writer(f)
        w.writerow(['beat', 'line', 'enclosing', 'callee', 'speaker', 'speech_name', 'params',
                    'status', 'bank', 'key', 'en', 'zh'])
        for c in rows:
            w.writerow([c['beat'], c['line'], c['func'], c.get('callee', ''), c['speaker'],
                        c['speech_name'], c['params'], c['status'], c.get('bank', ''),
                        c.get('key', ''), c.get('en', ''), c.get('zh', '')])

    st = collections.Counter(c['status'] for c in rows)
    distinct = len(names)
    distinct_hit = sum(1 for n in names if joaat(n) in byhash)
    with open(os.path.join(OUT, 'speech_link_stats.json'), 'w', encoding='utf-8') as f:
        json.dump({
            'calls_total': len(rows),
            'status': dict(st),
            'distinct_speech_names': distinct,
            'distinct_linked': distinct_hit,
        }, f, ensure_ascii=False, indent=1)
    print('调用点 %d；状态 %s' % (len(rows), dict(st)))
    print('不同 speech name %d，其中 %d 个能在 yldb 命中（%.1f%%）'
          % (distinct, distinct_hit, 100.0 * distinct_hit / max(1, distinct)))
    # 命中样例
    shown = 0
    for c in rows:
        if c['status'] == 'linked' and c.get('en'):
            print('  %-28s L%-6d %-44s %-30s %s' % (c['beat'], c['line'], c['speech_name'][:44],
                                                    c['bank'][:30], c['en'][:44].replace('\n', ' ')))
            shown += 1
            if shown >= 15:
                break
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('cmd', choices=['index', 'beats', 'link', 'all'])
    a = ap.parse_args()
    if a.cmd in ('index', 'all'):
        cmd_index(a)
    if a.cmd in ('beats', 'all'):
        cmd_beats(a)
    if a.cmd in ('link', 'all'):
        cmd_link(a)
    return 0


if __name__ == '__main__':
    sys.exit(main())
