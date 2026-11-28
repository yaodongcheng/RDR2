#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""RDR2 beat 脚本阅读器：左边源码、右边同行高度的中文注释（单文件 HTML，双击即用）。

生成物（默认 export/script_viewer/）：
    index.html          阅读器外壳（含全部 CSS/JS，无外链、无服务）
    manifest.js         脚本清单（116 事件 + 3 空脚本：编号/类型/中文名/行数/人工条数）
    data/<beat>.js      每个脚本的数据：{rows, notes, funcs, meta, buckets}

用法：
    python -X utf8 tools/rdr2_script_viewer.py --all          # 重新注释全部 119 个脚本
    python -X utf8 tools/rdr2_script_viewer.py --manifest-only # 只按现有 data 重建清单+外壳（秒级）
    python -X utf8 tools/rdr2_script_viewer.py --beat beat_injured_rider
    python -X utf8 tools/rdr2_script_viewer.py --all --open   # 生成并打开 index.html

注释来源与 tools/rdr2_beat_line_annotate.py 同一套规则（原语→人话），另外补：
函数定义（含行数）、switch/case、状态迁移（X）、结果字段（R）、演出段 PBL、语音标签、
提示文本、位标志、计时器。认不出的调用不写注释（宁缺勿编）。
"""
import argparse
import json
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BEATS = os.path.join(ROOT, '大镖客2随机事件分析', '01_原材料', '01_游戏脚本')
OUT = os.path.join(ROOT, 'export', 'script_viewer')

sys.path.insert(0, os.path.join(ROOT, 'tools'))
from rdr2_beat_line_annotate import PBL, annotate_line  # noqa: E402
from rdr2_beat_gvar_gloss import gen_gloss, gloss_note  # noqa: E402
from rdr2_beat_storyteller import make_ctx as story_ctx, storytell_line  # noqa: E402
from rdr2_beat_curated import CURATED  # noqa: E402
from rdr2_beat_funcs import build as build_funcs  # noqa: E402
from rdr2_event_names import BY_BEAT, NON_EVENTS, TOTAL  # noqa: E402
from rdr2_game_globals import GLOBAL_GLOSS  # noqa: E402
from rdr2_beat_roles import ROLES  # noqa: E402
from rdr2_beat_supervisor_fixes import FIXES as SUPERVISOR_FIXES  # noqa: E402

FUNC_DEF = re.compile(r'^\s*(?:[\w\*\s]+?)\b(func_\d+)\s*\([^;]*\)\s*$')
SWITCH = re.compile(r'switch\s*\(\s*([iu]Local_\d+)\s*\)')
CASE = re.compile(r'^\s*case\s+(\d+)\s*:')
STATE_ASSIGN = re.compile(r'\b([iu]Local_\d+)\s*=\s*(\d+)\s*;')

# 截肢男的状态名（人读用；只有这个 beat 有，其它 beat 只显示 case N）
STATE_NAMES = {
    0: '开场：他倒在地上，播待机动画',
    1: '等玩家走近（25 米内他会喊救命）',
    3: '分叉：走"普通救人"还是"截肢锯手"支线',
    11: '等玩家把他背起来（或扶上马）',
    12: '短等待（过场节拍 0.1 秒）',
    13: '送医途中：屏幕给目标 + 地图指路',
    14: '到医生处：切第一段演出',
    15: '医生演出推进（锯手 / 伤者死亡）',
    9: '演出收尾',
    16: '退出演出，把操作还给玩家',
    17: '摆放收尾：定人、删道具',
    8: '把伤者放下 / 他已经死了',
    18: '伤者不在了（脱离或倒地）',
    4: '另一条支线：开场演出',
    5: '另一条支线：开打 / 逃跑',
    6: '另一条支线：步行离开',
    19: '收尾：最后几句台词、拆演出、清标记、写结局',
}
# 逐 beat 的手写提示（只放"规则表看不出来、但读代码必须知道"的行）
HINTS = {
    'beat_injured_rider': {
        2278: 'func_176：演出台词同步——按动画事件（HAS_ANIM_EVENT_FIRED）让伤者/医生在手术、呻吟、死亡等节拍说对应台词；末尾还负责还控制权、记荣誉',
        2279: 'func_177：玩家指路呼叫——靠近/看向伤者或医生时，玩家按当前阶段（地上/马背/医生处）喊“人在这/医生在那”，不摆演出',
        2280: 'func_178：伤者/医生对玩家呼叫的回应——按阶段选 RESP_POS / RESP_NEG 台词',
        8316: '翻找点当前是「开」→ 先把胡桃木柜/无菌柜/医疗床/医生药柜的翻找全部关掉',
        8308: '前置：func_179() 通过、且本局还没记过结果 → 才处理这组翻找点',
        8322: '记下：翻找点已关闭（避免每帧重复关）',
        8325: '翻找点当前是「关」→ 再把四个翻找点全部打开',
        8331: '记下：翻找点已打开',
        2322: '变体判定：-187303136 = 截肢/医生线（截肢线才有锯手演出）',
        2431: '变体判定：不是截肢线 → 走普通"救不救"分支（→11）；是截肢线 → 直接 19',
        3277: '伤因判定：这一局按哪种死法收尾',
        2288: 'iLocal_310 = 1：这一局是第一次遇到，用 V2 台词',
        2303: 'iLocal_310 = 0：之前已经完成过，用 V1 台词',
        4657: 'func_79：按摆放点 + 之前是否完成过，算出用 V1 还是 V2 台词',
        4685: '截肢线模型组：RE_INJUREDRIDER_MALES_01 + 0426_S_M_M_SkpGuard_01_WHITE_01',
        4696: '普通线模型组：0956_A_M_M_Rancher_White_01',
        4708: '无马组：元 ped REIR_Rider',
        9210: '创建演出：资产 script@beat@town@injuredRider@drOffice@dr_main + 首段 PBL_START_FRONT',
        4797: '演出资产名（anim scene）',
        2473: '给伤者打"受伤"黑板：之后可被背起/会影响台词',
    },
}


# 个别函数的话术要压过自动推断（键 = beat，值 = {函数: 动词}）
# 只放"自动层按计数必然判错、但人工确认过"的函数；别把这里当第二个 HINTS
FUNC_VERB = {
    'beat_injured_rider': {
        'func_178': 'NPC 对玩家呼叫的回应（按阶段选 RESP_POS / RESP_NEG）',
    },
}


def classify(code, state_var=None):
    if FUNC_DEF.match(code):
        return 'S'
    if code.startswith('switch ') or code.startswith('case '):
        return 'S'
    if 'func_31(' in code or 'func_30(' in code or 'SPEECH_PARAMS' in code or 'AUDIO::' in code:
        return 'V'
    if 'ANIMSCENE::' in code:
        return 'A'
    if 'TASK::' in code or 'AI::' in code:
        return 'T'
    if 'CAMERA::' in code:
        return 'C'
    if 'MAP::' in code or 'HUD::' in code or 'UIFEED::' in code or 'BLIP_' in code:
        return 'M'
    if 'func_16(' in code or 'func_21(' in code:
        return 'F'
    m = STATE_ASSIGN.search(code)
    if m and state_var and m.group(1) == state_var:
        return 'X'
    return 'N'


def load_mapinfo():
    """读 beat_gameplay_map.json，转成阅读器要的两张表：函数→区块名、区块清单。"""
    p = os.path.join(ROOT, 'export', 'story', 'beat_gameplay_map.json')
    if not os.path.exists(p):
        return {}
    raw = json.load(open(p, encoding='utf-8'))
    dot = {'core': '🔴', 'show': '🟡', 'skip': '⚪'}
    out = {}
    for beat, d in raw.items():
        fb, buckets = {}, []
        for b in d.get('buckets', []):
            if not b.get('lines'):
                continue
            short = b['name'].split('（')[0].strip()
            for f in b.get('funcs', []):
                fb[f['name']] = short
            first = b.get('from')
            if not first and b.get('funcs'):
                first = b['funcs'][0]['from']
            buckets.append({'name': short, 'weight': b['weight'], 'dot': dot.get(b['weight'], ''),
                            'lines': b['lines'], 'n_funcs': b.get('n_funcs', 0),
                            'what': b.get('what', ''), 'first_line': first,
                            'funcs': [f['name'] for f in b.get('funcs', [])[:80]]})
        out[beat] = {'funcbucket': fb, 'buckets': buckets}
    return out


def sanitize_note(txt):
    """把自动层残留的"变量名入句 / 计时器"改成策划语；改完没内容就返回 None。"""
    if not txt:
        return None
    t = txt
    t = re.sub(r'计时器\s*[iufbsv]Local_\d+\s*是否在跑', '这一段的等待计时是否在走', t)
    t = re.sub(r'计时器\s*[iufbsv]Local_\d+\s*复位', '等待计时清零', t)
    t = re.sub(r'开始计时（冷却/延迟）', '开始等待计时', t)
    t = re.sub(r'删除标记\s*[iufbsv]Local_\d+(\[\d+\])?', '把地图标记删掉', t)
    t = re.sub(r'玩家是否在操作\s*[iufbsv]Local_\d+(\[\d+\])?', '玩家是不是正背着他', t)
    t = re.sub(r'距离\([^)]*\)', '量一下距离', t)
    t = re.sub(r'等待\s*([\d.]+)\s*秒（[iufbsv]Local_\d+）', r'等 \1 秒', t)
    t = re.sub(r'每\s*([\d.]+)\s*秒触发一次（[iufbsv]Local_\d+）', r'每隔 \1 秒触发一次', t)
    # 剩下的变量名：整句只有变量名就没意义了
    if re.search(r'\b[iufbsv]Local_\d+\b', t):
        t = re.sub(r'\b[iufbsv]Local_\d+(\[\d+\])?\b', '这个变量', t)
    t = t.replace('这个变量的', '它的').replace('这个变量', '它')
    for junk in ('调 func_', '原语', '句柄', '参数'):
        if junk in t:
            return None
    if t.strip() in ('', '它', '这一步', '—'):
        return None
    return t


def head_stats(lines, upto=340):
    """统计 1..upto 里的声明：总数 / 只出现一次 / 有引用 / 只写不读。"""
    decl = {}
    for i, ln in enumerate(lines[:upto], 1):
        m = re.match(r'^\s*(?:var|int|float|bool|char\*?|Vector3|struct<\d+>)\s*(?:/\*\d+\*/)?\s*'
                     r'([iufbsv]Local_\d+)', ln)
        if m:
            decl[m.group(1)] = i
    if not decl:
        return 0, 0, 0, 0
    text = lines
    once = read = write_only = 0
    for var, dl in decl.items():
        hits = [j for j, ln in enumerate(text, 1) if re.search(r'\b%s\b' % var, ln)]
        if len(hits) <= 1:
            once += 1
            continue
        has_read = False
        for j in hits:
            if j == dl:
                continue
            code = text[j - 1]
            stripped = code.strip()
            # 纯赋值（var = ... / var[i] = ...）算写；出现在 if/调用/表达式里算读
            if re.match(r'^\s*%s(\[[^\]]*\])?\s*=[^=]' % re.escape(var), code) and '(' not in stripped.split('=', 1)[1]:
                continue
            has_read = True
            break
        if has_read:
            read += 1
        else:
            write_only += 1
    vec = sum(1 for var in decl if var.startswith('vLocal_'))
    return len(decl), once, read, write_only, vec


def build_notes(lines, beat='', mapinfo=None):
    """行号 → (类型, 注释)。只写"这行在玩法/表现上意味着什么"，不解释语法。"""
    text = '\n'.join(lines)
    bstruct = None
    for rx in (r'func_198\(&([su]Local_\d+)', r'func_11\(&([su]Local_\d+)',
               r'func_12\(&([su]Local_\d+)', r'func_14\(&([su]Local_\d+)'):
        m0 = re.search(rx, text)
        if m0:
            bstruct = m0.group(1)
            break
    fb = (mapinfo or {}).get('funcbucket', {})
    GLOSS = gen_gloss(lines, beat)
    FUNCS = build_funcs(lines)
    SCTX = story_ctx(lines)
    SCTX['funcinfo'] = FUNCS
    SCTX['roles'] = ROLES.get(beat, {})
    state_var = SCTX.get('state_var')
    global _GLOSS, _FUNCS
    _GLOSS, _FUNCS = GLOSS, FUNCS
    notes = {}
    funcs = []
    for i, ln in enumerate(lines):
        code = ln.strip()
        if not code:
            continue
        n = i + 1
        m = FUNC_DEF.match(code)
        if m:
            name = m.group(1)
            funcs.append((n, name))
            bk = fb.get(name)
            notes[n] = ('S', '%s函数 %s 定义' % ('【%s】' % bk if bk else '', name))
            continue
        ms = SWITCH.search(code)
        if code.startswith('switch ') and ms:
            notes[n] = ('S', '状态机：按「%s」的取值分叉，每一格是一个阶段' % ms.group(1))
            continue
        if code.startswith('switch '):
            notes[n] = ('S', '这里按条件分几种情况（%s）' % code.replace('switch', '').strip())
            continue
        if code.startswith('case '):
            num = code[5:].rstrip(':').strip()
            owner = SCTX['case_switch'].get(n)
            if beat == 'beat_injured_rider' and owner == 'iLocal_886' and num.lstrip('-').isdigit():
                nm = STATE_NAMES.get(int(num))
                notes[n] = ('S', '状态 %s：%s' % (num, nm) if nm else '状态 %s' % num)
            elif owner and owner != SCTX.get('state_var') and 'func_15' in owner:
                notes[n] = ('S', '摆放点/变体 %s（不同摆法走不同支线）' % num)
            elif owner and owner == SCTX.get('state_var'):
                nm = SCTX['states'].get(int(num)) if num.lstrip('-').isdigit() else None
                notes[n] = ('S', '状态 %s%s' % (num, '：%s' % nm if nm else ''))
            else:
                notes[n] = ('S', '分支 %s（按 %s 分）' % (num, owner or '条件'))
            continue
        # 声明行：给"这个变量大概装什么"（用法归纳，标注为推测）
        mdecl = re.match(r'^(var|int|float|bool|char\*|char|Vector3|struct<\d+>)\s*(/\*[\d]+\*/)?\s*'
                         r'([iufbsv]Local_\d+)(\[\d+\])?\s*(?:=|;)', code)
        if mdecl and GLOSS.get(mdecl.group(3)):
            g = GLOSS[mdecl.group(3)]
            lab = str(g.get('label', ''))
            KEEP = ('旗标位域', '状态变量', '开关/分支标志', '演出句柄', '演出播放段名数组',
                    '动画字典', '生成参数表', 'beat 主数据结构', '语音说者', '标记句柄',
                    '物体/物理', '开关（比较 0/1）')
            if not any(k in lab for k in KEEP):
                continue
            notes[n] = ('D', gloss_note(g, mdecl.group(3)))
            continue
        SCTX['lineno'] = n
        story = sanitize_note(storytell_line(code, SCTX))
        # 结果字段交给下面的 R 规则统一处理（别只对 sLocal_423 生效）
        if story and bstruct and re.match(r'^(分支 \d+（按 |写 %s\.f_\d+ = )' % re.escape(bstruct), story):
            story = None
        if story:
            notes[n] = (classify(code, state_var), story)
            continue
        got, extra = annotate_line(code)
        if got:
            txt = sanitize_note('；'.join(got))
            if txt and not any(w in txt for w in ('标志', '原语', '句柄', '参数', '构造', '投射')):
                notes[n] = (classify(code, state_var), txt)
            continue
        if extra:
            notes[n] = (classify(code, state_var), ' '.join(extra))
            continue
        # 写 beat 主数据结构 = 结局/传参，属于玩法信息（单独标 R，别和"状态迁移"混）
        if bstruct:
            mw = re.match(r'^%s\.f_(\d+)\s*=\s*(.+);$' % re.escape(bstruct), code)
            if mw:
                notes[n] = ('R', '写 %s.f_%s = %s（结局/参数）' % (bstruct, mw.group(1), mw.group(2)))
                continue
        if re.match(r'^if \(iParam0\s*==', code):
            notes[n] = ('N', '按传入 ID 分支（数据表）')
            continue
        pass  # 认不出的行留空：宁可空，不写术语

    # 手写提示（只放"规则看不出来但读代码必须知道"的行）
    for ln, txt in HINTS.get(beat, {}).items():
        notes[int(ln)] = ('S', txt)

    # 函数定义行补：行数 + 这个函数主要在干什么（取前 3 个原语）
    NAT = re.compile(r'\b([A-Z][A-Z0-9_]{2,})::([A-Z][A-Z0-9_]+)\s*\(')
    for k, (ln, name) in enumerate(funcs):
        end = funcs[k + 1][0] - 1 if k + 1 < len(funcs) else len(lines)
        body = '\n'.join(lines[ln - 1:end])
        c = {}
        for ns, fn in NAT.findall(body):
            c[ns + '::' + fn] = c.get(ns + '::' + fn, 0) + 1
        top = sorted(c.items(), key=lambda kv: -kv[1])[:3]
        summ = ('｜主要调用：' + '、'.join('%s×%d' % (k2, v) for k2, v in top)) if top else '｜无原生调用（数据/访问器）'
        fv = (FUNCS.get(name) or {}).get('verb') or '用途未识别'
        notes[ln] = ('S', '函数 %s（%d–%d，%d 行）：%s%s' % (name, ln, end, end - ln + 1, fv, summ))
    # 人工校订层：吃透的事件直接给策划语，覆盖自动结果
    for ln, txt in CURATED.get(beat, {}).items():
        notes[int(ln)] = ('S', txt)

    # 区块带：每块盖一条金色横条（行数大的优先挑位置，避免互相覆盖）
    fm = {n2: ln2 for ln2, n2 in funcs}
    used = set()
    for b in sorted((mapinfo or {}).get('buckets', []), key=lambda x: -x.get('lines', 0)):
        cand = [b.get('first_line')] + [fm.get(n3) for n3 in (b.get('funcs') or [])[:4]]
        for fl in cand:
            if fl and int(fl) not in used:
                used.add(int(fl))
                notes[int(fl)] = ('SECT', '【区块 %s】%s ｜ %d 行 ｜ %s' % (
                    b.get('dot', ''), b.get('name', ''), b.get('lines', 0), b.get('what', '')))
                break

    # 已 100% 人工的区间：不让自动猜测掺进来（监督员 r10：自动层把这两段从 4.18 拖到 3.9）
    EXCLUDE_AUTO = {'beat_injured_rider': [(2331, 3513)],
                    'beat_wilderness_hanging': [(868, 990)]}
    for lo, hi in EXCLUDE_AUTO.get(beat, []):
        keep = set(CURATED.get(beat, {}))
        for k, val in list(notes.items()):
            if lo <= k <= hi and k not in keep and not (isinstance(val, tuple) and val[0] == 'SECT'):
                del notes[k]

    # 头部区域（变量表 + 入口初始化）只留人工校订，自动猜测容易误导
    # 头部边界 = 第一个函数的上一行（不要写死 627：每个 beat 的全局区长度不同）
    head_end = (funcs[0][0] - 1) if funcs else 627
    if CURATED.get(beat):
        keep = set(CURATED[beat])
        for k, val in list(notes.items()):
            if k <= head_end and k not in keep and not (isinstance(val, tuple) and val[0] == 'SECT'):
                del notes[k]

    # 人工层也参与状态/结果分类：只改类型，不改文字 —— 否则「状态迁移 / 结果字段」侧栏
    # 在人工区（截肢男 2331–3513 等）完全看不见
    if CURATED.get(beat):
        for ln in CURATED[beat]:
            if ln not in notes:
                continue
            code = lines[ln - 1].strip() if 0 < ln <= len(lines) else ''
            if state_var and re.match(r'^%s\s*=\s*-?\d+\s*;' % re.escape(state_var), code):
                notes[ln] = ('X', notes[ln][1])
            elif bstruct and re.match(r'^%s\.f_4\d+\s*=' % re.escape(bstruct), code):
                notes[ln] = ('R', notes[ln][1])

    for k, val in list(notes.items()):
        if isinstance(val, tuple) and val[0] == 'SECT' and '全局区' in val[1]:
            total, once, read, write_only, vec = head_stats(lines)
            vars_done = len([x for x in CURATED.get(beat, {}) if x <= 340])
            code_done = len([x for x in CURATED.get(beat, {}) if 340 < x <= head_end])
            notes[k] = ('SECT', val[1] + '｜%d 个变量（%d 标量 + %d Vector3）：%d 个只出现一次（已隐藏）；'
                                     '%d 个有引用；标注 %d 个变量 + %d 条入口说明'
                        % (total, total - vec, vec, once, total - once, vars_done, code_done))
            break

    # 独立监督（2026-11-28）判为事实错误的行：最后覆盖，保留 X/R 类型
    for ln, txt in SUPERVISOR_FIXES.get(beat, {}).items():
        cur = notes.get(ln)
        typ = cur[0] if cur and cur[0] in ('X', 'R') else 'S'
        if not (cur and cur[0] == 'SECT'):
            notes[ln] = (typ, txt)

    return notes, funcs, {n: ln for ln, n in funcs}


MAPINFO = {}
SHELL_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                          'rdr2_script_viewer_shell.html')


def load_shell():
    with open(SHELL_PATH, encoding='utf-8') as f:
        return f.read()



def build_native_map():
    """原生函数名 → 中文说法（从 rdr2_beat_funcs 的动词表里反推）。"""
    from rdr2_beat_funcs import VERB
    nat, ns = {}, {}
    for rx, phrase in VERB:
        for tok in re.findall(r'[A-Z][A-Z0-9_]{3,}', rx):
            nat.setdefault(tok, phrase)
        m = re.match(r'^\(?([A-Z][A-Z0-9_]{2,})::', rx)
        if m:
            ns.setdefault(m.group(1), phrase)
    return nat, ns


NAT_MAP, NS_MAP = build_native_map()
_GLOSS = {}
_FUNCS = {}


def build_meta(beat, notes, lines):
    """变量与函数的"这是什么"表，供前端悬浮提示。"""
    def human(ln):
        """该行的解说（人写的那句优先）。"""
        n = notes.get(int(ln)) or notes.get(str(ln))
        if isinstance(n, (list, tuple)) and len(n) > 1:
            return n[1]
        return ''

    vars_ = {}
    beat_roles = ROLES.get(beat) or {}
    for name, g in _GLOSS.items():
        ln = int(g.get('line', 0))
        role = beat_roles.get(name)
        label = role[1] if role else (human(ln) or (g.get('label') or ''))
        d = {'l': label, 'c': int(g.get('count', 0)), 'n': ln}
        if g.get('value'):
            d['v'] = g['value']
            d['al'] = int(g.get('assign_line') or 0)
        vars_[name] = d
    # RDR2 全局变量（Global_35 玩家 / Global_36 玩家坐标）：不在 _GLOSS 里，单独补
    for name, label in GLOBAL_GLOSS.items():
        vars_[name] = {'l': label, 'c': 0, 'n': 0, 'g': 1}

    calls = {}
    for ln in lines:
        for m in re.finditer(r'\b(func_\d+)\s*\(', ln):
            calls[m.group(1)] = calls.get(m.group(1), 0) + 1

    funcs_ = {}
    for name, d in _FUNCS.items():
        verb = (FUNC_VERB.get(beat) or {}).get(name, d.get('verb'))
        if not verb:
            continue
        ln = int(d.get('line', 0))
        funcs_[name] = {'v': verb, 'h': human(ln), 'n': ln,
                        'a': int(d.get('nargs', 0)), 'c': calls.get(name, 0),
                        'p': [x for x in (d.get('params') or []) if x][:4]}
    return {'vars': vars_, 'funcs': funcs_, 'nat': NAT_MAP, 'ns': NS_MAP}


def build_one(path, outdir, mapinfo=None):
    beat = os.path.splitext(os.path.basename(path))[0]
    lines = open(path, encoding='utf-8', errors='replace').read().split('\n')
    if lines and lines[-1] == '':
        lines = lines[:-1]
    notes, funcs, funcmap = build_notes(lines, beat, mapinfo)
    data = {'beat': beat, 'rows': lines, 'notes': {str(k): list(v) for k, v in notes.items()},
            'funcs': funcmap,
            'meta': build_meta(beat, notes, lines),
            'buckets': (mapinfo or {}).get('buckets', [])}
    os.makedirs(os.path.join(outdir, 'data'), exist_ok=True)
    p = os.path.join(outdir, 'data', beat + '.js')
    with open(p, 'w', encoding='utf-8', newline='\n') as f:
        f.write('window.__SCRIPT__=' + json.dumps(data, ensure_ascii=False, separators=(',', ':')) + ';\n')
    return beat, len(lines), len(notes), os.path.getsize(p)


def manifest_row(beat, lines, notes):
    """清单里的一行：事件带 编号/类型/中文名（见 rdr2_event_names.py），非事件脚本标「工具」。"""
    cur = len(CURATED.get(beat) or {})
    e = BY_BEAT.get(beat)
    if e:
        return {'id': beat, 'lines': lines, 'notes': notes, 'no': e['no'], 'type': e['type'],
                'cn': e['cn'], 'en': e['en'], 'src': e['src'], 'alias': e['alias'], 'cur': cur}
    return {'id': beat, 'lines': lines, 'notes': notes, 'no': 0, 'type': '工具',
            'cn': NON_EVENTS.get(beat, beat), 'en': '', 'src': '', 'alias': '', 'cur': cur}


def sort_manifest(man):
    """事件按 001–116 排，非事件脚本放最后（阅读器里显示为「工具」）。"""
    man.sort(key=lambda m: (0 if m.get('no') else 1, m.get('no') or 0, m['id']))
    return man


def write_shell(man, outdir=OUT):
    os.makedirs(outdir, exist_ok=True)
    with open(os.path.join(outdir, 'manifest.js'), 'w', encoding='utf-8', newline='\n') as f:
        f.write('window.__MANIFEST__=' + json.dumps(man, ensure_ascii=False) + ';\n')
    with open(os.path.join(outdir, 'index.html'), 'w', encoding='utf-8', newline='\n') as f:
        f.write(load_shell())


def manifest_from_data(outdir=OUT):
    """只按已生成的 data/*.js 重算清单（不重新注释），改中文名时秒级完成。"""
    ddir = os.path.join(outdir, 'data')
    man = []
    for fn in sorted(os.listdir(ddir)):
        if not fn.endswith('.js'):
            continue
        txt = open(os.path.join(ddir, fn), encoding='utf-8').read()
        head, tail = txt.find('{'), txt.rfind('}')
        if head < 0 or tail < 0:
            continue
        d = json.loads(txt[head:tail + 1])
        man.append(manifest_row(fn[:-3], len(d.get('rows') or []), len(d.get('notes') or {})))
    return sort_manifest(man)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--all', action='store_true')
    ap.add_argument('--beat')
    ap.add_argument('--open', action='store_true')
    ap.add_argument('--manifest-only', action='store_true',
                    help='不重新注释，只按现有 data/*.js 重出 manifest.js + index.html')
    a = ap.parse_args(argv)
    os.makedirs(OUT, exist_ok=True)

    if a.manifest_only:
        man = manifest_from_data(OUT)
        write_shell(man)
        print('清单：%d 个脚本（事件 %d + 工具 %d）'
              % (len(man), sum(1 for m in man if m['no']), sum(1 for m in man if not m['no'])))
        print('→ %s' % os.path.join(OUT, 'index.html'))
        if a.open:
            subprocess.Popen(['cmd', '/c', 'start', '', os.path.join(OUT, 'index.html')])
        return 0

    global MAPINFO
    MAPINFO = load_mapinfo()
    if MAPINFO:
        print('区块表：%d 个 beat' % len(MAPINFO))

    if a.beat:
        files = [os.path.join(BEATS, a.beat + '.c')]
    else:
        files = [os.path.join(BEATS, f) for f in sorted(os.listdir(BEATS))
                 if f.startswith('beat_') and f.endswith('.c')]

    man = []
    # --beat 时与已有 manifest 合并，避免把清单覆盖成一条
    mp = os.path.join(OUT, 'manifest.js')
    if a.beat and os.path.exists(mp):
        old = open(mp, encoding='utf-8').read()
        try:
            for m in json.loads(old[old.index('=') + 1:].rstrip().rstrip(';')):
                man.append(manifest_row(m['id'], m.get('lines', 0), m.get('notes', 0)))
        except Exception:
            man = []
    for p in files:
        _b = os.path.splitext(os.path.basename(p))[0]
        beat, n, na, size = build_one(p, OUT, MAPINFO.get(_b))
        man = [m for m in man if m['id'] != beat]
        man.append(manifest_row(beat, n, na))
        sort_manifest(man)
        print('%-32s %6d 行  %6d 注释  %6.2f MB' % (beat, n, na, size / 1e6))
    write_shell(man)
    print('\n事件 %d / 工具 %d / 清单 %d' % (TOTAL, len(NON_EVENTS), len(man)))
    print('→ %s' % os.path.join(OUT, 'index.html'))
    if a.open:
        subprocess.Popen(['cmd', '/c', 'start', '', os.path.join(OUT, 'index.html')])
    return 0


if __name__ == '__main__':
    sys.exit(main())
