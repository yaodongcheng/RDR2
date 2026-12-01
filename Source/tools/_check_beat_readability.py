#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""逐行注释可读性体检（只读）。

口径（与 docs/随机事件文档_工作标准.md §4.1.3 一致）：
  * 每一行实质代码都要有注释，不再"认不出就留空"；
  * 注释必须是"谁 + 做什么 + 对谁/结果"，主语只能是玩家/系统/医生/伤者/马/女人/她/他/敌人等；
  * 禁止代码术语（置位、句柄、参数、标志位、bit、iVar、func_、return…）；
  * 禁止把"改写为/推测/待核"当正文；真未知写"待核：原因"；
  * 状态机/写状态行必须写出"玩家看到什么 + 系统把阶段记成几"，不能只写"→ 阶段 N"。

用法：
    python -X utf8 tools/_check_beat_readability.py --event 050
    python -X utf8 tools/_check_beat_readability.py --all --limit 40
    python -X utf8 tools/_check_beat_readability.py --event 023 --strict

退出码 1 = 核心区有硬失败。
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(os.environ.get("RDR2_ROOT") or r"D:/BrainMaker/大镖客2解包分析")

EVENTS = {
    "050": {
        "beat": "beat_injured_rider",
        "source": ROOT / "raw" / "script_full" / "1491.50" / "beat_injured_rider.c",
        "notes": ROOT / "export" / "script_viewer" / "data" / "beat_injured_rider.js",
        "var": "iLocal_886",
        "core": [(496, 600), (859, 947), (1200, 1400), (2249, 2330), (2331, 3513), (3065, 3190)],
    },
    "023": {
        "beat": "beat_dark_alley_stabber",
        "source": ROOT / "大镖客2随机事件分析" / "01_原材料" / "01_游戏脚本" / "beat_dark_alley_stabber.c",
        "notes": ROOT / "export" / "script_viewer" / "data" / "beat_dark_alley_stabber.js",
        "var": "iLocal_647",
        "core": [(2225, 3030), (6400, 6500)],
    },
    # 025 瓦伦丁女杀手：本轮范围为 050+025（023 不在范围）。core 只框住入口/主事件/
    # 收尾与台词机；其余实质行由 --quality 的全量口径兜住，不靠 core 放水。
    "025": {
        "beat": "beat_dead_john",
        "source": ROOT / "大镖客2随机事件分析" / "01_原材料" / "01_游戏脚本" / "beat_dead_john.c",
        "notes": ROOT / "export" / "script_viewer" / "data" / "beat_dead_john.js",
        "var": "iLocal_1026",
        "core": [(886, 1400), (3283, 3950), (8784, 9950)],
    },
}

SUBJECTS = ("玩家", "系统", "医生", "伤者", "马", "女人", "她", "他", "它", "敌人", "亚瑟", "约翰",
            "警察", "路人", "尸体", "演出", "画面", "屏幕", "镜头", "地图", "这个函数")

BANNED = ("置位标志", "判标志", "句柄", "参数", "原语", "标志位", "位标志", "赋值", "调用",
          "数组", "循环", "指针", "枚举", "结构体", "构造函数", "投射", "偏移", "返回值",
          "这一项", "这个临时值", "开关/分支标志", "NPC", "::", "joaat(", "_0x",
          "bit", "flag", "iVar", "uLocal", "sLocal", "fLocal", "iLocal_", "func_", "return",
          "switch", "case ", "break", "if (", "else")

ARTIFACT = ("改写为", "建议", "应当改成", "这里应该", "这里改为", "注释要", "要写清", "可标成", "应标", "不要猜", "不要编")
UNCERTAIN_BARE = ("待核", "推测")

GENERIC = re.compile(r"^(过渡|切演出段|分支\s*-?\d+（按|状态\s*-?\d+$|阶段\s*-?\d+$|"
                     r"处理声音|操作演出|等关键动作|未使用|引用/占位)")

