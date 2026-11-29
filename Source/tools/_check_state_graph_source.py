#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""源码 ↔ 解析器 ↔ 手绘状态机 JSON ↔ 逐行注释 四方对账（只读体检）。

这不是"看图说话"的检查，而是拿源码里的每一次状态写入当账本，逐条对：
  1. 源码写入：`iLocal_XXX = N`（含主 switch 内、异常监视器、外部函数）；
  2. parser：`beats_dossier_enhanced.json` 的 transitions（按 to 值配对，行号不可信）；
  3. 手绘图：`export/story/state_graph_*.json` 的 nodes/edges；
  4. 逐行注释：`export/script_viewer/data/<beat>.js` 的 notes。

判定分四类：
  * 硬冲突：写入没进图、边指的行不含对应写入、节点 case 行对不上、parser 边缺失且不是变体；
  * 口径差异：短版/不下马版等变体边（必须在 EVENTS.variant_edges 里声明）；
  * 合并写入：同一 (from,to) 多次写，图只画一条边，但 source 必须列全行号；
  * 复核项：节点标题与 case 行注释没有共同词（人工改到有共同词为止）。

用法：
    python -X utf8 tools/_check_state_graph_source.py --event 050
    python -X utf8 tools/_check_state_graph_source.py --all
    python -X utf8 tools/_check_state_graph_source.py --event 023 --strict

退出码 1 = 有硬冲突（或 --strict 下有复核项）。
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from collections import Counter
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
ROOT = Path(os.environ.get("RDR2_ROOT") or r"D:/BrainMaker/大镖客2解包分析")
sys.path.insert(0, str(TOOLS))

import rdr2_state_graph as graph_tool  # noqa: E402

DOSSIER = ROOT / "export" / "story" / "beats_dossier_enhanced.json"
REPORT_DIR = ROOT / "_scratch"

EVENTS = {
    "050": {
        "beat": "beat_injured_rider",
        "source": ROOT / "raw" / "script_full" / "1491.50" / "beat_injured_rider.c",
        "var": "iLocal_886",
        "graph": ROOT / "export" / "story" / "state_graph_050.json",
        "notes": ROOT / "export" / "script_viewer" / "data" / "beat_injured_rider.js",
        "variant": "long",
        # 图注已声明不在本图：不下马版 3→19、短版 11→18
        "variant_edges": {(3, 19), (11, 18)},
        "region": (2331, 3513),
    },
    "023": {
        "beat": "beat_dark_alley_stabber",
        "source": ROOT / "大镖客2随机事件分析" / "01_原材料" / "01_游戏脚本" / "beat_dark_alley_stabber.c",
        "var": "iLocal_647",
        "graph": ROOT / "export" / "story" / "state_graph_023.json",
        "notes": ROOT / "export" / "script_viewer" / "data" / "beat_dark_alley_stabber.js",
        "variant": "source",
        "variant_edges": set(),
        "region": (2225, 3030),
    },
}

STATEMENT = re.compile(r"^\s*(?:case\b|switch\b|if\b|else\s+if\b|for\b|while\b|return\b|break\b|"
                       r"[A-Z][A-Z0-9_]*::|\w+\s*=|func_\d+|TASK::|PED::|ENTITY::|ANIMSCENE::)")
BANNED_LABEL = ("否则", "guard", "tick", "case ", "赋值", "写入", "外部写", "状态迁移")

TITLE_STOP = set("的了是在和与或对把被让给从到就都也还又很更最这那一个"
                 "玩家系统医生伤者女人她他它事件阶段状态步骤时候之后之前里面外面这里那里")


def load_js(path: Path) -> dict:
    text = path.read_text(encoding="utf-8")
    return json.JSONDecoder().raw_decode(text[text.index("=") + 1:])[0]


def load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def substantive(line: str) -> bool:
    t = line.strip()
    if not t or t in ("{", "}", "};", "break;", "else", "#pragma region Statics", "#pragma endregion"):
        return False
    if t.startswith("//") or t.startswith("#"):
        return False
    return bool(STATEMENT.match(t))


def match_brace(text: str, open_pos: int) -> int:
    depth = 0
    i = open_pos
    in_str = None
    while i < len(text):
        ch = text[i]
        if in_str:
            if ch == "\\":
                i += 2
                continue
            if ch == in_str:
                in_str = None
            i += 1
            continue
        if ch in ('"', "'"):
            in_str = ch
            i += 1
            continue
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return i
        i += 1
    return -1


