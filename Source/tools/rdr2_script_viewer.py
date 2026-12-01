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
import hashlib
import json
import os
import re
import subprocess
import sys

ROOT = os.environ.get('RDR2_ROOT') or r'D:/BrainMaker/大镖客2解包分析'
BEATS = os.path.join(ROOT, '大镖客2随机事件分析', '01_原材料', '01_游戏脚本')
OUT = os.path.join(ROOT, 'export', 'script_viewer')

sys.path.insert(0, os.path.join(ROOT, 'tools'))
from rdr2_beat_line_annotate import PBL, annotate_line, readable_fallback  # noqa: E402
from rdr2_beat_gvar_gloss import gen_gloss, gloss_note  # noqa: E402
from rdr2_beat_storyteller import make_ctx as story_ctx, storytell_line  # noqa: E402
from rdr2_beat_curated import CURATED, LOCAL_PURPOSE, source_semantic_overrides  # noqa: E402
from rdr2_beat_funcs import build as build_funcs  # noqa: E402
from rdr2_event_names import BY_BEAT, NON_EVENTS, TOTAL  # noqa: E402
from rdr2_game_globals import GLOBAL_GLOSS  # noqa: E402
from rdr2_beat_roles import ROLES  # noqa: E402
from rdr2_beat_supervisor_fixes import FIXES as SUPERVISOR_FIXES  # noqa: E402
from rdr2_var_audit import source_functions, mask_non_code  # noqa: E402

FUNC_DEF = re.compile(r'^\s*(?:[\w<>*]+\s+)+(func_\d+|__SCRIPT)\s*\([^;]*\)\s*$')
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
        2322: '系统比较伤者配置数值与特定常量；匹配时下一行会启用角色重置项269，其具体外观契约待核，不能据此认定截肢/医生线',
        2431: '系统按伤者配置数值分流：未匹配时发起下马并改为步骤11，匹配时清目标标记并改为19；常量具体剧情身份待核，不把该比较硬译成截肢线',
        3277: '伤因判定：这一局按哪种死法收尾',
        2288: '系统检查特定变体的记录门槛分支是否为1；不能无条件当成全事件首次遇到',
        2303: '系统走记录门槛分支0的配置；0也包含其它变体，不能译成以前已完成过',
        4657: '系统读取当前变体；只有0或2才继续比较两项相关记录，其它变体直接选分支0，不倒推完整遇见历史',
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
    if FUNC_DEF.match(mask_non_code(code)):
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


NAMES_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'rdr2_beat_names.json')


def load_names():
    """读人工命名表（进 git 的唯一真身）；数据里只写快照。"""
    try:
        with open(NAMES_PATH, encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError) as exc:
        raise ValueError('命名真身读取失败，拒绝用空命名覆盖阅读器快照：%s' % NAMES_PATH) from exc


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


def readable_note(txt):
    """把一条注释收成“谁 + 做什么 + 对谁/结果”（2026-11-28 可读性口径）。

    只做低风险清洗：去审稿腔、去变量名/函数名、把结构词换成动作词、补主语。
    认不出的内容保持原样，不编。
    """
    if not txt:
        return txt
    t = txt.strip()
    for p in ('改写为：', '改为：', '改写：', '建议：', '建议改成：'):
        if t.startswith(p):
            t = t[len(p):]
    # 位标志先按“第几号记号”收掉，避免后面被拆成“置记号 这个值 记号12”
    def _bit_set(m):
        n = m.group(1) or m.group(2) or m.group(3)
        return '系统记下第 %s 号记号' % n

    def _bit_test(m):
        n = m.group(1) or m.group(2) or m.group(3)
        return '系统检查第 %s 号记号' % n
    t = re.sub(r'置位标志\s*[iufbsv]Local_\d+\s*(?:\(?1\s*<<\s*(\d+)\)?|bit\s*(\d+)|(\d+))', _bit_set, t)
    t = re.sub(r'判标志\s*[iufbsv]Local_\d+\s*(?:\(?1\s*<<\s*(\d+)\)?|bit\s*(\d+)|(\d+))', _bit_test, t)
    # 成对的变量/函数说明括号：整段去掉（信息在悬浮层里）
    t = re.sub(r'（[^）]*[iufbsv]Local_\d+(?:\[\d+\])?[^）]*）', '', t)
    t = re.sub(r'（[^）]*func_\d+[^）]*）', '', t)
    t = re.sub(r'\([^)]*[iufbsv]Local_\d+(?:\[\d+\])?[^)]*\)', '', t)
    t = t.replace('Global_35', '玩家').replace('Global_36', '玩家的位置')
    t = re.sub(r'[A-Z][A-Z0-9_]*::[A-Za-z_][A-Za-z0-9_]*', '这项游戏功能', t)
    t = t.replace(' NPC', ' 角色').replace('NPC', '角色')
    t = re.sub(r'[iufbsv]Local_\d+(?:\[\d+\])?', '这个值', t)
    t = re.sub(r'[iufbsv]Var\d+', '这个临时值', t)
    t = re.sub(r'func_\d+', '这个函数', t)
    t = t.replace('幕次待核', '幕次待核：组/步没有映射到具名动画')
    # 结构词 → 动作词（长词先换）
    for a, b in (
        ('位标志', '记号'), ('标志位', '记号'), ('判标志', '检查'), ('置位', '打开'),
        ('句柄', '标记'), ('参数', '条件'), ('原语', '操作'), ('赋值', '写入'),
        ('调用', '执行'), ('数组', '一组值'), ('循环', '每帧'), ('指针', '位置'),
        ('枚举', '编号'), ('结构体', '这一组数据'), ('构造函数', '生成'),
        ('投射', '设置'), ('偏移', '位置'), ('返回值', '结果'),
        ('bit', '记号'), ('flag', '记号'), ('return', '返回'),
        ('switch', '分支'), ('case ', '分支 '), ('break', '停下'),
        ('if (', '如果 '), ('else', '否则'),
    ):
        t = t.replace(a, b)
    # 箭头只在“独立的状态迁移句”里转成阶段句；表格/角度里的箭头保留
    if re.match(r'^\s*→\s*阶段\s*-?\d+', t) or re.match(r'^\s*→\s*-?\d+\s*$', t):
        t = re.sub(r'\s*→\s*阶段\s*(-?\d+)', r'系统把阶段记成 \1', t)
        t = re.sub(r'^\s*→\s*(-?\d+)\s*$', r'系统把阶段记成 \1', t)
    # 通用模板 → 可读句
    t = re.sub(r'^分支\s*(-?\d+)（按 .*? 分）$', r'系统按条件分成第 \1 种情况', t)
    t = re.sub(r'^分支\s*(-?\d+)$', r'系统按条件分成第 \1 种情况', t)
    t = re.sub(r'^这里按条件分几种情况.*$', '系统按条件分成几种情况', t)
    t = re.sub(r'^状态机：按「.*?」的取值分叉，每一格是一个阶段$',
               '系统按阶段号分叉，每一格是一个阶段', t)
    t = t.replace('处理声音', '系统播放或停掉这一段的语音')
    t = t.replace('操作演出', '系统控制演出播放')
    t = t.replace('等关键动作', '系统等演出的关键动作')
    t = re.sub(r'^加载资源$', '系统加载这一段要用的模型、动画和语音', t)
    t = re.sub(r'^更新几个状态数值$', '系统更新这一段的状态数值', t)
    t = re.sub(r'^让 NPC 说一句话(（[^）]*）)?$', r'系统让 NPC 说一句话\1', t)
    t = re.sub(r'^按阶段分情况（(\d+) 个阶段）.*$', r'系统按阶段分成 \1 种情况', t)
    t = re.sub(r'\s+([，。；：])', r'\1', t)
    t = re.sub(r'([，。；：])\s+', r'\1', t)
    t = re.sub(r'然后\s+', '然后', t)
    t = re.sub(r'\s{2,}', ' ', t).strip('；; ,，')
    t = t.replace('系统，系统', '系统')
    # 主语：带“阶段/状态 N：”标签的 state 摘要不再补主语（标签本身就是主语位）
    if re.match(r'^(阶段|状态|分支)\s*-?\d+\s*(?:（[^）]*）)?\s*[：:]', t):
        return t
    if re.match(r'^表项\s*-?\d+', t):
        return t
    if re.match(r'^(如果|只要|当|每|一旦|若|否则)', t):
        return t
    if t and not starts_with_subject(t):
        if re.match(r'^(如果|只要|当|每|一旦|若)', t):
            t = '系统判断：' + t
        else:
            t = '系统' + t
    return t


def starts_with_subject(note: str) -> bool:
    """粗判：去掉“阶段 N：”标签后，主语出现在开头（条件句看第一个分句）。"""
    if re.match(r'^(阶段|状态|分支)\s*-?\d+\s*(?:（[^）]*）)?\s*[：:]', note.strip()):
        return True
    if re.match(r'^表项\s*-?\d+', note.strip()):
        return True
    if re.match(r'^(如果|只要|当|每|一旦|若|否则)', note.strip()):
        # 条件句必须有执行者；纯“如果标记等于0”不放行，交给调用方补“系统判断：”。
        return any(s in note for s in SUBJECT_WORDS)
    t = re.sub(r'^(阶段|状态|分支)\s*-?\d+\s*(?:（[^）]*）)?\s*[：:]\s*', '', note.strip())
    t = re.sub(r'^【[^】]*】\s*', '', t)
    if any(t.startswith(s) for s in SUBJECT_WORDS):
        return True
    if re.match(r'^(如果|只要|当|每|一旦|若)', t):
        head = re.split(r'[，,。；;]', t)[0]
        return any(s in head for s in SUBJECT_WORDS)
    return False


SUBJECT_WORDS = ('玩家', '系统', '医生', '伤者', '马', '女人', '她', '他', '它', '敌人',
                 '亚瑟', '约翰', '警察', '路人', '尸体', '演出', '画面', '屏幕', '镜头', '地图',
                 '这个函数')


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


CORE_REGIONS = {
    'beat_injured_rider': [(496, 600), (2249, 2330), (2331, 3513), (3065, 3190)],
    'beat_dark_alley_stabber': [(2225, 3030)],
}
_CURRENT_BEAT = ''


_STATE_TITLES = {}
_STATE_DYN = {}



def _state_title(var: str, val: str):
    """状态变量写值时，用多机图的节点标题给出该阶段的后果。"""
    if not _CURRENT_BEAT:
        return ''
    if not _STATE_TITLES:
        fno = {'beat_injured_rider': '050', 'beat_dead_john': '025',
               'beat_dark_alley_stabber': '023'}.get(_CURRENT_BEAT)
        if not fno:
            _STATE_TITLES['_'] = {}
            return ''
        path = os.path.join(ROOT, 'export', 'story', 'state_graph_%s_multism.json' % fno)
        try:
            g = json.load(open(path, encoding='utf-8'))
        except Exception:
            _STATE_TITLES['_'] = {}
            return ''
        for m in g.get('machines') or []:
            var = m.get('var')
            if not var:
                continue
            tbl = {}
            for n in m.get('nodes') or []:
                nid = str(n.get('id'))
                title = str(n.get('title') or '')
                if nid == 'INIT':
                    continue
                body = re.sub(r'^%s\s+' % re.escape(nid), '', title).strip()
                if body:
                    tbl[nid] = body
            for n in m.get('nodes') or []:
                if str(n.get('id')) == 'DYNAMIC' and n.get('title'):
                    _STATE_DYN[var] = re.sub(r'^DYNAMIC\s*', '', str(n['title'])).strip()
            if tbl:
                _STATE_TITLES[var] = tbl
        _STATE_TITLES.setdefault('_', {})
    tbl = _STATE_TITLES.get(var)
    if not tbl:
        return ''
    return tbl.get(str(val).strip(), '')