TEMPLATES = [
    # 2026-12-01 监督第五次复核固化的四类残句（清完再加闸门，防生成器回潮）
    ("比较两侧无对象", re.compile(r"(等于|大于|小于|不等于)\s*这个(中间结果|值)")),
    ("平方单位写成米", re.compile(r"距离平方[^\n]{0,20}?(大于|小于|不小于|大于等于)\s*\d+\s*米")),
    ("或链写成都成立", re.compile(r"或[^。]{0,40}?都成立")),
    ("另含后接子句", re.compile(r"另含[^。]{0,20}?(且|或)")),
    ("重复如果", re.compile(r"如果如果")),
    ("乱码连接", re.compile(r"都成立(且|或)")),
    ("双界重复", re.compile(r"大于\s*(-?\d+(?:\.\d+)?).{0,40}?小于\s*\1")),
    ("比较无对象", re.compile(r"(等于|大于|小于|不等于|超过|不到)\s*(这个值|这个中间结果|另一个值)")),
    ("破句对应的", re.compile(r"对应的(条|位|格|项|号)")),
    ("破句第传入值", re.compile(r"第\s*传入的值")),
    ("改稿指令", re.compile(r"要写死")),
    ("自增无后果", re.compile(r"^系统把这个计数加 1$")),
    ("执行小步骤", re.compile(r"^系统执行这一段的一个小步骤$")),
    ("执行这一行", re.compile(r"^系统执行这一行$")),
    ("执行一个步骤", re.compile(r"^系统执行一个.+步骤$")),
    ("处理一项", re.compile(r"^系统处理一项")),
    ("判断条件", re.compile(r"^系统判断这个条件")),
    ("把这一项设成", re.compile(r"^系统把这一项设成")),
    ("更新临时值", re.compile(r"^系统更新这个临时值$")),
    ("声明临时值", re.compile(r"^系统声明一个临时值(（这个值）)?$")),
    ("按条件第N种", re.compile(r"^系统按条件分成第\s*-?\d+\s*种情况$")),
    ("重复这一段", re.compile(r"^系统重复这一段")),
    ("表项设成", re.compile(r"^系统表项.+把这一项设成")),
    ("表项空", re.compile(r"^系统表项\s*-?\d+\s*$")),
    ("返回编号", re.compile(r"^系统返回编号")),
    ("算出的值", re.compile(r"^系统把这个值设成上面算出的值$")),
    ("把这一项设成", re.compile(r"^系统把这一项设成")),
    ("记进这一项", re.compile(r"记进这一项")),
    ("条件空", re.compile(r"^如果这个条件成立$")),
    ("辅助处理", re.compile(r"^系统做一步辅助处理$")),
    ("人物状态", re.compile(r"^系统设置这个人物的状态$")),
]

STATEMENT = re.compile(r"^\s*(?:case\b|switch\b|if\b|else\s+if\b|for\b|while\b|return\b|"
                       r"[A-Z][A-Z0-9_]*::|\w+\s*=|func_\d+|TASK::|PED::|ENTITY::|ANIMSCENE::|"
                       r"break\b|continue\b)")


def load_js(path: Path) -> dict:
    text = path.read_text(encoding="utf-8")
    return json.JSONDecoder().raw_decode(text[text.index("=") + 1:])[0]


def substantive(line: str) -> bool:
    t = line.strip()
    if not t or t in ("{", "}", "};", "else", "break;", "continue;", "#pragma region Statics", "#pragma endregion"):
        return False
    if t.startswith("//") or t.startswith("#"):
        return False
    if re.match(r"^return\b", t):
        return False
    return bool(STATEMENT.match(t))


def has_subject(note: str) -> bool:
    raw = note.strip()
    if raw.startswith("待核："):
        return True
    if raw.startswith("【区块"):
        # 区块横条是结构性标题（【区块 X】名称 ｜ 行数 ｜ 说明），不按逐行句子要求主语；
        # 但说明段仍须以“系统/玩家/医生…”开头，防止把模板空话混进来。
        tail = note.split("｜")[-1].strip()
        return any(tail.startswith(s) for s in SUBJECTS)
    if re.match(r"^(阶段|状态|分支)\s*-?\d+\s*(?:（[^）]*）)?\s*[：:]", raw):
        return True
    if re.match(r"^表项\s*-?\d+", raw):
        return True
    cond = bool(re.match(r"^(如果|只要|当|每|一旦|若|否则)", raw))
    t = re.sub(r"^(阶段|状态|分支)\s*-?\d+\s*(?:（[^）]*）)?\s*[：:]\s*", "", raw)
    t = re.sub(r"^【[^】]*】\s*", "", t)
    while t.startswith("否则"):
        t = t[2:].lstrip()
    if t.startswith("如果"):
        t = t[2:].lstrip()
    if any(t.startswith(s) for s in SUBJECTS):
        return True
    if cond:
        # 条件句允许主语出现在条件后面，但整句必须点名一个执行者；
        # 纯“如果标记等于0”没有主语，仍判硬问题。
        return any(s in t for s in SUBJECTS)
    return False


