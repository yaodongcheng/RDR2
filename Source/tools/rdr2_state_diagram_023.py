#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""重绘 023 瓦伦丁女杀手（beat_dark_alley_stabber）的静态兜底状态图。

> 023 现在的主路径是 **JSON 交互图**：`rdr2_state_graph_023.py` 生成
> `export/story/state_graph_023.json`，`rdr2_state_graph.py` 的 `LAYOUTS` 按 JSON 渲染。
> 本文件只负责 `sm_023.png` 静态兜底/存档 + 状态图索引，不是工作台的主渲染路径。

为什么单独有这个工具
--------------------
116 张 `sm_NNN.png` 是旧批 `make_state_diagrams.py` 用
`beats_dossier_enhanced.json` 的顶层 `states/edges` 画的。增强脚本
`enhance_transitions.py` 为了避免“外部目标被当成 switch case”，把
`iLocal_647` 指向 8/9/10/11/13/14 的边全部过滤掉了，于是 023 只剩
5 个 case、3 条边，7 号节点成了孤立点。

源码里 `iLocal_647` 的实际写入分两层：
  * 主 `switch (iLocal_647)`（L2225 起）内 **19 次赋值**；
  * 主 switch 之外还有 **5 处外部写入**：L553=7、L708=14、L6475=12、
    L6523=14、L7084=7。
因此正确口径是 **12 个状态 / 13 条不同边 / 24 次写入**
（主 switch 19 + 外部 5），其中 12 号状态只由外部写入引入。

旧图 5 状态 / 3 边；这个工具按源码重画，并把索引行改成正确口径。

用法：
    python -X utf8 tools/rdr2_state_diagram_023.py --check
    python -X utf8 tools/rdr2_state_diagram_023.py

输出（覆盖）：
    大镖客2随机事件分析/03_成品/状态图/sm_023.png
    大镖客2随机事件分析/02_解析过程/状态图/sm_023.png
    _scratch/book_all/figures/sm_023.png
    export/book_all/状态图索引.csv 的第 23 行
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(os.environ.get("RDR2_ROOT") or r"D:/BrainMaker/大镖客2解包分析")
DOSSIER = ROOT / "export" / "story" / "beats_dossier_enhanced.json"
INDEX = ROOT / "export" / "book_all" / "状态图索引.csv"
INDEX_COPIES = [
    INDEX,
    ROOT / "大镖客2随机事件分析" / "02_解析过程" / "中间产物" / "状态图索引.csv",
    ROOT / "大镖客2随机事件分析" / "05_构建工作区" / "恢复包" / "export" / "book_all" / "状态图索引.csv",
]
SOURCE = ROOT / "大镖客2随机事件分析" / "01_原材料" / "01_游戏脚本" / "beat_dark_alley_stabber.c"
BEAT = "beat_dark_alley_stabber.c"
NO = 23
OUTS = [
    ROOT / "大镖客2随机事件分析" / "03_成品" / "状态图" / "sm_023.png",
    ROOT / "大镖客2随机事件分析" / "02_解析过程" / "状态图" / "sm_023.png",
    ROOT / "export" / "book_all" / "状态图" / "sm_023.png",
    ROOT / "_scratch" / "book_all" / "figures" / "sm_023.png",
    ROOT / "大镖客2随机事件分析" / "05_构建工作区" / "恢复包" / "_scratch" / "book_all" / "figures" / "sm_023.png",
]

# 固定布局：主轴 0→1→3→4→14；7 是分支入口；8..14 是赋值目标；EXT 是外部写入
POS = {
    0: (0.0, 5.0), 1: (2.0, 5.0), 3: (4.0, 5.0), 4: (6.0, 5.0), 7: (4.0, 2.5),
    8: (8.8, 7.2), 9: (8.8, 6.2), 10: (8.8, 5.2), 11: (8.8, 4.2),
    13: (10.6, 3.6), 14: (10.6, 2.6), 12: (10.6, 1.6),
    "EXT": (1.2, 1.2),
}
LABELS = {
    0: "0\n初始化", 1: "1\n等待", 3: "3\n观察", 4: "4\n事件", 7: "7",
    8: "8", 9: "9", 10: "10", 11: "11", 12: "12", 13: "13", 14: "14",
    "EXT": "EXT\n外部写入",
}
INTERNAL = {0, 1, 3, 4, 7}
LABEL_OFFSET = {
    (0, 1): (0.0, 0.18), (1, 3): (0.0, 0.18), (3, 4): (0.0, 0.18),
    (4, 14): (-0.15, -0.55), (7, 8): (0.0, 0.12), (7, 9): (0.0, 0.12),
    (7, 14): (-0.35, 0.0), (7, 10): (0.0, 0.10), (7, 13): (0.0, 0.10),
    (7, 11): (0.0, 0.10), (7, 12): (0.0, 0.10),
    ("EXT", 7): (0.0, 0.14), ("EXT", 14): (0.0, 0.14), ("EXT", 12): (0.0, 0.14),
}
CURVE = {(4, 14): 0.18, (7, 14): -0.18, (7, 8): 0.04, (7, 9): 0.04,
         ("EXT", 7): 0.10, ("EXT", 14): -0.22, ("EXT", 12): -0.26}