def _var_cn(name: str, gloss: dict) -> str:
    _nm = (load_names().get(_CURRENT_BEAT) or {})
    if name in (_nm.get('vars') or {}):
        return _nm['vars'][name]
    _note = (_nm.get('notes') or {}).get(name)
    if _note and len(_note) <= 18 and '：' not in _note:
        return _note
    g = gloss.get(name) or {}
    lab = (g.get('label') or g.get('l') or '').strip()
    if lab and lab not in ('未使用', '引用/占位') and '::' not in lab and 'func_' not in lab \
            and '(' not in lab and '（' not in lab and len(lab) <= 24:
        return lab
    if name.startswith('iVar') or name.startswith('uVar'):
        return '这个临时数'
    if name.startswith('fVar'):
        return '这个临时小数'
    if name.startswith('bVar'):
        return '这个临时开关'
    if name.startswith('iLocal'):
        return '这个标记'
    if name.startswith('fLocal'):
        return '这个计时/小数'
    if name.startswith('sLocal'):
        return '这个名字/字符串'
    if name.startswith('vLocal'):
        return '这个坐标'
    return '这个值'


def _case_value(lines: list[str], idx: int) -> str:
    """看 case 下面第一行有内容的语句，取出 return/赋值的值。"""
    for j in range(idx + 1, min(idx + 10, len(lines))):
        t = lines[j].strip()
        if not t:
            continue
        if t.startswith(('case ', 'default', '}', 'break;')):
            return ''
        m = re.match(r'return\s+(.+?);', t)
        if m:
            return m.group(1).strip()
        m = re.match(r'.*?=\s*(\{.*?\}|[^;]+);', t)
        if m:
            return m.group(1).strip()
        return ''
    return ''


def _case_gxt(lines: list[str], idx: int) -> str:
    for j in range(idx, min(idx + 3, len(lines))):
        m = re.search(r'GXT:\s*([^*]+?)\s*\*/', lines[j])
        if m:
            return m.group(1).strip()
    return ''


def _expr_cn(x: str, gloss: dict) -> str:
    x = x.strip().strip('()')
    if re.match(r'u?Param\d*\[.*\]->f_\d+', x):
        return '这一项参数'
    if re.match(r'\w+->f_\d+', x):
        return '这个参数位'
    if x.startswith('*'):
        return '这个临时数'
    return _var_cn(x, gloss)


def _top_sep(text: str):
    """返回最外层第一个逻辑运算符（&& 或 ||），括号内的不算。"""
    depth = 0
    i = 0
    while i < len(text):
        ch = text[i]
        if ch == '(':
            depth += 1
        elif ch == ')':
            depth = max(0, depth - 1)
        elif depth == 0 and text[i:i + 2] in ('&&', '||'):
            return text[i:i + 2]
        i += 1
    return ''


def _split_top(text: str, sep: str) -> list:
    """按顶层 && / || 切分，忽略括号内的分隔符。"""
    parts, depth, cur, i = [], 0, '', 0
    while i < len(text):
        ch = text[i]
        if ch == '(':
            depth += 1
        elif ch == ')':
            depth = max(0, depth - 1)
        if depth == 0 and text[i:i + 2] == sep:
            parts.append(cur.strip())
            cur = ''
            i += 2
            continue
        cur += ch
        i += 1
    parts.append(cur.strip())
    out = []
    for p in parts:
        p = p.strip()
        while p.startswith('(') and p.endswith(')'):
            inner = p[1:-1]
            if inner.count('(') == inner.count(')'):
                p = inner.strip()
            else:
                break
        if p:
            out.append(p)
    return out