FUNC_DEF = re.compile(r"^\s*(?:[\w*<>]+\s+)+((?:func_\d+|__EntryFunction__|__SCRIPT))\s*\([^;]*\)\s*$")
REFERENCE = r"\*?\s*[A-Za-z_]\w*(?:(?:\.|->)[A-Za-z_]\w*|\[[^\]]+\])*"


def code_mask(text: str) -> str:
    """Keep newlines/offsets but hide comments and quoted strings from structural scans."""
    return re.sub(r'//[^\n]*|/\*[\s\S]*?\*/|"(?:\\.|[^"\\])*"',
                  lambda m: ''.join('\n' if c == '\n' else ' ' for c in m[0]), text)


def automatic_required(lines: list[str]) -> dict[int, set[str]]:
    """Discover every switch reference, its case labels, all writes and address-taking.

    This is independent of old hand-picked main-machine ranges and generated graph JSON.
    Address-taking is conservatively required: a helper may write through that argument.
    Non-reference selectors (e.g. switch(func_15())) are tables, not state variables.
    """
    masked = code_mask('\n'.join(lines))
    required: dict[int, set[str]] = {}
    def add(offset, reason):
        ln = masked.count('\n', 0, offset) + 1
        required.setdefault(ln, set()).add(reason)
    refs = set()
    function_starts = []
    offset = 0
    for line in masked.splitlines(keepends=True):
        if FUNC_DEF.match(line.strip()):
            function_starts.append(offset)
        offset += len(line)
    def reference_scope(ref, offset):
        if re.match(r'\*?(?:[iufbsv]Local_\d+|Global_\w+)', ref):
            return 0, len(masked)
        # Parameters and temporaries are lexical locals: never spread one name across functions.
        start = max((a for a in function_starts if a <= offset), default=0)
        end = next((a for a in function_starts if a > offset), len(masked))
        return start, end
    for match in re.finditer(r'\bswitch\s*\(\s*(' + REFERENCE + r')\s*\)\s*\{', masked):
        ref = re.sub(r'\s+', '', match[1])
        refs.add((ref, *reference_scope(ref, match.start())))
        add(match.start(), 'state-switch')
        depth = 1
        for token in re.finditer(r'\{|\}|\bcase\s+[^:]+:|\bdefault\s*:', masked[match.end():]):
            value = token[0]
            if value == '{':
                depth += 1
            elif value == '}':
                depth -= 1
                if not depth:
                    break
            elif depth == 1:
                add(match.end() + token.start(), 'state-case')
    for ref, scope_start, scope_end in refs:
        # Permit whitespace inside dereferenced/field references; keep identifier boundaries.
        rx = r'(?<![\w.])' + r'\s*'.join(re.escape(c) for c in ref) + r'(?![\w.])'
        for match in re.finditer(rx, masked[scope_start:scope_end]):
            start, end = scope_start + match.start(), scope_start + match.end()
            before, after = masked[max(0, start-120):start], masked[end:]
            if (re.match(r'\s*(?:=(?!=)|<<=|>>=|[+\-*/%&|^]=|\+\+|--)', after)
                    or re.search(r'(?:\+\+|--|&\s*\(?)\s*$', before)):
                add(start, 'state-write-or-out')
    for i, line in enumerate(masked.splitlines(), 1):
        if FUNC_DEF.match(line):
            required.setdefault(i, set()).add('function-summary')
    return required