def scan_writes(lines: list[str], var: str) -> tuple[list[dict], list[dict], int, int]:
    """返回 (主 switch 内写入, switch 外写入, switch 起行, switch 止行)。"""
    text = "\n".join(lines)
    sw_line = next((i for i, line in enumerate(lines, 1)
                    if re.search(rf"switch\s*\(\s*{re.escape(var)}\s*\)", line)), None)
    if not sw_line:
        raise SystemExit(f"[FAIL] 源码里找不到 switch ({var})")
    pos = sum(len(line) + 1 for line in lines[:sw_line - 1])
    brace = text.find("{", pos)
    end = match_brace(text, brace)
    if end < 0:
        raise SystemExit(f"[FAIL] switch ({var}) 的 {{}} 不配对")
    end_line = text.count("\n", 0, end) + 1

    # case 归属：只在主 switch 的深度 1 记录 case，嵌套 switch 不算
    case_of: dict[int, int | None] = {}
    cur_case = None
    depth = 0
    started = False
    for i in range(sw_line, end_line + 1):
        line = lines[i - 1]
        if i == sw_line:
            started = True
        if started:
            m = re.match(r"\s*case\s+(-?\d+)\s*:", line)
            if m and depth == 1:
                cur_case = int(m.group(1))
            case_of[i] = cur_case
            depth += line.count("{") - line.count("}")

    main, external = [], []
    for i, line in enumerate(lines, 1):
        if re.match(rf"^\s*(?:int|var)\s+{re.escape(var)}\b", line):
            continue
        for m in re.finditer(rf"\b{re.escape(var)}\s*=\s*(-?\d+)\s*;", line):
            rec = {"line": i, "to": int(m.group(1)), "case": case_of.get(i),
                   "text": line.strip(), "main": sw_line <= i <= end_line}
            (main if rec["main"] else external).append(rec)
        m2 = re.search(rf"\b{re.escape(var)}\s*(\+\+|--)\s*;", line)
        if m2:
            rec = {"line": i, "to": f"{m2.group(1)}", "case": case_of.get(i),
                   "text": line.strip(), "main": sw_line <= i <= end_line}
            (main if rec["main"] else external).append(rec)
    return main, external, sw_line, end_line


def edge_lines(edge: dict) -> list[int]:
    return [int(x) for x in re.findall(r"L(\d+)", edge.get("source", ""))]


def note_at(notes: dict, line: int) -> str:
    v = notes.get(str(line))
    return v[1] if isinstance(v, (list, tuple)) and len(v) > 1 else ""


def bigrams(text: str) -> set[str]:
    text = re.sub(r"[\s0-9A-Za-z_()（）,，.。:：;；、/\\'\"“”‘’\-—→×]+", "", text)
    out = set()
    for i in range(len(text) - 1):
        a, b = text[i], text[i + 1]
        if a in TITLE_STOP and b in TITLE_STOP:
            continue
        out.add(a + b)
    return out