def _match_brace(text: str, open_pos: int) -> int:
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


def load_transitions() -> list[dict]:
    data = json.loads(DOSSIER.read_text(encoding="utf-8"))
    row = next((r for r in data if r.get("script") == BEAT), None)
    if row is None:
        raise SystemExit(f"[FAIL] dossier 里找不到 {BEAT}")
    var = row.get("inner_var")
    machine = next((m for m in row.get("state_machines") or [] if m.get("var") == var), None)
    if machine is None:
        raise SystemExit(f"[FAIL] dossier 里找不到主状态机 {var}")
    return [t for t in machine.get("transitions") or []
            if t.get("from") is not None and t.get("to") is not None]


def load_source_writes() -> tuple[list[dict], list[dict], int]:
    """返回 (主 switch 内 19 次写入, switch 外 5 次外部写入, 主 switch 起始行)。"""
    text = SOURCE.read_text(encoding="utf-8", errors="replace")
    lines = text.splitlines()
    sw_line = next((i for i, line in enumerate(lines, 1)
                    if re.search(r"switch\s*\(\s*iLocal_647\s*\)", line)), None)
    if not sw_line:
        raise SystemExit("[FAIL] 源码里找不到 switch (iLocal_647)")
    pos = sum(len(line) + 1 for line in lines[:sw_line - 1])
    brace = text.find("{", pos)
    end = _match_brace(text, brace)
    if end < 0:
        raise SystemExit("[FAIL] 主 switch 的 {} 不配对")
    end_line = text.count("\n", 0, end) + 1
    writes = []
    for i, line in enumerate(lines, 1):
        m = re.search(r"\biLocal_647\s*=\s*(\d+)\s*;", line)
        if not m or re.search(r"^\s*int\s+iLocal_647\b", line):
            continue
        writes.append({"line": i, "to": int(m.group(1)), "text": line.strip()})
    main = [w for w in writes if sw_line <= w["line"] <= end_line]
    external = [w for w in writes if not (sw_line <= w["line"] <= end_line)]
    return main, external, sw_line


def pair_lines(transitions: list[dict], source_writes: list[dict]) -> list[dict]:
    """dossier 行号是 0-based / 赋值前一行；按 to 值顺序回填源码 1-based 行号。"""
    by_to: dict[int, list[dict]] = {}
    for w in source_writes:
        by_to.setdefault(w["to"], []).append(w)
    used: set[int] = set()
    out = []
    for t in transitions:
        candidates = [w for w in by_to.get(int(t["to"]), []) if w["line"] not in used]
        if not candidates:
            raise SystemExit(f"[FAIL] 找不到 {t['from']}→{t['to']} 对应的源码赋值行")
        w = candidates[0]
        used.add(w["line"])
        out.append({**t, "line": w["line"]})
    return out