def check_event(key: str, *, lines=None, notes=None) -> dict:
    cfg = EVENTS[key]
    if lines is None:
        lines = cfg["source"].read_text(encoding="utf-8", errors="replace").splitlines()
    if notes is None:
        notes = load_js(cfg["notes"]).get("notes") or {}
    notes = {str(k): v for k, v in notes.items()}
    required = automatic_required(lines)
    rows = []
    for i, line in enumerate(lines, 1):
        if not substantive(line) and i not in required:
            continue
        note = notes.get(str(i))
        text = note[1] if isinstance(note, (list, tuple)) and len(note) > 1 else ""
        rows.append({"line": i, "code": line.strip(), "note": text})

    def in_core(ln: int) -> bool:
        return ln in required or any(a <= ln <= b for a, b in cfg["core"])

    for r in rows:
        r["core"] = in_core(r["line"])

    core_rows = [r for r in rows if r["core"]]
    missing = [r for r in rows if not r["note"]]
    core_missing = [r for r in core_rows if not r["note"]]
    banned = [(r, [w for w in BANNED if w in r["note"]]) for r in rows if r["note"]]
    banned = [(r, h) for r, h in banned if h]
    no_subject = [r for r in rows if r["note"] and not has_subject(r["note"])]
    artifacts = [r for r in rows if r["note"] and any(a in r["note"] for a in ARTIFACT)]
    # "待核：原因" / "推测：原因" 允许保留；裸的"待核/推测"才算硬问题
    for r in rows:
        n = r["note"]
        if not n:
            continue
        for w in UNCERTAIN_BARE:
            if w in n and not re.search(w + r"\s*[：:]", n):
                artifacts.append(r)
                break
    unresolved = [r for r in rows if any(word in r['note'] for word in ('待核', '推测'))]
    # A readable, named native is not an unidentified hash. Do not hide it in the unknown bucket.
    named_native = re.compile(r'\b[A-Z][A-Z0-9_]*::(?!_0x[0-9A-Fa-f]+\b)[A-Za-z_][A-Za-z0-9_]*\s*\(')
    false_unknown = [r for r in unresolved if named_native.search(r['code'])
                     and not re.search(r'::_0x[0-9A-Fa-f]+\s*\(', r['code'])
                     and any(reason in r['note'] for reason in
                             ('源码只给哈希', '只改内部值', '引擎调用没有可读语义', '只给了哈希'))]
    generic = [r for r in rows if r["note"] and GENERIC.search(r["note"])]
    template_notes = []
    for r in rows:
        for label, rx in TEMPLATES:
            if rx.search(r["note"]):
                template_notes.append((r, label))
                break
    long_notes = [r for r in rows if len(r["note"]) > 100]
    func_defs = [i for i, reasons in required.items() if 'function-summary' in reasons]
    func_noted = [i for i in func_defs if (notes.get(str(i)) or ["", ""])[1]]
    # A nonempty function header is not a summary. Fail generic/tautological titles too.
    summary_generic = re.compile(r'函数\s+.*定义|用途.*未识别|做一步辅助处理|'
                                 r'执行一个.+步骤|检查一个条件|算一个数值|'
                                 r'^(?:系统)?(?:处理演出|处理语音|设置人物状态|改一项全局数据|'
                                 r'设置一组事件数据|检查一个事件开关)[。；]?$')
    bad_summaries = [r for r in rows if r['line'] in func_defs and r['note']
                     and summary_generic.search(r['note'])]
    # Numeric state writes without a consequence are not planner-readable.
    state_without_effect = [r for r in rows if 'state-write-or-out' in required.get(r['line'], set())
                            and r['note'] and re.fullmatch(
                                r'(?:系统)?(?:把)?(?:阶段|状态)(?:记成|设成|迁移)?\s*[：:→]?\s*-?\d+[。；]?', r['note'])]

    # 源码是“函数返回值与阈值比较”，注里只写“通过”而丢掉阈值 → 事实错。
    _threshold = re.compile(r'(?<![<>])(?:>=|<=|>|<)(?![<>])\s*-?\d+(?:\.\d+)?f?')
    lost_threshold = [r for r in rows if r['note'] and '通过' in r['note']
                      and _threshold.search(r['code']) and not re.search(r'\d', r['note'])]

    # 源码是正向 DOES_ENTITY_EXIST，注却写“还没出现” → 极性反的事实错。
    _exist_neg = re.compile(r'还没出现|尚未出现|没有出现')
    exist_polarity = [r for r in rows if r['note'] and _exist_neg.search(r['note'])
                      and re.search(r'DOES_ENTITY_EXIST', r['code'])
                      and not re.search(r'!\s*(?:\w+::)?DOES_ENTITY_EXIST', r['code'])]

    def core_only(items):
        return [x for x in items if (x[0] if isinstance(x, tuple) else x)["core"]]

    def pct(a, b):
        return f"{a / b:.1%}" if b else "—"

    return {
        "key": key, "cfg": cfg, "rows": rows, "core_rows": core_rows,
        "missing": missing, "core_missing": core_missing,
        "banned": banned, "no_subject": no_subject, "artifacts": artifacts,
        "generic": generic, "long_notes": long_notes, "template_notes": template_notes,
        "func_defs": len(func_defs), "func_noted": len(func_noted),
        "automatic_required": required, "bad_summaries": bad_summaries,
        "state_without_effect": state_without_effect,
        "lost_threshold": lost_threshold,
        "exist_polarity": exist_polarity,
        "core_templates": core_only(template_notes),
        "unresolved": unresolved, "false_unknown": false_unknown,
        "core_banned": core_only(banned), "core_no_subject": core_only(no_subject),
        "core_artifacts": core_only(artifacts), "core_generic": core_only(generic),
        "summary": {
            "substantive": len(rows), "noted": len(rows) - len(missing),
            "coverage": pct(len(rows) - len(missing), len(rows)),
            "core_substantive": len(core_rows), "core_noted": len(core_rows) - len(core_missing),
            "core_coverage": pct(len(core_rows) - len(core_missing), len(core_rows)),
        },
    }