def check_event(key: str, strict: bool) -> dict:
    cfg = EVENTS[key]
    lines = cfg["source"].read_text(encoding="utf-8", errors="replace").splitlines()
    graph = load_json(cfg["graph"])
    notes = load_js(cfg["notes"]).get("notes") or {}
    main, external, sw_line, end_line = scan_writes(lines, cfg["var"])
    writes = main + external
    by_line = {w["line"]: w for w in writes}

    hard: list[str] = []
    warn: list[str] = []
    info: list[str] = []

    errs = graph_tool.validate(graph)
    for e in errs:
        hard.append(f"JSON 校验失败：{e}")

    # ---------- 1. 写入覆盖 ----------
    covered: dict[int, list[str]] = {}
    for e in graph["edges"]:
        for ln in edge_lines(e):
            covered.setdefault(ln, []).append(e["id"])
    missing = []
    for w in writes:
        if w["line"] in covered:
            continue
        if (w["case"], w["to"]) in cfg["variant_edges"]:
            info.append(f"变体写入 L{w['line'] or w['line']}：{w['case']}→{w['to']}（图注声明不在本图）")
            continue
        missing.append(w)
    for w in missing:
        hard.append(f"未覆盖写入 L{w['line']}：{w['case']}→{w['to']}，源码：{w['text'][:72]}")
    info.append(f"源码写入 {len(writes)} 条（主 switch {len(main)} + 外部 {len(external)}）；"
                f"图覆盖 {len(writes) - len(missing)}，漏 {len(missing)}")

    # ---------- 2. 边的 source 是否真的写目标 ----------
    for e in graph["edges"]:
        if e.get("kind") == "terminal" and e.get("to") == "END":
            continue
        lns = edge_lines(e)
        if not lns:
            hard.append(f"边 {e['id']} 没有 source 行号")
            continue
        ok = [ln for ln in lns if ln in by_line and str(by_line[ln]["to"]) == str(e["to"])]
        if not ok:
            if e.get("kind") in ("monitor_write", "external"):
                cond = [ln for ln in lns if ln in by_line]
                if cond:
                    warn.append(f"边 {e['id']} 的 source 是条件行，写值行未列全：{e['source']}")
                else:
                    hard.append(f"边 {e['id']} 的 source 不含 {cfg['var']} = {e['to']}：{e['source']}")
            else:
                hard.append(f"边 {e['id']} 的 source 不含 {cfg['var']} = {e['to']}：{e['source']}")
        else:
            cond = [ln for ln in lns if ln not in by_line]
            if cond:
                info.append(f"边 {e['id']} 含条件行 {cond}（写值行 {ok}），可在备注里说明")
    # ---------- 3. 节点 case 行 ----------
    node_case_bad = []
    for n in graph["nodes"]:
        m = re.search(r"case\s+(-?\d+)\s+L(\d+)", n.get("source", ""))
        if not m:
            continue
        num, ln = int(m.group(1)), int(m.group(2))
        got = lines[ln - 1].strip() if 0 < ln <= len(lines) else ""
        if not re.match(rf"case\s+{num}\s*:", got):
            node_case_bad.append(n["id"])
            hard.append(f"节点 {n['id']} 的 case 行错：L{ln} 实际是 {got[:48]}")
    info.append(f"节点 case 行：{len([n for n in graph['nodes'] if 'case ' in n.get('source', '')]) - len(node_case_bad)}/"
                f"{len([n for n in graph['nodes'] if 'case ' in n.get('source', '')])} 对")

    # ---------- 4. 标题 vs case 注释 ----------
    title_review = []
    for n in graph["nodes"]:
        m = re.search(r"case\s+-?\d+\s+L(\d+)", n.get("source", ""))
        if not m:
            continue
        ln = int(m.group(1))
        note = note_at(notes, ln)
        if not note:
            warn.append(f"节点 {n['id']} 的 case 行 L{ln} 没有逐行注释")
            continue
        tb, nb = bigrams(n.get("title", "")), bigrams(note)
        if not (tb & nb):
            title_review.append((n["id"], n.get("title", ""), note))
    for nid, title, note in title_review:
        warn.append(f"标题待复核 {nid}：图「{title}」 vs 注释「{note[:56]}」")

    # ---------- 5. parser 对账 ----------
    parser_rows = load_json(DOSSIER)
    row = next((r for r in parser_rows if r.get("script") == cfg["source"].name), None)
    parser_pairs = Counter()
    if row:
        machine = next((m for m in row.get("state_machines") or [] if m.get("var") == cfg["var"]), None)
        if machine:
            parser_pairs = Counter((int(t["from"]), int(t["to"]))
                                   for t in machine.get("transitions") or []
                                   if t.get("from") is not None and t.get("to") is not None)
    graph_pairs = Counter((int(e["from"]), int(e["to"])) for e in graph["edges"]
                          if str(e.get("from", "")).lstrip("-").isdigit()
                          and str(e.get("to", "")).lstrip("-").isdigit())
    parser_missing = []
    for pair, cnt in parser_pairs.items():
        if pair in cfg["variant_edges"]:
            info.append(f"parser 变体边 {pair[0]}→{pair[1]}（图注声明不在本图）")
            continue
        if pair not in graph_pairs:
            parser_missing.append((pair, cnt))
            continue
        if cnt > graph_pairs[pair]:
            info.append(f"合并写入 {pair[0]}→{pair[1]}：parser {cnt} 次，图 source 列 "
                        f"{len([ln for ln in edge_lines(next(e for e in graph['edges'] if (e['from'], e['to']) == (str(pair[0]), str(pair[1])))) if ln in by_line])} 行")
    for pair, cnt in parser_missing:
        hard.append(f"parser 有、图没有的边 {pair[0]}→{pair[1]}（{cnt} 次），不是声明的变体")
    info.append(f"parser transitions {sum(parser_pairs.values())} 次 / 去重 {len(parser_pairs)} 条；"
                f"图数字边 {len(graph_pairs)} 条 / {sum(graph_pairs.values())} 条 source")

    # ---------- 6. 边标签禁用词 ----------
    for e in graph["edges"]:
        label = e.get("label", "")
        hits = [w for w in BANNED_LABEL if w in label]
        if hits:
            hard.append(f"边 {e['id']} 标签含结构词 {hits}：{label}")
        if not label:
            hard.append(f"边 {e['id']} 没有标签")

    # ---------- 7. 节点框重叠 ----------
    try:
        layout = graph_tool.LAYOUTS.get(cfg["beat"])
        if layout:
            nodes = list(graph["nodes"])
            if cfg["beat"] == "beat_injured_rider" and any(
                    e.get("from") in ("5", "6", "18") and e.get("to") == "19" for e in graph["edges"]):
                nodes.append({"id": "J", "title": "善后汇合", "kind": "external",
                              "details": ["5/6/18 的善后边在此汇合", "逻辑连接点，不是状态"], "source": ""})
            boxes = {n["id"]: graph_tool._node_box(n, layout["pos"], layout["small"],
                                                   layout["node_w"], layout["small_w"]) for n in nodes}
            ids = list(boxes)
            for i in range(len(ids)):
                for j in range(i + 1, len(ids)):
                    a, b = boxes[ids[i]], boxes[ids[j]]
                    if not (a[0] + a[2] <= b[0] or b[0] + b[2] <= a[0]
                            or a[1] + a[3] <= b[1] or b[1] + b[3] <= a[1]):
                        hard.append(f"节点框重叠：{ids[i]} 与 {ids[j]}")
            info.append(f"节点框 {len(boxes)} 个，重叠检查完成")
    except Exception as exc:  # noqa: BLE001
        warn.append(f"节点框检查跳过：{exc}")

    # ---------- 8. 写值行注释 ----------
    for w in writes:
        if w["line"] not in covered:
            continue
        if not note_at(notes, w["line"]):
            warn.append(f"写值行 L{w['line']}（{cfg['var']} = {w['to']}）没有逐行注释")

    return {
        "key": key, "cfg": cfg, "hard": hard, "warn": warn, "info": info,
        "writes": writes, "missing": missing, "title_review": title_review,
        "parser_pairs": parser_pairs, "graph_pairs": graph_pairs,
        "covered": covered, "range": (sw_line, end_line), "strict": strict,
    }