def _cond_cn(code: str, gloss: dict, funcinfo: dict) -> str:
    s = code.strip()
    s = re.sub(r'^(else\s+)?if\s*\(', '', s).strip()
    # 去掉不配对的括号（复合条件切段后常见），否则比较规则匹配不到
    while s.startswith('(') and s.count('(') > s.count(')'):
        s = s[1:].strip()
    while s.endswith(')') and s.count(')') > s.count('('):
        s = s[:-1].strip()
    # 整串被一对括号包住时先脱壳，否则内部 && / || 在 depth=1 处切不开
    if s.startswith('(') and s.endswith(')'):
        depth = 0
        wrapped = True
        for i, ch in enumerate(s):
            depth += 1 if ch == '(' else (-1 if ch == ')' else 0)
            if depth == 0 and i != len(s) - 1:
                wrapped = False
                break
        if wrapped:
            s = s[1:-1].strip()
    neg = s.startswith('!')
    if neg:
        s = s[1:].strip()
    m = re.match(r'!?(func_\d+)\(.*\)\s*(==|!=|>=|<=|>|<)\s*(-?[\d.]+)f?\)?\s*$', s)
    if m:
        _nmc = load_names().get(_CURRENT_BEAT) or {}
        _alc = ((_nmc.get('funcs') or {}).get(m.group(1))
                or (_nmc.get('func_notes') or {}).get(m.group(1)) or '')
        if _alc:
            _opmap = {'==': '等于', '!=': '不等于', '>': '大于', '<': '小于',
                      '>=': '不小于', '<=': '不大于'}
            _unit = ''
            _v6 = m.group(3).rstrip('f')
            if float(_v6) == int(float(_v6)):
                _v6 = str(int(float(_v6)))
            if '平方' in str(_alc):
                _v6 = '%s 平方单位（约 %d 米）' % (_v6, int(float(_v6) ** 0.5 + 0.5))
            elif re.search(r'秒|计时|时间', str(_alc)):
                _unit = ' 秒'
            elif re.search(r'距离|远近|相隔|米', str(_alc)):
                _unit = ' 米'
            return '「%s」%s %s%s%s' % (_alc, _opmap[m.group(2)], _v6, _unit,
                                       '（没通过）' if s.startswith('!') else '')
    m = re.match(r'(func_\d+)\(', s)
    if m:
        _nm = load_names().get(_CURRENT_BEAT) or {}
        purpose = ((_nm.get('funcs') or {}).get(m.group(1))
                   or (_nm.get('func_notes') or {}).get(m.group(1))
                   or LOCAL_PURPOSE.get(_CURRENT_BEAT, {}).get(m.group(1)))
        verb = purpose or (funcinfo.get(m.group(1)) or {}).get('verb') or '这个函数的结果'
        return ('「%s」没通过' if neg else '「%s」通过') % verb
    m = re.match(r'!?(func_\d+)\(.*\)\s*(==|!=|>=|<=|>|<)\s*(-?[\d.]+)f?$', s)
    if m:
        _nmf = load_names().get(_CURRENT_BEAT) or {}
        _al = ((_nmf.get('funcs') or {}).get(m.group(1))
               or (_nmf.get('func_notes') or {}).get(m.group(1)) or '')
        if _al:
            _opmap = {'==': '等于', '!=': '不等于', '>': '大于', '<': '小于',
                      '>=': '不小于', '<=': '不大于'}
            _unit = ''
            _v5 = m.group(3).rstrip('f')
            if float(_v5) == int(float(_v5)):
                _v5 = str(int(float(_v5)))
            if '平方' in str(_al):
                _v5 = '%s 平方单位（约 %d 米）' % (_v5, int(float(_v5) ** 0.5 + 0.5))
            elif re.search(r'秒|计时|时间', str(_al)):
                _unit = ' 秒'
            elif re.search(r'距离|远近|相隔|米', str(_al)):
                _unit = ' 米'
            return '「%s」%s %s%s' % (_al, _opmap[m.group(2)], _v5, _unit)
    m = re.match(r'(!?)\s*PLAYER::([A-Z_0-9]+)\s*\(', s)
    if m:
        _tbl = {
            'IS_PLAYER_RIDING_TRAIN': ('玩家在骑火车', '玩家没在骑火车'),
            'IS_PLAYER_FREE_AIMING': ('玩家在自由瞄准', '玩家没在自由瞄准'),
            'GET_ENTITY_PLAYER_IS_FREE_AIMING_AT': ('玩家准星对着一个实体', '玩家准星没对着实体'),
            'GET_PLAYER_INTERACTION_TARGET_ENTITY': ('玩家有交互目标', '玩家没有交互目标'),
            'IS_PLAYER_DEAD': ('玩家已经死了', '玩家还活着'),
            'IS_PLAYER_PLAYING': ('玩家这边还在正常跑', '玩家这边已经不在正常跑'),
        }
        if m.group(2) in _tbl:
            return _tbl[m.group(2)][1 if m.group(1) else 0]
    m = re.match(r'([\w\[\]\.]+)\s*(==|!=)\s*PLAYER::PLAYER_ID\(\)', s)
    if m:
        return ('这个人物是玩家本人' if m.group(2) == '==' else '这个人物不是玩家本人')
    m = re.match(r'!?((?:[A-Z][A-Z0-9_]*::)?DOES_ENTITY_BELONG_TO_THIS_SCRIPT)\(', s)
    if m:
        return '这个实体不属于当前脚本' if neg else '这个实体属于当前脚本'
    m = re.search(r'::HAS_([A-Z_]+)_LOADED', s)
    if m:
        what = {'MODEL': '模型', 'ANIM_DICT': '动画字典', 'CLIP_SET': '动画片段集',
                'ANIM_SCENE': '演出'}.get(m.group(1), '资源')
        return (what + '还没加载好') if neg else (what + '已经加载好')
    m = re.match(r'([iufbsv]Local_\d+)\s*(==|!=|>=|<=|>|<)\s*(-?[\d.]+)', s)
    if m:
        op = {'==': '等于', '!=': '不等于', '>': '大于', '<': '小于', '>=': '不小于', '<=': '不大于'}[m.group(2)]
        return '%s %s %s' % (_var_cn(m.group(1), gloss), op, m.group(3))
    if 'DOES_ENTITY_EXIST' in s:
        return '这个实体还在'
    if 'IS_ENTITY_DEAD' in s:
        return '这个实体已经死了'
    if 'IS_BIT_SET' in s:
        return '这一位记号已经打开'
    if 'IS_STRING_NULL_OR_EMPTY' in s:
        return '这个名字是空的'
    if 'DECOR_EXIST_ON' in s:
        return '这个装饰标记还在'
    if 'IS_ENTITY_A_PED' in s:
        return '这个实体是个人'
    if 'DOES_VOLUME_EXIST' in s:
        return '这个区域还在'
    if 'IS_ANY_SPEECH_PLAYING' in s:
        return '现在有人在说话'
    if 'IS_WEAPON_VALID' in s:
        return '这把武器还有效'
    if 'HAS_ENTITY_BEEN_DAMAGED_BY_ENTITY' in s:
        return '这个实体被那个人打过'
    if 'IS_PED_HUMAN' in s:
        return '这个人是人类'
    if 'IS_ENTITY_PLAYING_ANIM' in s:
        return '他正在播这段动画'
    if 'IS_PED_RAGDOLL' in s:
        return '他倒在地上'
    if 'IS_ENTITY_ON_FIRE' in s:
        return '他身上着火了'
    if 'HAS_ANIM_EVENT_FIRED' in s:
        return '这段演出的关键动作已经触发'
    if 'IS_ANIM_SCENE_RUNNING' in s:
        return '这段演出正在播'
    s_neg = ('!' if neg else '') + s
    m = re.match(r'(!?)(bLocal_\d+|bParam\d+|bVar\d+)', s_neg)
    if m:
        return '这个开关是关的' if m.group(1) else '这个开关是开的'
    m = re.match(r'(!?)(sLocal_\d+)\.f_(\d+)(?:\s*==\s*(-?\d+))?', s_neg)
    if m:
        if m.group(4) is not None:
            return '事件数据里这一位等于 %s' % m.group(4)
        return '事件数据里这一位是关的' if m.group(1) else '事件数据里这一位是开的'
    m = re.match(r'(!?)(uParam\d*)->f_(\d+)(?:\s*==\s*(-?\d+))?', s_neg)
    if m:
        if m.group(4) is not None:
            return '这个参数位等于 %s' % m.group(4)
        return '这个参数位是关的' if m.group(1) else '这个参数位是开的'
    m = re.match(r'(!?)(iVar\d+|iParam\d+|uVar\d+)\s*(==|!=|>=|<=|>|<)\s*(-?[\d.]+)', s)
    if m:
        op = {'==': '等于', '!=': '不等于', '>': '大于', '<': '小于', '>=': '不小于', '<=': '不大于'}[m.group(3)]
        return '%s %s %s' % (_var_cn(m.group(2), gloss), op, m.group(4))
    if 'IS_RADAR_HIDDEN' in s:
        return '小地图是隐藏的'
    if 'IS_PED_ON_MOUNT' in s:
        return '玩家正骑在马上'
    if 'IS_PED_IN_ANY_VEHICLE' in s:
        return '玩家正坐在车里'
    if 'IS_ENTITY_DEAD' in s:
        return '这个实体已经死了'
    m = re.search(r'&\s*\(?\s*1\s*<<\s*(\d+)\s*\)?\s*\)?\s*(==|!=)\s*0', s)
    if m:
        on = (m.group(2) == '!=') != neg
        return '第 %s 位记号%s' % (m.group(1), '开着' if on else '关着')
    m = re.search(r'&\s*(\d+)\s*\)?\s*(==|!=)\s*0', s)
    if m:
        on = (m.group(2) == '!=') != neg
        return '这个记号%s' % ('开着' if on else '关着')
    m = re.match(r'!?(Global_\d+(?:\.\w+)*(?:\[[^\]]*\])?)(?:\s*(==|!=|>=|<=|>|<)\s*(-?[\d.]+))?', s)
    if m:
        if m.group(2):
            op = {'==': '等于', '!=': '不等于', '>': '大于', '<': '小于', '>=': '不小于', '<=': '不大于'}[m.group(2)]
            return '这项全局状态 %s %s' % (op, m.group(3))
        return '这项全局状态是关的' if neg else '这项全局状态是开的'
    m = re.match(r'!?(fParam\d+)\s*([<>]=?)\s*(fParam\d+|[\d.]+f?)', s)
    if m:
        op = {'>': '大于', '<': '小于', '>=': '不小于', '<=': '不大于'}[m.group(2)]
        return '第一个数值 %s 第二个（%s）' % (op, m.group(3))
    m = re.match(r'!?(iParam\d+)\s*(==|!=)\s*(iParam\d+)', s)
    if m:
        eq = (m.group(2) == '==') != neg
        return '这两个参数%s' % ('相等' if eq else '不相等')
    m = re.search(r'(==|!=)\s*joaat\("([^"]+)"\)', s)
    if m:
        eq = (m.group(1) == '==') != neg
        gxt = re.search(r'GXT:\s*([^*]+)', code)
        name = gxt.group(1).strip() if gxt else m.group(2)
        return '这局%s「%s」' % ('是' if eq else '不是', name)
    m = re.match(r'!?\(\s*(\w+)\s*/\s*(\w+)\s*\)\s*([<>]=?)\s*([\d.]+)', s)
    if m:
        op = {'>': '大于', '<': '小于', '>=': '不小于', '<=': '不大于'}[m.group(3)]
        return '这个比值 %s %s' % (op, m.group(4))
    m = re.match(r'!?(\w+)\s*([<>]=?)\s*(-?[\d.]+)f?', s)
    if m:
        op = {'>': '大于', '<': '小于', '>=': '不小于', '<=': '不大于'}[m.group(2)]
        return '%s %s %s' % (_var_cn(m.group(1), gloss), op, m.group(3))
    if 'IS_SHOCKING_EVENT_IN_SPHERE' in s:
        return '附近发生了惊吓事件'
    if 'IS_VALID_INTERIOR' in s:
        return '这个室内空间有效'
    if 'IS_ENTITY_TOUCHING_ENTITY' in s:
        return '这两个实体碰在一起'
    if 'NETWORK_IS_GAME_IN_PROGRESS' in s:
        return '现在是在联机游戏里'
    if '_IS_CONTROL_ACTION_VALID' in s:
        return '这个按键有效'
    if '_INVENTORY_FITS_SLOT_ID' in s:
        return '这件东西能放进这个槽'
    if '_INVENTORY_IS_GUID_VALID' in s:
        return '这件东西的编号有效'
    if 'HAS_FORCE_CLEANUP_OCCURRED' in s:
        return '玩家强制清理了这个事件'
    if re.search(r'\(?\w+\s*&\s*\w+\)?\s*\|', s):
        return '这几个标记有交集'
    if 'TASK::_0x1AC5A8AB50CFAA33' in s:
        return '这个任务条件成立'
    if 'TASK::_0x0365000D8BF86531' in s:
        m = re.search(r'==\s*(\d+)', s)
        return '这个任务状态等于 %s' % m.group(1) if m else '这个任务状态成立'
    if 'IS_ENTITY_IN_VOLUME' in s:
        return '这个实体在区域里'
    if 'IS_GAMEPLAY_HINT_ACTIVE' in s:
        return '镜头提示正开着'
    if '_IS_PED_LEADING_HORSE' in s:
        return '他正牵着马'
    if 'DOES_ENTITY_BELONG_TO_THIS_SCRIPT' in s:
        return '这个实体属于当前脚本'
    if '_IS_ENTITY_OWNED_BY_PERSISTENCE_SYSTEM' in s:
        return '这个实体由持久化系统管'
    if 'IS_DOOR_REGISTERED_WITH_SYSTEM' in s:
        return '这扇门已经登记进门的系统'
    if '_IS_DOOR_REGISTERED_WITH_NETWORK' in s:
        return '这扇门已经登记进网络'
    if 'ITEMDATABASE_FILLOUT_ITEM_INFO' in s:
        return '能读出这件东西的信息'
    if '_ITEMDATABASE_GET_FITS_SLOT_INFO' in s:
        return '能读出这个槽的信息'
    if '_ITEMDATABASE_CAN_EQUIP_ITEM_ON_CATEGORY' in s:
        return '这件东西能装进这个类别'
    if '_ITEMDATABASE_IS_INTRINSIC_ITEM' in s:
        return '这件东西是自带物品'
    if 'INVENTORY_GET_INVENTORY_ITEM' in s:
        return '能在背包里找到这件东西'
    if '_INVENTORY_GET_FULL_INVENTORY_ITEM_DATA' in s:
        return '能读出这件东西的完整数据'
    if '_INVENTORY_REMOVE_INVENTORY_ITEM_WITH_GUID' in s:
        return '能从背包里删掉这件东西'
    if '_INVENTORY_GET_ITEM_FROM_COLLECTION_INDEX' in s:
        return '能按编号从收藏里取出这件东西'
    if '_INVENTORY_RELEASE_ITEM_COLLECTION' in s:
        return '能释放这组收藏'
    if 'IS_CONTROL_JUST_PRESSED' in s:
        return '玩家刚按下这个键'
    if 'IS_CONTROL_PRESSED' in s:
        return '玩家一直按着这个键'
    if 'IS_PED_RUNNING_TASK_ITEM_INTERACTION' in s:
        return '玩家正在做物品交互'
    if 'SCRIPT::GET_EVENT_DATA' in s:
        return '能读到这个事件的数据'
    if 'VOLUME::_0x870E9981ED27C815' in s:
        return '这个区域条件成立'
    if 'HAS_ENTITY_BEEN_DAMAGED_BY_ANY_PED' in s:
        return '这个实体被任何路人打过'
    if 'HAS_ENTITY_BEEN_DAMAGED_BY_ANY_VEHICLE' in s:
        return '这个实体被任何车撞过'
    if '_DOES_THREAD_OWN_THIS_ENTITY' in s:
        return '这个实体属于当前脚本'
    if 'IS_INTERIOR_READY' in s:
        return '这个室内空间加载好了'
    if 'IS_MAP_ENTITY_PINNED' in s:
        return '这个地图实体被固定住'
    if 'IS_ENTITY_A_VEHICLE' in s:
        return '这个实体是车'
    if '_HAS_ENTITY_ENTERED_ANIM_SCENE' in s:
        return '这个实体已经进演出'
    if '_ITEMDATABASE_DOES_ITEM_HAVE_TAG' in s:
        return '这件东西带这个标签'
    if 'GET_ANIM_SCENE_ENTITY_LOCATION_DATA' in s:
        return '能读出演出的位置'
    if 'IS_ENTITY_A_MISSION_ENTITY' in s:
        return '这个实体是任务实体'
    if 'IS_FIRST_PERSON_CAMERA_ACTIVE' in s:
        return '现在是第一人称'
    if '_0x1D1B448D719415AB' in s:
        return '这个事件条件成立'
    m = re.match(r'!?\(\s*\w+\s*&\s*(-?\d+)\s*\)\s*==\s*(-?\d+)', s)
    if m and m.group(1) == m.group(2):
        return '这个标记的这一位开着'
    if re.match(r'!?\(?\w+\s*&\s*-?\d+\)?\s*\|', s):
        return '这几个标记有交集'
    if re.search(r'Global_\w+\s*&', s):
        return '这项全局状态里有这个标记'
    if 'VOLUME_LOCK_REQUEST_VALID_2' in s:
        return '这个区域锁请求还有效'
    if 'DOES_ROPE_EXIST' in s:
        return '这根绳子还在'
    if '_IS_INTERIOR_ENTITY_SET_VALID' in s:
        return '室内这组道具有效'
    if 'IS_INTERIOR_ENTITY_SET_ACTIVE' in s:
        return '室内这组道具正开着'
    if 'NETWORK_IS_IN_SESSION' in s:
        return '现在在联机会话里'
    if '_DOES_ANIM_SCENE_PLAY_LIST_EXIST' in s:
        return '这段演出段存在'
    if 'IS_ANIM_SCENE_EXITING_THIS_FRAME' in s:
        return '演出这一帧正在退出'
    if 'PATH::_ADD_NAVMESH_BLOCKING_VOLUME' in s:
        return '这块挡路区域加上'
    if re.search(r'Global_\w+\s*&\s*func_', s):
        return '这项全局状态里有这个标记'
    if re.match(r'!?\*u?Param\d*$', s):
        return '调用方没给这个标记' if neg else '调用方给了这个标记'
    if '&&' in s or '||' in s:
        sep = _top_sep(s) or ('&&' if '&&' in s else '||')
        parts = _split_top(s, sep)
        if len(parts) < 2:
            parts = []
        subs = []
        missing = 0
        if not parts:
            pass
        for part in parts:
            sub = _cond_cn('if (' + part + ')', gloss, funcinfo)
            sub = re.sub(r'^如果\s*', '', sub or '').strip()
            sub = re.sub(r'(都成立|任一成立)$', '', sub).strip()
            _mo = re.search(r'^(.*?)[，,]?另含\s*(\d+)\s*个条件（见依据[^）]*）$', sub)
            if _mo:
                sub = _mo.group(1).strip()
                missing += int(_mo.group(2))
            if sub and sub != '这个条件成立':
                subs.append(sub)
            else:
                missing += 1
        seen = []
        for x in subs:
            x = x.strip().rstrip('」')
            if x and x not in seen:
                seen.append(x)
        joiner = '且' if sep == '&&' else '或'
        body = joiner.join(seen)
        _tail = '都成立' if sep == '&&' else '任一成立'
        if seen and missing:
            return '如果%s，另含 %d 个条件（见依据）' % (body, missing)
        if len(seen) >= 2:
            return '如果%s%s' % (body, _tail)
        if len(seen) == 1:
            return '如果' + body
        if len(parts) >= 2:
            return ('如果这 %d 个条件%s成立（见依据）'
                    % (len(parts), '同时' if sep == '&&' else '任一'))
    m = re.match(r'!?([^&|]+?)\s*(?<!-)(==|!=|>=|<=|>|<)\s*([^&|]+)$', s)
    if m:
        op = {'==': '等于', '!=': '不等于', '>': '大于', '<': '小于', '>=': '不小于', '<=': '不大于'}[m.group(2)]
        return '%s %s %s' % (_expr_cn(m.group(1), gloss), op, _expr_cn(m.group(3), gloss))
    return '这个条件成立'