def print_fail(label: str, items: list, limit: int, render) -> None:
    print(f"\n-- {label}（{len(items)}）")
    for x in items[:limit]:
        print("   ", render(x))
    if len(items) > limit:
        print(f"    ... 还有 {len(items) - limit} 条，见报告")


def self_test() -> None:
    lines = ['void func_900()', '{', 'switch (sLocal_1.f_2)', '{', 'case 0:',
             'sLocal_1.f_2++;', 'break;', '}', '}', 'void func_901()', '{',
             'sLocal_1.f_2 = 7;', 'helper(&sLocal_1.f_2);', '}',
             '// sLocal_1.f_2 = 88;', 'char* text = "sLocal_1.f_2 = 99;";']
    required = automatic_required(lines)
    assert all(i in required for i in (1, 3, 5, 6, 10, 12, 13)), required
    assert not any(i in required for i in (15, 16)), required
    notes = {i: ('S', '系统让伤者逃离玩家') for i in required}
    positive = check_event('050', lines=lines, notes=notes)
    assert not positive['core_missing'] and not positive['bad_summaries']
    for ln in (1, 6, 10, 12, 13):
        mutated = dict(notes)
        mutated.pop(ln)
        assert any(r['line'] == ln for r in check_event('050', lines=lines, notes=mutated)['core_missing'])
    mutated = dict(notes)
    mutated[10] = ('S', '系统做一步辅助处理')
    assert check_event('050', lines=lines, notes=mutated)['bad_summaries']
    locals_test = ['void func_1(int iParam0)', '{', 'switch (iParam0)', '{', 'case 0:',
                   'iParam0 += 1;', '}', '}', 'void func_2(int iParam0)', '{',
                   'if (func_3())', '{', 'iParam0 = 9;', '}', '}',
                   'void func_3()', '{', '++    sLocal_1.f_2;', 'helper(&(sLocal_1.f_2));', '}',
                   'void func_4()', '{', 'switch (sLocal_1.f_2)', '{', 'case 0:', 'break;', '}', '}']
    scoped = automatic_required(locals_test)
    assert 6 in scoped and 13 not in scoped, scoped
    assert 18 in scoped and 19 in scoped, scoped
    shifts = ['void __SCRIPT()', '{', 'int iVar0 = 0;', 'switch (iVar0)', '{',
              'case 0:', 'iVar0 <<= 1;', 'iVar0 >>= 1;', '}', '}',
              'void func_4()', '{', 'iVar0 <<= 1;', '}']
    shifted_required = automatic_required(shifts)
    assert all(i in shifted_required for i in (1, 3, 7, 8)) and 13 not in shifted_required, shifted_required
    shift_notes = {i: ('S', '系统让伤者逃离玩家') for i in shifted_required}
    assert not check_event('050', lines=shifts, notes=shift_notes)['core_missing']
    for missing in (1, 7, 8):
        mutated_shifts = dict(shift_notes)
        mutated_shifts.pop(missing)
        assert any(r['line'] == missing for r in check_event('050', lines=shifts, notes=mutated_shifts)['core_missing'])
    mutated = dict(notes)
    mutated[12] = ('S', '系统把阶段记成 7')
    assert check_event('050', lines=lines, notes=mutated)['state_without_effect']
    mutated[12] = ('S', '系统做一步辅助处理')
    assert check_event('050', lines=lines, notes=mutated)['core_templates']
    native_lines = ['EVENT::REMOVE_SHOCKING_EVENT(event);', 'MISC::_0xABC0123456789DEF(entity);']
    unknown_notes = {1: ('S', '待核：源码只给哈希，尚无动作释义'),
                     2: ('S', '待核：哈希原生函数尚无可靠签名，需补签名证据')}
    unknown_result = check_event('050', lines=native_lines, notes=unknown_notes)
    assert len(unknown_result['false_unknown']) == 1 and hard_count(unknown_result) > 0
    unknown_notes[1] = ('S', '系统移除指定的惊扰事件')
    true_pending = check_event('050', lines=native_lines, notes=unknown_notes)
    assert not true_pending['false_unknown'] and len(true_pending['unresolved']) == 1
    assert hard_count(true_pending) == 0 and hard_count(true_pending, quality=True) > 0
    resolved_lines = [native_lines[0], 'ENTITY::GET_ENTITY_COORDS(entity, false, false);']
    unknown_notes[2] = ('S', '系统读取指定人物的位置')
    resolved = check_event('050', lines=resolved_lines, notes=unknown_notes)
    assert hard_count(resolved, quality=True) == 0
    assert has_subject('系统让伤者逃离') and has_subject('如果玩家靠近，系统开始演出')
    assert not has_subject('如果标记等于 0')  # 条件句无执行者，仍是硬问题
    print('READABILITY SELFTEST PASS: true-pending records retained and block quality; named-native fake unknown hard-fails; __SCRIPT summary / field ++ / prefix ++ / compound and <<= >>= updates / external write / helper &(field) / summaries / lexical parameter scope / comment-string exclusion; missing, numeric-only and generic negatives caught; conditional subject required')