def draw(transitions: list[dict], external: list[dict]) -> dict:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib import font_manager
    from matplotlib.lines import Line2D
    from matplotlib.patches import Patch

    font_path = r"C:\Windows\Fonts\msyh.ttc"
    if Path(font_path).exists():
        font_manager.fontManager.addfont(font_path)
        plt.rcParams["font.family"] = font_manager.FontProperties(fname=font_path).get_name()
    else:
        plt.rcParams["font.family"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
    plt.rcParams["axes.unicode_minus"] = False

    groups: dict[tuple, list[int]] = {}
    for t in transitions:
        groups.setdefault((int(t["from"]), int(t["to"])), []).append(int(t["line"]))
    ext_groups: dict[tuple, list[int]] = {}
    for w in external:
        ext_groups.setdefault(("EXT", int(w["to"])), []).append(int(w["line"]))

    fig, ax = plt.subplots(figsize=(12.4, 8.8), dpi=220)
    fig.patch.set_facecolor("#fbf8f1")
    ax.set_facecolor("#fbf8f1")

    def edge(a, b, lines, dashed=False):
        x1, y1 = POS[a]
        x2, y2 = POS[b]
        color = "#8a3b30" if dashed else "#2d3742"
        style = dict(arrowstyle="-|>", color=color, lw=1.3,
                     shrinkA=22, shrinkB=22,
                     connectionstyle=f"arc3,rad={CURVE.get((a, b), 0.06)}")
        if dashed:
            style["linestyle"] = (0, (5, 4))
        ax.annotate("", xy=(x2, y2), xytext=(x1, y1), arrowprops=style, zorder=2)
        frac = 0.74 if a in (7, "EXT") else 0.50
        mx = x1 + (x2 - x1) * frac
        my = y1 + (y2 - y1) * frac
        dx, dy = LABEL_OFFSET.get((a, b), (0.0, 0.10))
        txt = f"L{lines[0]}" if len(lines) == 1 else f"×{len(lines)}"
        ax.text(mx + dx, my + dy, txt, ha="center", va="bottom", fontsize=9.0,
                color="#4b4238" if not dashed else "#8a3b30", zorder=4,
                bbox=dict(boxstyle="round,pad=0.14", fc="#fbf8f1", ec="none", alpha=0.95))

    for (a, b), lines in sorted(groups.items(), key=lambda kv: (kv[0][0], kv[0][1])):
        edge(a, b, lines, dashed=False)
    for (a, b), lines in sorted(ext_groups.items(), key=lambda kv: (kv[0][0], kv[0][1])):
        edge(a, b, lines, dashed=True)

    for n, (x, y) in POS.items():
        if n == "EXT":
            ax.scatter([x], [y], s=2500, c="#8a8a8a", edgecolors="#1f1f1f", linewidths=1.2,
                       marker="s", zorder=3)
            ax.text(x, y, LABELS[n], ha="center", va="center", fontsize=9.2,
                    color="white", zorder=4, linespacing=1.1)
        elif n in INTERNAL:
            size = 2400 if n == 7 else 1750
            ax.scatter([x], [y], s=size, c="#b98a3e", edgecolors="#1f1f1f", linewidths=1.2,
                       marker="o", zorder=3)
            ax.text(x, y, LABELS[n], ha="center", va="center",
                    fontsize=12.0, color="white", zorder=4, linespacing=1.1)
        else:
            ax.scatter([x], [y], s=1500, c="#8a3b30", edgecolors="#1f1f1f", linewidths=1.2,
                       marker="D", zorder=3)
            ax.text(x, y, LABELS[n], ha="center", va="center", fontsize=10.5, color="white", zorder=4)

    ax.set_xlim(-0.8, 11.8)
    ax.set_ylim(0.7, 8.1)
    ax.axis("off")
    ax.set_title("023 Dark Alley Stabber · iLocal_647：12 状态 / 13 条不同边"
                 "（24 次写入：主 switch 19 + 外部 5）", fontsize=12.6, pad=12, color="#1f1f1f")
    ax.legend(handles=[
        Patch(facecolor="#b98a3e", edgecolor="#1f1f1f", label="switch case：0/1/3/4/7"),
        Patch(facecolor="#8a3b30", edgecolor="#1f1f1f", label="赋值目标状态：8/9/10/11/12/13/14"),
        Patch(facecolor="#8a8a8a", edgecolor="#1f1f1f", label="EXT：主 switch 外的写入（5 处）"),
        Line2D([0], [0], color="#8a3b30", lw=1.3, ls="--", label="虚线 = 外部写入"),
    ], loc="lower left", ncol=4, frameon=False, fontsize=8.6)

    def fmt_pair(a, b, lines, tag=""):
        return f"{a}→{b}{tag} L" + ",".join(str(x) for x in lines)

    main_parts = []
    for key in [(0, 1), (1, 3), (3, 4), (4, 14), (7, 8), (7, 9), (7, 14), (7, 10), (7, 13), (7, 11)]:
        lines = groups.get(key)
        if lines:
            main_parts.append(fmt_pair(key[0], key[1], lines, f"×{len(lines)}" if len(lines) > 1 else ""))
    ext_parts = []
    for key in [("EXT", 7), ("EXT", 14), ("EXT", 12)]:
        lines = ext_groups.get(key)
        if lines:
            ext_parts.append(fmt_pair("EXT", key[1], lines, f"×{len(lines)}" if len(lines) > 1 else ""))
    ax.text(0.0, -0.055, "主 switch（19 次）：" + " · ".join(main_parts[:4]),
            transform=ax.transAxes, fontsize=7.2, color="#4b4238", va="top")
    ax.text(0.0, -0.093, " · ".join(main_parts[4:7]), transform=ax.transAxes,
            fontsize=7.2, color="#4b4238", va="top")
    ax.text(0.0, -0.131, " · ".join(main_parts[7:]), transform=ax.transAxes,
            fontsize=7.2, color="#4b4238", va="top")
    ax.text(0.0, -0.169, "外部写入（5 次）：" + " · ".join(ext_parts),
            transform=ax.transAxes, fontsize=7.2, color="#8a3b30", va="top")
    ax.text(0.0, -0.215,
            "数据源：beat_dark_alley_stabber.c；行号为源码 1-based。7 号 = 分支入口"
            "（8/9/10/11/13/14 从这里出发）。外部写入来自 iLocal_648 case 4（L553）/ "
            "iLocal_820 case 0（L708）/ iLocal_431 case 2（L6475,6523）/ func_195（L7084）。",
            transform=ax.transAxes, fontsize=7.8, color="#5f5a50", va="top")
    fig.tight_layout()
    return fig


def update_index(states: int, edges: int) -> None:
    for index in INDEX_COPIES:
        if not index.exists():
            print(f"WARN 索引副本不存在，跳过：{index}", flush=True)
            continue
        with index.open(encoding="utf-8-sig", newline="") as fh:
            rows = list(csv.DictReader(fh))
            fields = list(rows[0].keys()) if rows else []
        if not rows:
            print(f"WARN 索引为空，跳过：{index}", flush=True)
            continue
        hit = False
        for row in rows:
            if row.get("no") == str(NO):
                row["states"] = str(states)
                row["edges"] = str(edges)
                row["mainline"] = "0→1→3→4→14"
                row["mainline_nodes"] = "5"
                row["abnormal_edges"] = "9"
                hit = True
        if not hit:
            print(f"WARN 索引里没有第 {NO} 行：{index}", flush=True)
            continue
        with index.open("w", encoding="utf-8-sig", newline="") as fh:
            writer = csv.DictWriter(fh, fieldnames=fields)
            writer.writeheader()
            writer.writerows(rows)
        print(f"[index] {index}：states={states} edges={edges}", flush=True)


def main(argv=None):
    ap = argparse.ArgumentParser(description="重绘 023 瓦伦丁女杀手状态图")
    ap.add_argument("--check", action="store_true", help="只校验源数据，不画图/不改文件")
    args = ap.parse_args(argv)

    transitions = load_transitions()
    main_writes, external, sw_line = load_source_writes()
    mapped = pair_lines(transitions, main_writes)
    pairs = {(int(t["from"]), int(t["to"])) for t in mapped}
    targets = {int(t["to"]) for t in mapped} | {int(w["to"]) for w in external}
    external_targets = sorted(targets - INTERNAL)
    states = set(POS) - {"EXT"}
    ext_pairs = {(w["to"]) for w in external}
    print(f"[check] switch@L{sw_line} main_writes={len(main_writes)} "
          f"external={len(external)} mapped={len(mapped)} main_edges={len(pairs)} "
          f"total_edges={len(pairs) + len(ext_pairs)} states={len(states)} "
          f"external_targets={external_targets}", flush=True)
    print("[check] external writes: " + ", ".join(
        f"L{w['line']}={w['to']}" for w in external), flush=True)
    if len(main_writes) != 19 or len(external) != 5 or len(mapped) != 19:
        print("[FAIL] 源数据与预期不符（主 switch 19 / 外部 5 / 映射 19）")
        return 1
    if len(pairs) != 10 or len(states) != 12:
        print("[FAIL] 预期 10 条主 switch 不同边 / 12 状态")
        return 1
    if {w["to"] for w in external} != {7, 12, 14}:
        print("[FAIL] 外部写入目标不是 {7, 12, 14}")
        return 1
    if args.check:
        source_lines = SOURCE.read_text(encoding="utf-8", errors="replace").splitlines()
        for t in mapped:
            line = source_lines[t["line"] - 1]
            if f"iLocal_647 = {t['to']}" not in line:
                print(f"[FAIL] L{t['line']} 不是 iLocal_647 = {t['to']}：{line.strip()}")
                return 1
        for w in external:
            line = source_lines[w["line"] - 1]
            if f"iLocal_647 = {w['to']}" not in line:
                print(f"[FAIL] 外部写入 L{w['line']} 不是 iLocal_647 = {w['to']}：{line.strip()}")
                return 1
        print("[check] 19 个主 switch 行号 + 5 个外部写入行号逐行回源码核对 PASS")
        return 0

    fig = draw(mapped, external)
    for out in OUTS:
        out.parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(out, bbox_inches="tight", facecolor=fig.get_facecolor())
        print(f"[png] {out} ({out.stat().st_size:,} bytes)", flush=True)
    update_index(len(states), len(pairs) + len({(w["to"]) for w in external}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