def render_report(r: dict) -> str:
    cfg = r["cfg"]
    out = []
    out.append(f"# {r['key']} {cfg['beat']} · {cfg['var']} 四方对账\n")
    out.append(f"- 源码：`{cfg['source']}`")
    out.append(f"- 图：`{cfg['graph']}`（variant={cfg['variant']}）")
    out.append(f"- 主 switch：L{r['range'][0]}–L{r['range'][1]}")
    out.append(f"- 结论：**{'FAIL' if r['hard'] else 'PASS'}**"
               f"（硬冲突 {len(r['hard'])} / 复核 {len(r['warn'])} / 说明 {len(r['info'])}）\n")
    for title, items in (("硬冲突", r["hard"]), ("复核项", r["warn"]), ("口径与说明", r["info"])):
        out.append(f"## {title}（{len(items)}）\n")
        if not items:
            out.append("无。\n")
        for x in items:
            out.append(f"- {x}")
        out.append("")
    out.append("## 源码写入全表\n")
    out.append("| 行 | case | 写值 | 主/外 | 图覆盖 | 源码 |")
    out.append("|---:|---:|---:|---|---|---|")
    for w in r["writes"]:
        cov = r["covered"].get(w["line"])
        where = "、".join(cov) if cov else ("变体" if (w["case"], w["to"]) in cfg["variant_edges"] else "**漏**")
        out.append(f"| L{w['line']} | {w['case'] if w['case'] is not None else '—'} | {w['to']} | "
                   f"{'主' if w['main'] else '外'} | {where} | `{w['text'][:70]}` |")
    out.append("")
    return "\n".join(out) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="状态机 JSON ↔ 源码/parser/注释 四方对账")
    ap.add_argument("--event", action="append", choices=sorted(EVENTS), help="050 / 023，可重复")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--strict", action="store_true", help="复核项也算失败")
    ap.add_argument("--json", action="store_true", help="额外输出 JSON")
    args = ap.parse_args(argv)
    keys = sorted(EVENTS) if args.all or not args.event else args.event
    results = []
    for key in keys:
        r = check_event(key, args.strict)
        results.append(r)
        print(f"\n=== {key} {r['cfg']['beat']} · {r['cfg']['var']} ===")
        for x in r["hard"]:
            print("  HARD", x)
        for x in r["warn"]:
            print("  WARN", x)
        for x in r["info"]:
            print("  INFO", x)
        report = render_report(r)
        path = REPORT_DIR / f"state_consistency_{key}.md"
        path.write_text(report, encoding="utf-8")
        print(f"  -> {path}")
    fails = sum(1 for r in results if r["hard"] or (args.strict and r["warn"]))
    print(f"\n=== STATE GRAPH CHECK: {'PASS' if not fails else 'FAIL'} ===")
    print(f"events={len(results)} fail={fails}")
    if args.json:
        print(json.dumps([{k: r[k] for k in ("key", "hard", "warn", "info")} for r in results],
                         ensure_ascii=False, indent=1))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())