def fill_missing_notes(lines: list[str], notes: dict, funcs: list, funcinfo: dict, gloss: dict,
                       funcbucket: dict | None = None, beat: str = '') -> None:
    """给所有还没有注释的非空代码行补一条“这一行在做什么”（2026-11-28 100% 口径）。

    先走语义规则，再走语法兜底；不覆盖已有注释。
    """
    funcbucket = funcbucket or {}
    ranges = []
    for k, (ln, name) in enumerate(funcs):
        end = funcs[k + 1][0] - 1 if k + 1 < len(funcs) else len(lines)
        ranges.append((ln, end, name))

    def func_at(i: int):
        for a, b, n in ranges:
            if a <= i <= b:
                return n
        return ''

    def cat_at(i: int):
        n = func_at(i)
        for a, b, name in ranges:
            if name != n:
                continue
            body = '\n'.join(lines[a - 1:b])
            if re.search(r'HAS_(?:MODEL|ANIM_DICT|CLIP_SET)_LOADED|REQUEST_(?:MODEL|CLIP_SET|ANIM_DICT)|'
                         r'PREPARE_SOUNDSET|HAS_REQUESTED_CARRIABLE', body):
                return 'loader'
            if len(re.findall(r'^\s*case\s', body, re.M)) >= 10:
                return 'table'
            if re.search(r'return\s+(?:true|false)', body):
                return 'predicate'
            return 'other'
        return 'other'

    def _body_cat(body: str) -> str:
        if re.search(r'func_(?:16|49|50)\(', body):
            return '打开或清掉一个事件开关'
        if re.search(r'func_(?:21|34|2|102)\(', body):
            return '检查一个事件开关'
        if 'HUD::_UI_PROMPT_' in body:
            return '设置屏幕提示'
        if 'STATS::' in body:
            return '写一项统计'
        if 'TASK::' in body:
            return '设置角色的动作'
        if 'ANIMSCENE::' in body:
            return '处理演出'
        if 'AUDIO::' in body:
            return '处理语音'
        if re.search(r'VOLUME::|func_(?:114|28)\(', body):
            return '创建或删除一个区域'
        if 'PED::' in body:
            return '设置人物状态'
        if 'Global_' in body and '=' in body:
            return '改一项全局数据'
        if re.search(r'\*u?Param\d*\s*=', body):
            return '设置一个输出值'
        if 'Global_' in body and '=' in body:
            return '改一项全局数据'
        if re.search(r'->f_\d+\s*=', body):
            return '设置一组事件数据'
        if re.search(r'[+\-*/]', body):
            return '算一个数值'
        if re.search(r'return\s', body):
            return '检查一个条件'
        return '做一步辅助处理'

    def _split_args(s: str) -> list:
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

    def _bit_of(expr: str):
        e = (expr or '').strip()
        m = re.search(r'1\s*<<\s*(\d+)', e)
        if m:
            return int(m.group(1))
        if re.fullmatch(r'\d+', e):
            v = int(e)
            if v and (v & (v - 1)) == 0:
                return v.bit_length() - 1
        return None

    def _bit_kind(name: str, depth: int = 0) -> str:
        """按被调函数体判定标记操作：test / set / clear / toggle / ''。"""
        if depth > 2:
            return ''
        for a, b, n in ranges:
            if n != name:
                continue
            body = '\n'.join(lines[a:b])  # 跳过函数签名行，避免把 func_N 自己算成一次调用
            if re.search(r'return\s*\([^;]*&[^;]*\)\s*!=\s*0', body):
                return 'test'
            if 'func_83(' in body and 'func_82(' in body and re.search(r'if\s*\(\s*!?\s*bParam\d', body):
                return 'toggle'
            if re.search(r'\w+\s*\|=\s*\w+', body):
                return 'set'
            if re.search(r'\w+\s*-=\s*\([^;]*&[^;]*\)', body):
                return 'clear'
            single = re.findall(r'\b(func_\d+)\s*\(', body)
            stripped = body.strip().strip('{}').strip()
            if len(single) == 1 and stripped.startswith(single[0] + '('):
                return _bit_kind(single[0], depth + 1)
            if len(single) >= 2:
                kinds = {_bit_kind(x, depth + 1) for x in set(single)}
                kinds.discard('')
                if kinds and kinds <= {'set', 'clear', 'toggle'}:
                    return 'multi_set' if kinds <= {'set', 'toggle'} else 'multi_clear'
            return ''
        return ''

    def _speech_role(expr: str) -> str:
        x = expr.strip()
        if 'Global_35' in x:
            return '玩家'
        if 'uLocal_1250[0]' in x:
            return '尸体'
        if 'uLocal_1250[1]' in x:
            return '女人'
        if 'iLocal_1253' in x:
            return '警长'
        return '一方'

    def local_call_cn(code: str) -> str:
        m = re.search(r'\b(func_\d+)\s*\(', code)
        if not m:
            return ''
        name = m.group(1)
        # 说话调用（func_62 = 播一句台词的单行包装）：必须写“谁对谁说台词”，
        # 不能因为下游函数里带 TASK_LOOK_AT_ENTITY 就把整句写成“让他看向某处”。
        m62 = re.match(r'^func_62\(\s*([^,]+),\s*([^,]+),', code.strip())
        if m62:
            return '系统让%s对%s说一句台词（台词名见依据；开口前两人会先互相转头）' % (
                _speech_role(m62.group(1)), _speech_role(m62.group(2)))
        # 标记位包装器优先：直接把"第几号标记/打开还是清掉"写出来，比"做一步辅助处理"可读。
        call = re.match(r'^(func_\d+)\s*\((.*)\)\s*;?$', code.strip())
        if call:
            kind = _bit_kind(call.group(1))
            args = _split_args(call.group(2))
            mask_expr = ''
            if kind in ('test', 'set', 'clear'):
                mask_expr = args[1] if len(args) > 1 else ''
            elif kind == 'toggle':
                for a, b, n in ranges:
                    if n == call.group(1):
                        mm = re.search(r'1\s*<<\s*(\d+)', '\n'.join(lines[a - 1:b]))
                        mask_expr = ('1 << %s' % mm.group(1)) if mm else ''
                        break
            if kind:
                bit = _bit_of(mask_expr)
                if kind == 'multi_set':
                    return '系统把事件记录里的一组标记打开'
                if kind == 'multi_clear':
                    return '系统清掉事件记录里的一组标记'
                if bit is not None:
                    if kind == 'test':
                        return '系统检查第 %d 号标记是否打开' % bit
                    if kind == 'set':
                        return '系统把第 %d 号标记打开' % bit
                    if kind == 'clear':
                        return '系统清掉第 %d 号标记' % bit
                    val = args[1] if len(args) > 1 else ''
                    if val in ('true', '1'):
                        return '系统把第 %d 号标记打开' % bit
                    if val in ('false', '0'):
                        return '系统清掉第 %d 号标记' % bit
                    return '系统按本次条件打开或清掉第 %d 号标记' % bit
        purpose = LOCAL_PURPOSE.get(beat, {}).get(name)
        if purpose:
            return '系统%s' % purpose
        if name not in _LOCAL_EFFECT_CACHE:
            eff = ''
            for a, b, n in ranges:
                if n != name:
                    continue
                body = '\n'.join(lines[a - 1:b])
                for body_line in body.splitlines():
                    e = readable_fallback(body_line.strip(), core=True, beat=_CURRENT_BEAT)
                    if e and '小步骤' not in e and '处理一项' not in e and '执行这一行' not in e:
                        eff = e
                        break
                if not eff:
                    cat = _body_cat(body)
                    if cat:
                        eff = '系统%s' % cat
                break
            _LOCAL_EFFECT_CACHE[name] = eff
        if _LOCAL_EFFECT_CACHE[name]:
            return _LOCAL_EFFECT_CACHE[name]
        verb = (funcinfo.get(name) or {}).get('verb') or ''
        bad = ('用途还没识别', '用途未识别', '按条件分成', '更新几个状态数值', '加载资源',
               '原样返回传入的值', '处理声音', '操作演出')
        if verb and not any(b in verb for b in bad):
            return '系统执行「%s」' % verb
        bucket = funcbucket.get(name) or '辅助'
        return '系统执行一个%s步骤' % bucket

    _LOCAL_EFFECT_CACHE: dict[str, str] = {}

    def native_cn(code: str) -> str:
        m = re.search(r'\b([A-Z][A-Z0-9_]+)::([A-Za-z_][A-Za-z0-9_]+)\s*\(', code)
        if not m:
            return ''
        ns = m.group(1)
        cat = {'PED': '人物', 'ENTITY': '实体', 'TASK': '行为', 'ANIMSCENE': '演出',
               'AUDIO': '语音', 'MAP': '地图', 'CAMERA': '镜头', 'STREAMING': '加载',
               'PHYSICS': '物理', 'OBJECT': '道具', 'WEAPON': '武器', 'PLAYER': '玩家',
               'GRAPHICS': '画面', 'PATH': '导航', 'FIRE': '火', 'MISC': '杂项',
               'BUILTIN': '底层', 'EVENT': '事件', 'VOLUME': '区域', 'HUD': '界面',
               'UI': '界面', 'DECORATOR': '装饰器', 'INTERIOR': '室内', 'LAW': '法律',
               'POPULATION': '刷怪', 'NETWORK': '网络', 'VEHICLE': '载具', 'STATS': '统计'}.get(ns, '系统')
        gxt = re.search(r'/\*\s*GXT:\s*([^*]+?)\s*\*/', code)
        if gxt:
            return '系统处理「%s」（%s）' % (gxt.group(1).strip(), cat)
        fn = m.group(2)
        if fn.startswith('_0x') or ns in ('COMPAPP', 'EVENT'):
            return '系统执行原版引擎的内部接口（发行版只保留哈希名，没有可读签名）'
        verb = ''
        if fn.startswith(('IS_', 'HAS_', 'GET_', '_IS_', '_HAS_', '_GET_')):
            verb = '检查'
        elif fn.startswith('SET_'):
            verb = '设置'
        elif fn.startswith('CLEAR_'):
            verb = '清掉'
        elif fn.startswith(('IS_', 'HAS_', 'DOES_')):
            verb = '检查'
        elif fn.startswith('GET_'):
            verb = '读取'
        elif fn.startswith('SET_'):
            verb = '设置'
        elif fn.startswith(('ADD_', 'CREATE_')):
            verb = '添加'
        elif fn.startswith(('REMOVE_', 'DELETE_', 'CLEAR_')):
            verb = '清掉'
        elif fn.startswith('REQUEST_'):
            verb = '请求加载'
        elif fn.startswith('START_'):
            verb = '开始'
        elif fn.startswith('STOP_'):
            verb = '停止'
        elif fn.startswith('PLAY_'):
            verb = '播放'
        return '系统%s一项%s设置' % (verb or '处理', cat)

    cur_case = ''
    for i, raw in enumerate(lines, 1):
        code = raw.strip()
        if not code or code in ('{', '}', '};') or code.startswith('//') or code.startswith('#'):
            continue
        m = re.match(r'case\s+(-?\d+)\s*:', code)
        if m:
            cur_case = m.group(1)
        if i in notes:
            continue
        note = ''
        # 条件行优先走条件解析，避免被行内的 PED::/ENTITY:: 命名空间兜底抢走
        if re.match(r'^(?:else\s+)?if\s*\(', code):
            note = '系统判断：如果%s' % _cond_cn(code, gloss, funcinfo)
        else:
            # 1) 已知语义规则
            note = readable_fallback(code, core=True, beat=_CURRENT_BEAT)
        # 2) 语法兜底
        if not note:
            if code.startswith('case '):
                val = _case_value(lines, i - 1)
                if val and val.strip().startswith('{'):
                    note = '表项 %s → 一组坐标或参数' % cur_case
                elif val and '::' in val:
                    note = '表项 %s → 一段引擎处理' % cur_case
                else:
                    note = ('表项 %s → %s' % (cur_case, val)) if val else ('阶段 %s：脚本入口的一步' % cur_case)
            elif code.startswith('default:'):
                note = '其它编号走这里'
            elif code.startswith('switch'):
                m2 = re.search(r'switch\s*\((.*)\)', code)
                note = '系统按%s分几种情况' % (_var_cn((m2.group(1) if m2 else '').strip(), gloss) if m2 else '条件')
            elif code.startswith(('while', 'for')):
                m2 = re.search(r'<\s*(\d+)', code)
                m3 = re.search(r'<=\s*(\d+)', code)
                if m2:
                    note = '系统从第 0 个到第 %s 个逐个处理' % (int(m2.group(1)) - 1)
                elif m3:
                    note = '系统从第 0 个到第 %s 个逐个处理' % m3.group(1)
                elif re.search(r'<\s*\*?\w+', code):
                    note = '系统逐个处理这一组里的每一项'
                else:
                    note = '系统一直重复这一段，直到达到上限'
            elif code.startswith('break;'):
                note = '这一支到此结束'
            elif code.startswith('void __SCRIPT'):
                note = '这一局脚本的入口：系统从这里开始跑'
            elif 'Stack.Invoke' in code:
                note = '系统调用传进来的那个动作'
            elif re.match(r'^\w+(?:\[[^\]]*\])?\+\+;', code):
                note = '系统换下一个' if code.startswith('iVar') else '系统把这个计数加 1'
            elif re.match(r'^\*+\w+(?:\[[^\]]*\])?\s*=', code):
                val = code.split('=', 1)[1].strip().rstrip(';')
                note = '系统把输出参数设成 %s' % val[:40]
            elif re.match(r'^\w+(?:->f_\d+)?\+\+;', code):
                note = '系统把这个计数加 1'
            elif '|=' in code or re.search(r'-=\s*\(?[^;]*&', code):
                note = '系统打开或关掉这一位记号'
            elif re.match(r'^f\w+\s*[+\-*/]=', code):
                note = '系统调整这个数值'
            elif code.startswith('strcpy_s'):
                m2 = re.search(r'"([^"]+)"', code)
                note = '系统把这个名字设成「%s」' % (m2.group(1) if m2 else '指定的名字')
            elif code.startswith('Global_') and '=' in code:
                note = '系统更新全局数据'
            elif re.search(r'=\s*\{\s*-?[\d.]+f?\s*,\s*-?[\d.]+f?\s*,\s*-?[\d.]+f?', code):
                nums = re.findall(r'-?[\d.]+', code.split('=', 1)[1])[:3]
                if all(float(x) == 0.0 for x in nums):
                    note = '系统把坐标先清零'
                else:
                    note = '系统记下一个坐标（%s, %s, %s）' % tuple(nums)
            elif re.match(r'^\(\*?\w+\)\[', code) or re.match(r'^\*?\w+\[', code):
                val = code.split('=', 1)[1].strip().rstrip(';') if '=' in code else ''
                note = '系统把这一类数据里的一项设成 %s' % val[:36] if val else '系统把这一类数据里的一项写进去'
            elif re.match(r'^.+?(?:\+\+|--);', code):
                note = '系统把这个计数加 1' if '++' in code else '系统把这个计数减 1'
            elif code.startswith('Jump '):
                note = '系统跳到另一段继续（源码里的跳转）'
            elif re.match(r'^\w+\.\w+\s*/=\s*', code):
                note = '系统把这个坐标的 X 除以一个数（归一化）'
            elif re.match(r'^\*?\w+\s*[\*+\-/]=', code):
                note = '系统把这个数值调整为 %s' % code.split('=', 1)[1].strip().rstrip(';')[:30]
            elif re.match(r'^\w+\s*\+\=\s*', code) or re.match(r'^\w+\s*-\=\s*', code):
                note = '系统把这个数值调整为 %s' % code.split('=', 1)[1].strip().rstrip(';')[:30]
            elif code.startswith('strcat_s') or code.startswith('StringIntConCat'):
                note = '系统把这一段文字拼到名字后面'
            elif re.match(r'^\(?\*?\w+\[[^\]]*\]\)?(?:->f_\d+)?\s*=', code):
                val = code.split('=', 1)[1].strip().rstrip(';')
                note = '系统把这一类数据里的一项设成 %s' % val[:36]
            elif re.match(r'^\w+->f_\d+\s*=', code):
                val = code.split('=', 1)[1].strip().rstrip(';')
                if val.startswith('{'):
                    note = ('表项 %s → 一组坐标或数据' % cur_case) if cur_case else '系统把这一项设成一组坐标或数据'
                elif '::' in val:
                    note = ('表项 %s → 一段引擎处理' % cur_case) if cur_case else '系统把这一项设成一段引擎处理'
                else:
                    note = ('表项 %s → %s' % (cur_case, val[:36])) if cur_case else ('系统把这一项设成 %s' % val[:40])
            elif re.match(r'^([A-Za-z_]\w*)\s*=\s*\1\s*;', code):
                lhs = code.split('=', 1)[0].strip()
                note = '系统把%s原样保留（自己赋给自己，等于没改）' % _var_cn(lhs, gloss)
            elif re.match(r'^([A-Za-z_]\w*)\s*=\s*MISC::ABSF\(\1\)', code):
                lhs = code.split('=', 1)[0].strip()
                note = '系统把%s取绝对值' % _var_cn(lhs, gloss)
            elif re.match(r'^[\w>.\-\[\]]+\s*=', code):
                lhs = code.split('=', 1)[0].strip()
                val = code.split('=', 1)[1].strip().rstrip(';')
                gxt = re.search(r'/\*\s*GXT:\s*([^*]+?)\s*\*/', code)
                if gxt:
                    note = '系统把「%s」记进%s' % (gxt.group(1).strip(), _var_cn(lhs, gloss))
                elif re.fullmatch(r'-?[\d.]+f?|"[^"]*"', val.strip()):
                    _st = _state_title(lhs, val)
                    if _st:
                        note = '系统把阶段记成 %s：%s' % (val, _st)
                    else:
                        note = '系统把%s记成 %s' % (_var_cn(lhs, gloss), val)
                elif val.strip().startswith('{'):
                    note = '系统把%s记成一组坐标' % _var_cn(lhs, gloss)
                else:
                    clean = re.sub(r'[iufbsv]?(?:Local|Var|Param)_?\d+', '这个数', val)
                    clean = re.sub(r'\s+', ' ', clean).strip()
                    note = '系统把%s设成 %s' % (_var_cn(lhs, gloss), clean[:36])
            elif re.match(r'^else\s*$', code):
                note = '否则走这一支'
            elif re.match(r'^(?:else\s+)?if\s*\(', code):
                note = '系统判断：如果%s' % _cond_cn(code, gloss, funcinfo)
            elif re.match(r'^return\b', code):
                val = re.sub(r'^return\s*', '', code).rstrip(';').strip()
                cat = cat_at(i)
                fn = func_at(i)
                purpose = (LOCAL_PURPOSE.get(beat, {}).get(fn)
                           or (funcinfo.get(fn) or {}).get('verb') or '')
                if val == 'true':
                    if purpose and any(k in purpose for k in ('检查', '判断', '是不是', '有没有', '是否', '能不能', '还在', '有效')):
                        note = '系统回答：%s——是' % purpose
                    else:
                        note = '系统回答「是」'
                elif val == 'false':
                    if cat == 'loader':
                        note = '这一帧先返回，下一帧再试'
                    elif purpose and any(k in purpose for k in ('检查', '判断', '是不是', '有没有', '是否', '能不能', '还在', '有效')):
                        note = '系统回答：%s——否' % purpose
                    else:
                        note = '系统回答「否」'
                elif val:
                    if cur_case and re.fullmatch(r'-?\d+', val):
                        note = '表项 %s 返回编号 %s（内部编号，无中文名）' % (cur_case, val)
                    else:
                        note = '系统返回 %s' % val
                else:
                    note = '系统结束这个函数，返回调用方'
            elif re.match(r'^(?:var|int|float|bool|char\*?|char|Vector3|struct<\d+>)\s', code):
                m2 = re.match(r'^(var|int|float|bool|char\*?|char|Vector3|struct<\d+>)\s+(?:/\*\d+\*/\s*)?([iufbsv]Local_\d+|\w+)', code)
                typ = m2.group(1) if m2 else 'var'
                kind = {'int': '临时计数', 'float': '临时小数', 'bool': '临时开关',
                        'Vector3': '临时坐标', 'char*': '临时字符串', 'char': '临时字符'}.get(typ, '临时值')
                if typ.startswith('struct<'):
                    nf = re.search(r'struct<(\d+)>', typ)
                    kind = '结构体临时值（装 %s 个字段）' % (nf.group(1) if nf else '若干')
                m3 = re.search(r'=\s*([^;]+);', code)
                init = ('，初始 %s' % m3.group(1).strip()[:16]) if m3 else ''
                lab = _var_cn(m2.group(2), gloss) if m2 else ''
                suffix = ('（%s）' % lab) if lab and lab not in ('这个临时数', '这个临时值', '这个值') else ''
                note = '系统声明一个%s%s%s' % (kind, suffix, init)
            elif re.match(r'^[iufbsv]?[A-Za-z_]\w*(\[[^\]]*\])?(\.f_\d+)?\s*=', code):
                m2 = re.match(r'^([iufbsv]?[A-Za-z_]\w*)', code)
                val = code.split('=', 1)[1].strip().rstrip(';')
                note = '系统把%s设成 %s' % (_var_cn(m2.group(1) if m2 else '', gloss), val[:36])
            else:
                note = local_call_cn(code) or native_cn(code) or '系统执行这一行'
        if note:
            notes[i] = ('S', note)