def hard_count(r, *, quality=False, strict=False):
    hard = (len(r['core_missing']) + len(r['core_banned']) + len(r['core_no_subject'])
            + len(r['core_artifacts']) + len(r['core_generic']) + len(r['bad_summaries'])
            + len(r['state_without_effect']) + len(r['core_templates']) + len(r['false_unknown'])
            + len(r['lost_threshold']) + len(r['exist_polarity']))
    if quality:
        hard += (len(r['template_notes']) - len(r['core_templates'])
                 + len(r['banned']) - len(r['core_banned'])
                 + len(r['no_subject']) - len(r['core_no_subject'])
                 + len(r['artifacts']) - len(r['core_artifacts'])
                 + len(r['generic']) - len(r['core_generic'])
                 + len(r['missing']) - len(r['core_missing']) + len(r['unresolved']))
    if strict and not quality:
        hard += len(r['missing'])
    return hard


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="逐行注释可读性体检")
    ap.add_argument("--event", action="append", choices=sorted(EVENTS))
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--strict", action="store_true", help="全量行也要求 100% 覆盖")
    ap.add_argument("--quality", action="store_true", help="总质量门：全量术语/空话/裸待核硬失败，具体原因待核保留但阻塞总质量")
    ap.add_argument("--limit", type=int, default=25)
    ap.add_argument("--generated", action="store_true", help="在内存里生成当前注释，不改共享阅读器数据")
    ap.add_argument("--self-test", action="store_true", help="运行自动覆盖正负测试后退出")
    args = ap.parse_args(argv)
    if args.self_test:
        self_test()
        return 0
    keys = sorted(EVENTS) if args.all or not args.event else args.event
    fails = 0
    for key in keys:
        if args.generated:
            from rdr2_script_viewer import build_notes
            lines = EVENTS[key]['source'].read_text(encoding='utf-8', errors='replace').splitlines()
            built = build_notes(lines, beat=EVENTS[key]['beat'])
            r = check_event(key, lines=lines, notes=built[0])
        else:
            r = check_event(key)
        s = r["summary"]
        print(f"\n=== {key} {r['cfg']['beat']} ===")
        print(f"  实质行 {s['substantive']} / 有注 {s['noted']} / 覆盖 {s['coverage']}")
        print(f"  核心区 {s['core_substantive']} / 有注 {s['core_noted']} / 覆盖 {s['core_coverage']}")
        print(f"  函数首行有注 {r['func_noted']}/{r['func_defs']}（仅覆盖计数，不代表摘要语义已审）")
        print_fail('已命名原生函数假未知（硬）', r['false_unknown'], args.limit,
                   lambda x: f"L{x['line']:<5} {x['code'][:50]} | {x['note'][:70]}")
        print_fail('未决语义（总质量阻塞；保留具体原因，不当已核）', r['unresolved'], args.limit,
                   lambda x: f"L{x['line']:<5} {x['code'][:45]} | {x['note'][:70]}")
        print(f"  自动必检 {len(r['automatic_required'])} 行（全部状态写入/输出实参、状态case、函数摘要）")
        print_fail("函数摘要空话（硬）", r["bad_summaries"], args.limit,
                   lambda x: f"L{x['line']:<5} {x['note'][:80]}")
        print_fail("状态写入无后果（硬）", r["state_without_effect"], args.limit,
                   lambda x: f"L{x['line']:<5} {x['note'][:80]}")
        print_fail("核心区空白（硬）", r["core_missing"], args.limit,
                   lambda x: f"L{x['line']:<5} {x['code'][:70]}")
        print_fail("核心区术语（硬）", r["core_banned"], args.limit,
                   lambda x: f"L{x[0]['line']:<5} {x[1]} | {x[0]['note'][:64]}")
        print_fail("核心区无主语（硬）", r["core_no_subject"], args.limit,
                   lambda x: f"L{x['line']:<5} {x['note'][:80]}")
        print_fail("核心区审稿腔（硬）", r["core_artifacts"], args.limit,
                   lambda x: f"L{x['line']:<5} {x['note'][:80]}")
        print_fail("核心区通用模板（硬）", r["core_generic"], args.limit,
                   lambda x: f"L{x['line']:<5} {x['note'][:80]}")
        print_fail("全量术语（总质量硬／基础提示）", r["banned"], args.limit,
                   lambda x: f"L{x[0]['line']:<5} {x[1]} | {x[0]['note'][:64]}")
        print_fail("全量无主语（总质量硬／基础提示）", r["no_subject"], args.limit,
                   lambda x: f"L{x['line']:<5} {x['note'][:80]}")
        print_fail("全量审稿腔（总质量硬／基础提示）", r["artifacts"], args.limit,
                   lambda x: f"L{x['line']:<5} {x['note'][:80]}")
        print_fail("全量通用模板（总质量硬／基础提示）", r["generic"], args.limit,
                   lambda x: f"L{x['line']:<5} {x['note'][:80]}")
        print_fail("过长注释（提示）", r["long_notes"], args.limit,
                   lambda x: f"L{x['line']:<5} {len(x['note'])} 字 | {x['note'][:60]}")
        print_fail("全量空白（总质量硬／基础提示）", r["missing"], args.limit,
                   lambda x: f"L{x['line']:<5} {x['code'][:70]}")
        print_fail("模板空话（硬/提示）", r["template_notes"], args.limit,
                   lambda x: f"L{x[0]['line']:<5} [{x[1]}] {x[0]['note'][:64]}")
        print(f"  模板空话 {len(r['template_notes'])}/{len(r['rows'])}"
              f"（{len(r['template_notes']) / len(r['rows']):.1%}）")
        # Real unknowns remain valid records but block total semantic-quality acceptance.
        hard = hard_count(r, quality=args.quality, strict=args.strict)
        fails += 1 if hard else 0
        print(f"  -> 硬问题 {hard} 条")
    print(f"\n=== BEAT READABILITY: {'PASS' if not fails else 'FAIL'} ===")
    print(f"events={len(keys)} fail={fails}")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())