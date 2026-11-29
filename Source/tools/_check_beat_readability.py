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
}

SUBJECTS = ("玩家", "系统", "医生", "伤者", "马", "女人", "她", "他", "它", "敌人", "亚瑟", "约翰",
            "警察", "路人", "尸体", "演出", "画面", "屏幕", "镜头", "地图", "这个函数")

BANNED = ("置位标志", "判标志", "句柄", "参数", "原语", "标志位", "位标志", "赋值", "调用",
          "数组", "循环", "指针", "枚举", "结构体", "构造函数", "投射", "偏移", "返回值",
          "这一项", "这个临时值", "开关/分支标志", "NPC", "::", "joaat(", "_0x",
          "bit", "flag", "iVar", "uLocal", "sLocal", "fLocal", "iLocal_", "func_", "return",
          "switch", "case ", "break", "if (", "else")

ARTIFACT = ("改写为", "建议", "应当改成", "这里应该", "这里改为")
UNCERTAIN_BARE = ("待核", "推测")

GENERIC = re.compile(r"^(过渡|切演出段|分支\s*-?\d+（按|状态\s*-?\d+$|阶段\s*-?\d+$|"
                     r"处理声音|操作演出|等关键动作|未使用|引用/占位)")

TEMPLATES = [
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
    if note.strip().startswith("待核："):
        return True
    if re.match(r"^(阶段|状态|分支)\s*-?\d+\s*(?:（[^）]*）)?\s*[：:]", note.strip()):
        return True
    if re.match(r"^表项\s*-?\d+", note.strip()):
        return True
    if re.match(r"^(如果|只要|当|每|一旦|若|否则)", note.strip()):
        return True
    t = re.sub(r"^(阶段|状态|分支)\s*-?\d+\s*(?:（[^）]*）)?\s*[：:]\s*", "", note.strip())
    t = re.sub(r"^【[^】]*】\s*", "", t)
    if any(t.startswith(s) for s in SUBJECTS):
        return True
    if re.match(r"^(如果|只要|当|每|一旦|若)", t):
        head = re.split(r"[，,。；;]", t)[0]
        return any(s in head for s in SUBJECTS)
    return False


def check_event(key: str) -> dict:
    cfg = EVENTS[key]
    lines = cfg["source"].read_text(encoding="utf-8", errors="replace").splitlines()
    notes = load_js(cfg["notes"]).get("notes") or {}
    rows = []
    for i, line in enumerate(lines, 1):
        if not substantive(line):
            continue
        note = notes.get(str(i))
        text = note[1] if isinstance(note, (list, tuple)) and len(note) > 1 else ""
        rows.append({"line": i, "code": line.strip(), "note": text})

    def in_core(ln: int) -> bool:
        return any(a <= ln <= b for a, b in cfg["core"])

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
    generic = [r for r in rows if r["note"] and GENERIC.search(r["note"])]
    template_notes = []
    for r in rows:
        for label, rx in TEMPLATES:
            if rx.search(r["note"]):
                template_notes.append((r, label))
                break
    long_notes = [r for r in rows if len(r["note"]) > 100]
    FUNC_DEF = re.compile(r"^\s*(?:[\w\*\s]+?)\b(func_\d+)\s*\([^;]*\)\s*$")
    func_defs = [i for i, line in enumerate(lines, 1) if FUNC_DEF.match(line.strip())]
    func_noted = [i for i in func_defs if (notes.get(str(i)) or ["", ""])[1]]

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


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="逐行注释可读性体检")
    ap.add_argument("--event", action="append", choices=sorted(EVENTS))
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--strict", action="store_true", help="全量行也要求 100% 覆盖")
    ap.add_argument("--quality", action="store_true", help="模板空话也算硬失败")
    ap.add_argument("--limit", type=int, default=25)
    args = ap.parse_args(argv)
    keys = sorted(EVENTS) if args.all or not args.event else args.event
    fails = 0
    for key in keys:
        r = check_event(key)
        s = r["summary"]
        print(f"\n=== {key} {r['cfg']['beat']} ===")
        print(f"  实质行 {s['substantive']} / 有注 {s['noted']} / 覆盖 {s['coverage']}")
        print(f"  核心区 {s['core_substantive']} / 有注 {s['core_noted']} / 覆盖 {s['core_coverage']}")
        print(f"  函数首行摘要 {r['func_noted']}/{r['func_defs']}（辅助函数由摘要覆盖，不逐行）")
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
        print_fail("全量术语（提示）", r["banned"], args.limit,
                   lambda x: f"L{x[0]['line']:<5} {x[1]} | {x[0]['note'][:64]}")
        print_fail("全量无主语（提示）", r["no_subject"], args.limit,
                   lambda x: f"L{x['line']:<5} {x['note'][:80]}")
        print_fail("全量审稿腔（提示）", r["artifacts"], args.limit,
                   lambda x: f"L{x['line']:<5} {x['note'][:80]}")
        print_fail("全量通用模板（提示）", r["generic"], args.limit,
                   lambda x: f"L{x['line']:<5} {x['note'][:80]}")
        print_fail("过长注释（提示）", r["long_notes"], args.limit,
                   lambda x: f"L{x['line']:<5} {len(x['note'])} 字 | {x['note'][:60]}")
        print_fail("全量空白（提示）", r["missing"], args.limit,
                   lambda x: f"L{x['line']:<5} {x['code'][:70]}")
        print_fail("模板空话（硬/提示）", r["template_notes"], args.limit,
                   lambda x: f"L{x[0]['line']:<5} [{x[1]}] {x[0]['note'][:64]}")
        print(f"  模板空话 {len(r['template_notes'])}/{len(r['rows'])}"
              f"（{len(r['template_notes']) / len(r['rows']):.1%}）")
        hard = (len(r["core_missing"]) + len(r["core_banned"]) + len(r["core_no_subject"])
                + len(r["core_artifacts"]) + len(r["core_generic"]))
        if args.quality:
            hard += len(r["template_notes"])
        if args.strict:
            hard += len(r["missing"])
        fails += 1 if hard else 0
        print(f"  -> 硬问题 {hard} 条")
    print(f"\n=== BEAT READABILITY: {'PASS' if not fails else 'FAIL'} ===")
    print(f"events={len(keys)} fail={fails}")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())