CURATED_SOURCE_SHA256 = {
    'beat_injured_rider': '31c3063ca5ffe2b8a1708f00a79d312fa1afd21c0fef2772cdb79a90a93ff202',
    'beat_dark_alley_stabber': 'b94d75bcc49c05ed763387006c91003c910d29a4e952db230df18832ac34b1bc',
}


def validate_curated_source(lines, beat):
    """行号校订只适用已审源码版本；新版源码不得静默套用旧台词/剧情。"""
    expected = CURATED_SOURCE_SHA256.get(beat)
    if expected:
        actual = hashlib.sha256(('\n'.join(lines) + '\n').encode('utf-8')).hexdigest()
        if actual != expected:
            raise ValueError('%s源码指纹变更，拒绝套用旧行号校订：%s != %s' % (beat, actual, expected))


def build_notes(lines, beat='', mapinfo=None):
    """行号 → (类型, 注释)。只写"这行在玩法/表现上意味着什么"，不解释语法。"""
    global _CURRENT_BEAT
    _CURRENT_BEAT = beat
    validate_curated_source(lines, beat)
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
    SCTX['names'] = (load_names().get(beat) or {})
    SCTX['roles'] = ROLES.get(beat, {})
    state_var = SCTX.get('state_var')
    global _GLOSS, _FUNCS
    _GLOSS, _FUNCS = GLOSS, FUNCS
    notes = {}
    funcs = []
    source_defs = dict(source_functions({'rows': lines}))
    for i, ln in enumerate(lines):
        code = ln.strip()
        if not code:
            continue
        n = i + 1
        if n in source_defs:
            name = source_defs[n]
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
            var = mdecl.group(3)
            nm = load_names().get(beat) or {}
            manual = (nm.get('vars') or {}).get(var)
            if manual:
                mnote = (nm.get('notes') or {}).get(var) or ''
                notes[n] = ('D', '系统用「%s」记：%s' % (manual, mnote[:90]))
                continue
            g = GLOSS[mdecl.group(3)]
            lab = str(g.get('label', ''))
            KEEP = ('旗标位域', '状态变量', '这个开关', '演出句柄', '演出播放段名数组',
                    '动画字典', '生成参数表', 'beat 主数据结构', '语音说者', '标记句柄',
                    '物体/物理', '开关（比较 0/1）')
            if not any(k in lab for k in KEEP):
                continue
            notes[n] = ('D', gloss_note(g, mdecl.group(3)))
            continue
        SCTX['lineno'] = n
        # func_62 是播一句台词的单行包装：交给 fill_missing_notes 的说话规则写“谁对谁说”，
        # 不能走 storyteller 的 bark 分支（会把整句错写成“看向某处/屏幕提示”）。
        story = None if re.match(r'^func_62\s*\(', code) else sanitize_note(storytell_line(code, SCTX))
        # 结果字段交给下面的 R 规则统一处理（别只对 sLocal_423 生效）
        if story and bstruct and re.match(r'^(分支 \d+（按 |写 %s\.f_\d+ = )' % re.escape(bstruct), story):
            story = None
        if story:
            notes[n] = (classify(code, state_var), story)
            continue
        got, extra = annotate_line(code, beat=beat)
        note_txt = None
        if got:
            txt = sanitize_note('；'.join(got))
            if txt and not any(w in txt for w in ('标志', '原语', '句柄', '参数', '构造', '投射')):
                note_txt = txt
        if not note_txt and extra:
            note_txt = ' '.join(extra)
        if not note_txt:
            note_txt = readable_fallback(code, core=any(a <= n <= b for a, b in CORE_REGIONS.get(beat, [])), beat=beat)
        if note_txt:
            notes[n] = (classify(code, state_var), note_txt)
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

    # 函数定义行：一句话说明这个函数负责什么（不列原生调用名）
    _nam = load_names().get(beat) or {}
    _fnotes = _nam.get('func_notes') or {}
    _faliases = _nam.get('funcs') or {}
    for k, (ln, name) in enumerate(funcs):
        end = funcs[k + 1][0] - 1 if k + 1 < len(funcs) else len(lines)
        bk = fb.get(name)
        body = '\n'.join(lines[ln - 1:end])
        ncase = len(re.findall(r'^\s*case\s', body, re.M))
        recorded_purpose = (LOCAL_PURPOSE.get(beat) or {}).get(name)
        _returns = len(re.findall(r'return\s+(?:-?[\d.]+f?|"[^"]*"|joaat\([^)]*\))\s*;', body))
        _table_like = ncase >= 10 and _returns >= max(8, int(ncase * 0.7))
        if name == '__SCRIPT':
            note = '整段脚本的入口：先加载与初始化，再逐帧调用各状态机，异常时转收尾'
        elif _fnotes.get(name):
            note = '这个函数负责：%s' % str(_fnotes[name])[:150]
        elif _faliases.get(name):
            note = '这个函数负责：%s' % _faliases[name]
        elif recorded_purpose:
            note = recorded_purpose if recorded_purpose.startswith(('系统', '玩家', '医生', '伤者', '凶手', '被害者')) else '系统' + recorded_purpose
        elif _table_like:
            note = '按编号查表：%d 个表项各自返回一个固定值，表外走默认分支' % ncase
        elif ncase >= 10:
            note = '待核：本函数含%d个数值分支，尚未逐分支确认其玩法用途；分支多不等于静态数据表' % ncase
        else:
            fv = (FUNCS.get(name) or {}).get('verb') or '用途还没识别'
            if fv in ('用途未识别', '用途还没识别'):
                fv = '待核：本函数的输入、输出及副作用尚未逐项回源复核'
            tag = ('【%s】' % bk) if bk else ''
            note = '%s这个函数负责：%s（L%d–L%d，共 %d 行）' % (tag, fv, ln, end, end - ln + 1)
        notes[ln] = ('S', note)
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
    # 头部区里“不是变量声明、而是事件逻辑”的段：保留自动/兜底注释
    HEAD_KEEP = {'beat_injured_rider': [(470, 610)]}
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
            if k <= head_end and k not in keep and not (isinstance(val, tuple) and val[0] == 'SECT') \
                    and not any(a <= k <= b for a, b in HEAD_KEEP.get(beat, [])):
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

    # 清掉监督流程写进正文的“审稿意见”（压成一段/不要逐条/别当…），交给后面的填充层重写
    META_ADVICE = ('压成一段', '不要逐条', '别当', '应写成', '这里应该', '不要写',
                   '统一写', '只保留', '建议改成', '建议写')
    for ln, val in list(notes.items()):
        if isinstance(val, tuple) and len(val) == 2 and any(m in val[1] for m in META_ADVICE):
            del notes[ln]

    # 人工校订层最高优先级：supervisor 之后再盖一次，避免旧 fix 顶掉人工改写
    for ln, txt in CURATED.get(beat, {}).items():
        cur = notes.get(int(ln))
        typ = cur[0] if cur and cur[0] in ('X', 'R') else 'S'
        notes[int(ln)] = (typ, txt)

    # 100% 覆盖层：给所有还没有注释的非空代码行补一条（不覆盖已有）
    fill_missing_notes(lines, notes, funcs, FUNCS, GLOSS, fb, beat)

    # 可读性统一层（2026-11-28）：所有行注过主谓宾/术语/箭头规范；SECT 区块标题不动
    for ln, val in list(notes.items()):
        if isinstance(val, tuple) and len(val) == 2 and val[0] != 'SECT':
            fixed = readable_note(val[1])
            if fixed:
                notes[ln] = (val[0], fixed)

    # 兜底修复：被批量替换成“这项游戏功能”的病句，按源码行重新生成
    for i, raw in enumerate(lines, 1):
        cur = notes.get(i)
        if not cur or '这项游戏功能' not in cur[1]:
            continue
        code = raw.strip()
        if re.match(r'^(?:else\s+)?if\s*\(', code):
            alt = '系统判断：如果%s' % _cond_cn(code, GLOSS, FUNCS)
        else:
            alt = readable_fallback(code, core=True, beat=_CURRENT_BEAT)
        if not alt or '这项游戏功能' in alt or '处理一项' in alt:
            alt = '待核：这一行的引擎调用没有可读语义（见源码行）'
        notes[i] = ('S', alt)

    # 声明行的“待核”措辞修正：声明不是引擎调用，按标准由函数摘要覆盖
    for i, raw in enumerate(lines, 1):
        cur = notes.get(i)
        if not cur or not cur[1].startswith('待核：这一行的引擎调用没有可读语义'):
            continue
        code = raw.strip()
        if re.match(r'^(?:var|int|float|bool|char\*?|char|Vector3|struct<\d+>)\s', code):
            notes[i] = ('S', '系统声明一个临时值（用途见函数摘要）')
        else:
            alt = readable_fallback(code, core=True, beat=_CURRENT_BEAT)
            if alt and '待核' not in alt and '处理一项' not in alt:
                notes[i] = ('S', alt)
            else:
                notes[i] = ('S', '待核：系统这一行只改内部值，没有玩家可见后果（见源码行）')

    # 数据表/返回行升级：把“第 N 种情况”“返回 joaat(...)”换成表项/名字
    for i, raw in enumerate(lines, 1):
        cur = notes.get(i)
        if not cur:
            continue
        t = cur[1]
        code = raw.strip()
        m = re.match(r'case\s+(-?\d+)\s*:', code)
        if m and re.match(r'^系统按条件分成第\s*-?\d+\s*种情况$', t):
            val = _case_value(lines, i - 1)
            if val.startswith('joaat('):
                gxt = _case_gxt(lines, i - 1)
                t2 = ('表项 %s → 「%s」的编号' % (m.group(1), gxt)) if gxt else ('表项 %s → 内部编号（无中文名）' % m.group(1))
            elif val and re.fullmatch(r'-?[\d.]+f?|"[^"]*"|\{.*\}', val.strip()):
                t2 = ('表项 %s → 一组坐标或数据' % m.group(1)) if val.strip().startswith('{') else '表项 %s → %s' % (m.group(1), val[:48])
            else:
                t2 = '表项 %s' % m.group(1)
            notes[i] = (cur[0], t2)
        elif t.startswith('系统返回 joaat('):
            gxt = _case_gxt(lines, i - 1)
            notes[i] = (cur[0], ('系统返回「%s」的编号' % gxt) if gxt else '系统返回一个内部编号（无中文名）')
        elif re.match(r'^系统返回 -?\d+$', t):
            notes[i] = (cur[0], '系统返回编号 %s' % t[len('系统返回 '):])

    # 非查表函数里的“表项 N 返回编号”是假表名：改成谓词回答（真查表函数保留）
    def_line = {name: ln for ln, name in funcs}
    func_end = {}
    for k, (a, name) in enumerate(funcs):
        func_end[name] = funcs[k + 1][0] - 1 if k + 1 < len(funcs) else len(lines)

    def _func_at(ln: int) -> str:
        for k, (a, name) in enumerate(funcs):
            b = funcs[k + 1][0] - 1 if k + 1 < len(funcs) else len(lines)
            if a <= ln <= b:
                return name
        return ''

    for i, raw in enumerate(lines, 1):
        cur = notes.get(i)
        if not cur:
            continue
        m = re.match(r'^表项\s*(-?\d+)\s+返回编号\s*(-?\d+)（内部编号，无中文名）$', cur[1])
        if not m:
            continue
        fn = _func_at(i)
        header = notes.get(def_line.get(fn, -1), ('', ''))[1] if fn else ''
        if '数据表' in header:
            continue
        val = int(m.group(2))
        notes[i] = ('S', '系统回答：成功' if val == 1
                    else ('系统回答：不成立' if val == 0 else '系统回答：结果 %s' % val))

    for i, raw in enumerate(lines, 1):
        cur = notes.get(i)
        if not cur:
            continue
        m = re.match(r'^系统回答：结果 (-?\d+)$', cur[1])
        if not m:
            continue
        fn = _func_at(i)
        defln = def_line.get(fn, -1) if fn else -1
        header = notes.get(defln, ('', ''))[1] if defln > 0 else ''
        body = '\n'.join(lines[defln - 1:func_end.get(fn, len(lines))]) if defln > 0 else ''
        ncase = len(re.findall(r'^\s*case\s', body, re.M))
        if ncase >= 10 or any(k in header for k in ('数据表', '编号', '档', '映射', '查表', '归并', '供上层', '表示')):
            continue
        _nm2 = load_names().get(beat) or {}
        _alias2 = (_nm2.get('funcs') or {}).get(fn)
        _note2 = (_nm2.get('func_notes') or {}).get(fn)
        if _alias2 or _note2:
            notes[i] = ('S', '系统返回编号 %s：%s用它区分不同结果' % (m.group(1), _alias2 or '本函数'))
            continue
        notes[i] = ('S', '待核：这个函数返回的数字没有对照说明（见函数首行）')

    for i, raw in enumerate(lines, 1):
        cur = notes.get(i)
        if not cur:
            continue
        m = re.fullmatch(r'表项 (-?\d+)', cur[1])
        if not m:
            continue
        if raw.strip().startswith('case '):
            notes[i] = ('S', '阶段 %s：脚本入口的一步' % m.group(1))
        else:
            notes[i] = ('S', '表项 %s（表里的一行）' % m.group(1))

    # 代码 token 清洗：func_()/X::Y/iLocal_/joaat()/->f_ 一律换成中性说法
    CODE_TOKEN = re.compile(r'(?:[A-Z][A-Z0-9_]*::[A-Za-z_]\w*|func_\d+|这个函数\(|[iufbsv]Local_\d+|joaat\(|->f_\d+)')
    for i, val in list(notes.items()):
        t = val[1]
        if not CODE_TOKEN.search(t):
            continue
        t = re.sub(r'这个函数\(.*$', '这个函数算出的结果', t)
        t = re.sub(r'这个函数\([^)]*\)', '这个函数算出的结果', t)
        t = re.sub(r'[A-Z][A-Z0-9_]*::[A-Za-z_]\w*\([^)]*\)', '这项游戏功能的结果', t)
        t = re.sub(r'func_\d+\([^)]*\)', '这个函数算出的结果', t)
        t = re.sub(r'[iufbsv]Local_\d+', '这个值', t)
        t = re.sub(r'joaat\([^)]*\)', '这个内部编号', t)
        t = re.sub(r'->f_\d+', '这个字段', t)
        notes[i] = (val[0], t)

    # 入口/摆点 case：把“脚本入口的一步”换成更准确的阶段说明
    for i, raw in enumerate(lines, 1):
        cur = notes.get(i)
        if not cur:
            continue
        m = re.fullmatch(r'阶段 (-?\d+)：脚本入口的一步(（见下面几行）)?', cur[1])
        if not m:
            continue
        fn = _func_at(i)
        header = notes.get(def_line.get(fn, -1), ('', ''))[1] if fn else ''
        if '摆点' in header or '变体' in header:
            notes[i] = ('S', '阶段 %s：按摆点变体选分支' % m.group(1))
        else:
            notes[i] = ('S', '阶段 %s：按这一步的条件选分支' % m.group(1))

    # 最后残留的“系统处理…”统一转成待核（真读不出玩家语义的原版调用）
    for i, val in list(notes.items()):
        if isinstance(val, tuple) and val[1].startswith('系统处理'):
            notes[i] = (val[0], '待核：系统这一行只改内部值，没有玩家可见后果（见源码行）')

    # 源码语义校订必须最后应用，不能再被旧监督快照/通用清洗覆盖。
    notes.update(source_semantic_overrides(lines, beat, notes=notes))
    # 最终展示口径：条件句如果没有点名执行者，统一补“系统判断：”，
    # 避免“如果标记等于0”这类片段被当成完整玩法句（不改条件本身的语义）。
    for k, v in list(notes.items()):
        if not (isinstance(v, tuple) and len(v) == 2):
            continue
        tag, txt = v
        if tag == 'SECT':
            continue
        s = str(txt).strip()
        if re.match(r'^(如果|否则)', s) and not any(w in s for w in SUBJECT_WORDS):
            notes[k] = (tag, '系统判断：' + s)

    # 具名原生函数的假“只改内部值”：生成后仍有可证动作就替换，避免把可读原生当哈希。
    for i, raw in enumerate(lines, 1):
        cur = notes.get(i)
        if not (isinstance(cur, tuple) and len(cur) == 2):
            continue
        txt = str(cur[1])
        if '只改内部值' not in txt and '源码只给哈希' not in txt:
            continue
        alt = readable_fallback(raw.strip(), core=True, beat=beat)
        if not alt:
            m = re.search(r'\bfunc_(\d+)\s*\(', raw)
            purpose = LOCAL_PURPOSE.get(beat, {}).get('func_' + m.group(1)) if m else ''
            if purpose:
                alt = '系统' + purpose
        if not alt and '只改内部值' in txt:
            m3 = re.search(r'\bfunc_(\d+)\s*\(', raw)
            _nm3 = load_names().get(beat) or {}
            alias3 = (_nm3.get('funcs') or {}).get('func_' + m3.group(1)) if m3 else ''
            if alias3:
                alt = '系统%s（具体后果见该函数首行）' % alias3
        if alt and '待核' not in alt and '哈希' not in alt and '只改内部值' not in alt:
            notes[i] = (cur[0], alt)

    # 函数首行兜底：命名真身里已有别名/说明时，标题不能被填充层换成泛句。
    GENERIC_HEAD = ('算一个数值', '做一步辅助处理', '检查一个条件', '处理演出', '处理语音',
                    '设置人物状态', '改一项全局数据', '设置一组事件数据', '检查一个事件开关')
    for _ln, _name in funcs:
        _al = _faliases.get(_name)
        _nt = _fnotes.get(_name)
        _cur = notes.get(_ln)
        _txt = _cur[1] if isinstance(_cur, tuple) and len(_cur) > 1 else ''
        if isinstance(_cur, tuple) and _cur[0] == 'SECT':
            _txt = ''
        if _al and (not _txt or any(g in _txt for g in GENERIC_HEAD)):
            _nts = str(_nt) if _nt else ''
            _nts = re.sub(r'[iufbsv]Local_\d+', '主步骤号', _nts).replace('switch', '分支')
            if _nts.startswith(str(_al)):
                _nts = _nts[len(str(_al)):].lstrip('：: ')
            notes[_ln] = ('S', ('系统%s：%s' % (_al, _nts[:150])) if _nts else '系统' + _al)
        elif _nt and (not _txt or any(g in _txt for g in GENERIC_HEAD)):
            notes[_ln] = ('S', '这个函数负责：%s' % str(_nt)[:150])

    # 用命名真身把"这个参数位/这个中间结果"换成具体名字（按行号定位所属函数）。
    _ranges = []
    for _i, (_ln0, _nm0) in enumerate(funcs):
        _end = funcs[_i + 1][0] - 1 if _i + 1 < len(funcs) else len(lines)
        _ranges.append((_ln0, _end, _nm0))
    _scopes = _nam.get('scopes') or []
    _fields = _nam.get('fields') or {}

    def _alias_at(_k):
        if not (isinstance(_k, int) and 0 < _k <= len(lines)):
            return ''
        _raw = lines[_k - 1]
        _fn = ''
        for _a, _b, _n in _ranges:
            if _a <= _k <= _b:
                _fn = _n
                break
        m = re.search(r'\b([iu]Param\d*)->f_(\d+)', _raw)
        if m and _fn:
            _key = '%s::%s.f_%s' % (_fn, m.group(1), m.group(2))
            _v = _fields.get(_key)
            if isinstance(_v, dict) and _v.get('alias'):
                return _v['alias']
        m = re.search(r'\b([iufbsv]Local_\d+)\.f_(\d+)', _raw)
        if m and _fn:
            _key = '%s::%s.f_%s' % (_fn, m.group(1), m.group(2))
            _v = _fields.get(_key)
            if isinstance(_v, dict) and _v.get('alias'):
                return _v['alias']
        m = re.search(r'\b([iufbsv]Var\d+|iVar\d+)', _raw)
        if m and _fn:
            for _sc in _scopes:
                if _sc.get('from', 0) <= _k <= _sc.get('to', 0):
                    _al = (_sc.get('vars') or {}).get(m.group(1))
                    if _al:
                        return _al
        return ''

    # 最终禁用词清洗：占位词/哈希前缀在正文里一律改成可读说法（保留哈希值本身）。
    for k, v in list(notes.items()):
        if not (isinstance(v, tuple) and len(v) == 2 and isinstance(v[1], str)):
            continue
        t = v[1]
        _al2 = _alias_at(k) if ('这个参数位' in t or '这个条件位' in t or '这个中间结果' in t) else ''
        if '系统回答：检查人物/物体还在不在' in t:
            t = '系统按上面的判断交回%s' % ('真' if '——是' in t else '假')
        if '检查人物/物体还在不在' in t:
            _kk = k if isinstance(k, int) else (int(k) if str(k).strip().isdigit() else 0)
            _raw = lines[_kk - 1] if 0 < _kk <= len(lines) else ''
            _m4 = re.search(r'\b(func_\d+)\s*\(', _raw)
            _al = ''
            if _m4:
                _al = ((load_names().get(_CURRENT_BEAT) or {}).get('funcs') or {}).get(_m4.group(1), '')
            if _al:
                t = '系统' + _al
            elif re.match(r'^return\b', _raw.strip()):
                t = '系统结束本函数并交回%s' % ('真' if 'true' in _raw else '假')
        if _al2:
            t = (t.replace('这个参数位', '「%s」' % _al2)
                  .replace('这个条件位', '「%s」' % _al2)
                  .replace('这个中间结果', '「%s」' % _al2))
        if '把这个计数加 1' in t:
            try:
                _k5 = int(k)
            except (TypeError, ValueError):
                _k5 = 0
            _raw5 = lines[_k5 - 1] if 0 < _k5 <= len(lines) else ''
            _mr = re.search(r'\b([iufbsv]Local_\d+)\+\+', _raw5)
            if _mr:
                _vn = _mr.group(1)
                _al = ((load_names().get(_CURRENT_BEAT) or {}).get('vars') or {}).get(_vn) or '这个计数'
                _dyn = (_STATE_DYN.get(_vn) or '下一步按新值选分支')
                t = '系统把%s推进 1：%s' % (_al, _dyn)
        if t.startswith('系统取玩家的编号'):
            _raw3 = ''
            if isinstance(k, int) or str(k).strip().isdigit():
                _k3 = k if isinstance(k, int) else int(str(k).strip())
                _raw3 = lines[_k3 - 1] if 0 < _k3 <= len(lines) else ''
            _neg3 = bool(re.search(r'!\s*(?:PLAYER|AUDIO|ENTITY)::', _raw3))
            _p = ''
            if 'IS_PLAYER_RIDING_TRAIN' in _raw3:
                _p = '玩家没在骑火车' if _neg3 else '玩家在骑火车'
            elif 'IS_PLAYER_FREE_AIMING(' in _raw3:
                _p = '玩家没在自由瞄准' if _neg3 else '玩家在自由瞄准'
            elif 'GET_ENTITY_PLAYER_IS_FREE_AIMING_AT' in _raw3:
                _p = '玩家准星对着一个实体' if not _neg3 else '玩家准星没对着实体'
            elif 'GET_PLAYER_INTERACTION_TARGET_ENTITY' in _raw3:
                _p = '玩家有交互目标' if not _neg3 else '玩家没有交互目标'
            elif re.search(r'==\s*PLAYER::PLAYER_ID', _raw3):
                _p = '这个人物是玩家本人'
            elif re.search(r'!=\s*PLAYER::PLAYER_ID', _raw3):
                _p = '这个人物不是玩家本人'
            else:
                _mf = re.search(r'\b(func_\d+)\s*\(', _raw3)
                _alf = ((load_names().get(_CURRENT_BEAT) or {}).get('funcs') or {}).get(_mf.group(1), '') if _mf else ''
                _p = (('「%s」没通过' % _alf) if _neg3 else ('「%s」通过' % _alf)) if _alf else '条件成立'
            t = '系统判断：如果' + _p + ('，另含 1 个条件（见依据）' if ('&&' in _raw3 or '||' in _raw3) else '')
        _kk2 = k if isinstance(k, int) else (int(k) if str(k).strip().isdigit() else 0)
        _raw2 = lines[_kk2 - 1] if 0 < _kk2 <= len(lines) else ''
        _is_curated = _kk2 in (CURATED.get(_CURRENT_BEAT) or {})
        if (not _is_curated and re.search(r'\bif\s*\(', _raw2)
                and ('&&' in _raw2 or '||' in _raw2)
                and not re.search(r'且|同时|都成立|另含|任一', t)):
            _inner = _raw2.strip()
            _inner = re.sub(r'^(?:else\s+)?if\s*\(', '', _inner)
            _sep = '&&' if '&&' in _raw2 else '||'
            _n = max(1, len(_split_top(_inner, _sep)) - 1)
            t = t + '，另含 %d 个条件（见依据 L%d）' % (_n, _kk2)
        t2 = (t.replace('这个临时值', '这个中间结果')
               .replace('这一项', '这条记录')
               .replace('这个临时数', '这个中间结果')
               .replace('如果如果', '如果')
               .replace('这个函数算出的结果', '上一步算出的结果'))
        # R1：比较右侧若是“这个值/这个中间结果”，用源码里的字面值替换，没有就写“另一个值”
        def _fix_cmp(_m):
            _op = _m.group(1)
            _raw4 = ''
            if isinstance(k, int) or str(k).strip().isdigit():
                _k4 = k if isinstance(k, int) else int(str(k).strip())
                _raw4 = lines[_k4 - 1] if 0 < _k4 <= len(lines) else ''
            if len(re.findall(r'(?:==|!=|>=|<=|>|<)', _raw4)) > 1:
                return '%s 另一侧的局部量' % _op
            _sh0 = re.search(r'(?:==|!=|>=|<=|>|<)\s*\(\s*1\s*<<\s*(\d+)\s*\)', _raw4)
            if _sh0:
                _n0 = int(_sh0.group(1))
                return '%s 第 %s 位（%d）' % (_op, _n0, 1 << _n0)
            _lit = re.search(r'(?:==|!=|>=|<=|>|<)\s*\(?\s*(-?\d+(?:\.\d+)?f?)', _raw4)
            if _lit:
                _v = _lit.group(1).rstrip('f')
                if float(_v) == int(float(_v)):
                    _v = str(int(float(_v)))
                return '%s %s' % (_op, _v)
            return '%s 另一侧的局部量' % _op
        t2 = re.sub(r'(等于|不等于|大于|小于|不小于|不大于)\s*这个(?:中间结果|值)', _fix_cmp, t2)
        t2 = re.sub(r'[iufbsv]Param\d+', '传入的值', t2)
        t2 = re.sub(r'第\s*传入的值\s*(条|位|格|项|号)',
                     lambda _m: {'条': '这条', '位': '那一位', '格': '那一格',
                                 '项': '那一项', '号': '对应编号'}[_m.group(1)], t2)
        t2 = (t2.replace('这个函数的结果', '上一步的结果')
                .replace('这个函数 置', '系统置')
                .replace('「「', '「').replace('」」', '」'))
        # 引号套引号会把句尾的 」 留在“等条件”前：统一去掉那一层
        t2 = t2.replace('」等条件同时成立', '等条件同时成立')
        # 两侧都是局部量的相等判断：写成“两个局部量相等/不相等”，不留“另一侧”这种空话。
        t2 = re.sub(r'[^，。；：]+?\s*(等于|不等于)\s*另一侧的局部量', 
                    lambda _m: '两个局部量%s' % ('相等' if _m.group(1) == '等于' else '不相等'), t2)
        t2 = re.sub(r'\b(PCF|PRF)_0x([0-9A-Fa-f]+)', r'\1 \2', t2)
        t2 = re.sub(r'\b_0x([0-9A-Fa-f]+)', r'哈希 \1', t2)
        if t2 != v[1]:
            notes[k] = (v[0], t2)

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
    naming = load_names().get(beat) or {}
    manual_notes = naming.get('notes') or {}
    beat_roles = ROLES.get(beat) or {}
    for name, g in _GLOSS.items():
        ln = int(g.get('line', 0))
        role = beat_roles.get(name)
        label = manual_notes.get(name) or (role[1] if role else (human(ln) or (g.get('label') or '')))
        d = {'l': label, 'c': int(g.get('count', 0)), 'n': ln}
        if g.get('value'):
            d['v'] = g['value']
            d['al'] = int(g.get('assign_line') or 0)
        vars_[name] = d
    # RDR2 全局变量（Global_35 玩家 / Global_36 玩家坐标）：不在 _GLOSS 里，单独补
    for name, label in GLOBAL_GLOSS.items():
        vars_[name] = {'l': manual_notes.get(name) or label, 'c': 0, 'n': 0, 'g': 1}

    source_refs = {}
    masked_lines = mask_non_code('\n'.join(lines)).split('\n')
    for lineno, code in enumerate(masked_lines, 1):
        for name in re.findall(r'\b(?:[iufbsv](?:Local_|ScriptParam_)\d+|Global_\d+)\b', code):
            source_refs[name] = source_refs.get(name, 0) + 1
            if name not in vars_:
                declaration = re.search(r'\b(?:int|float|bool|char\s*\*?|var|Vector3|struct<\d+>)\s+' + re.escape(name) + r'\b', code)
                vars_[name] = {'l': manual_notes.get(name) or '待核：此源码符号尚无人工角色解释',
                               'n': lineno if declaration else 0, 'first_ref': lineno,
                               'g': 1 if name.startswith('Global_') else 0}
    vars_ = {name: value for name, value in vars_.items() if name in source_refs}
    for name, value in vars_.items():
        value['c'] = source_refs[name]

    calls = {}
    for ln in lines:
        for m in re.finditer(r'\b(func_\d+)\s*\(', ln):
            calls[m.group(1)] = calls.get(m.group(1), 0) + 1

    funcs_ = {}
    for name, d in _FUNCS.items():
        verb = ((LOCAL_PURPOSE.get(beat) or {}).get(name)
                or (naming.get('func_notes') or {}).get(name)
                or (FUNC_VERB.get(beat) or {}).get(name, d.get('verb')))
        if not verb:
            continue
        ln = int(d.get('line', 0))
        funcs_[name] = {'v': verb, 'h': human(ln), 'n': ln,
                        'a': int(d.get('nargs', 0)), 'c': calls.get(name, 0),
                        'p': [x for x in (d.get('params') or []) if x][:4]}
    # 与审计共享真源边界，补struct返回型和__SCRIPT；旧自动提取不得漏函数/错挂作用域。
    actual = {name: ln for ln, name in source_functions({'rows': lines})}
    funcs_ = {name: value for name, value in funcs_.items() if name in actual}
    for name, ln in actual.items():
        header = mask_non_code(lines[ln - 1])
        params = list(dict.fromkeys(re.findall(r'\b[iufbsv]Param\d+\b', header)))
        entry = funcs_.setdefault(name, {'v': '待核：尚未逐函数核实输入输出和副作用', 'c': calls.get(name, 0), 'a': len(params), 'p': []})
        entry['n'] = ln
        entry['h'] = human(ln)
    return {'vars': vars_, 'funcs': funcs_, 'nat': NAT_MAP, 'ns': NS_MAP}


def build_one(path, outdir, mapinfo=None):
    beat = os.path.splitext(os.path.basename(path))[0]
    lines = open(path, encoding='utf-8', errors='replace').read().split('\n')
    if lines and lines[-1] == '':
        lines = lines[:-1]
    notes, funcs, funcmap = build_notes(lines, beat, mapinfo)
    data = {'beat': beat, 'source_sha256': hashlib.sha256(('\n'.join(lines) + '\n').encode('utf-8')).hexdigest(),
            'rows': lines, 'notes': {str(k): list(v) for k, v in notes.items()},
            'funcs': funcmap,
            'meta': build_meta(beat, notes, lines),
            'buckets': (mapinfo or {}).get('buckets', []),
            'funcbucket': (mapinfo or {}).get('funcbucket', {}),
            'names': load_names().get(beat, {}),
            'quality': {'status': 'draft', 'reason': '全量语义/字段/控制流与独立监督尚未通过；有注释或校订条目不等于完成'}}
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

