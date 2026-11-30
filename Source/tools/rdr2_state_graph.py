#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""RDR2 随机事件状态机图：校验 JSON + 规则布局渲染 SVG（无 Graphviz / 无 Node）。

这份工具是 `_scratch/state_graphs_20261127/viewer/draw_rules.py` 的正式化版本：
  * 数据源仍然只有 `state_graph.json`（唯一真身），渲染器不往 JSON 里写坐标；
  * 布局是“主轴一列 + 左右固定车道”的规则布局，针对当前 050 截肢男实例；
  * 新增 `--theme dark`，给统一工作台 `rdr2_event_studio` 用；`paper` 是书稿原色。

用法：
    python -X utf8 tools/rdr2_state_graph.py --check
    python -X utf8 tools/rdr2_state_graph.py --theme dark
    python -X utf8 tools/rdr2_state_graph.py --check --json <路径> --out <路径>

输出默认写到 JSON 同目录：fig_6_10_rules_dark.svg / fig_6_10_rules_paper.svg。
退出码：0 = PASS；1 = 校验失败（引用不存在 / 计数对不上）。
"""
from __future__ import annotations

import argparse
import copy
import json
import os
import sys
from pathlib import Path

# 工具真身在 Source/tools（H 盘），数据在 D 盘工程根：不能按 __file__ 上跳。
ROOT = Path(os.environ.get("RDR2_ROOT") or r"D:/BrainMaker/大镖客2解包分析")
DEFAULT_JSON = ROOT / "_scratch" / "state_graphs_20261127" / "state_graph.json"
FALLBACK_JSON = ROOT / "export" / "story" / "state_graph_050.json"

# ---------------------------------------------------------------------------
# 主题：JSON 只管语义，颜色/坐标/字体都归渲染器
# ---------------------------------------------------------------------------
THEMES = {
    "paper": {
        "paper": "#faf8f2",
        "ink": "#2b2b2b",
        "muted": "#7a7064",
        "label_bg": "#faf8f2",
        "label_fg": "#4b4238",
        "node": {
            "state": ("#fbf3e4", "#c9a35b"),
            "exception": ("#f7e8e5", "#b5544a"),
            "cleanup": ("#f5f0e8", "#8c7b6b"),
            "terminal": ("#e6f1ea", "#4a7c59"),
            "external": ("#f2f2f2", "#707070"),
            "monitor": ("#eaf1fa", "#5c7fa3"),
        },
        "edge": {
            "switch": "#4b5563",
            "failure": "#b5544a",
            "cleanup": "#8c7b6b",
            "terminal": "#4a7c59",
            "external": "#707070",
            "monitor_write": "#b5544a",
        },
    },
    "dark": {
        "paper": "#0f141a",
        "ink": "#e7edf5",
        "muted": "#93a0ae",
        "label_bg": "#0f141a",
        "label_fg": "#c9d3df",
        "node": {
            "state": ("#1b2430", "#d9a441"),
            "exception": ("#2a1a18", "#d97a68"),
            "cleanup": ("#1d222a", "#9a8b7a"),
            "terminal": ("#13241b", "#6fb383"),
            "external": ("#1a1e24", "#8a94a0"),
            "monitor": ("#152233", "#79a8d6"),
        },
        "edge": {
            "switch": "#aab6c4",
            "failure": "#d97a68",
            "cleanup": "#9a8b7a",
            "terminal": "#6fb383",
            "external": "#8a94a0",
            "monitor_write": "#d97a68",
        },
    },
}

POS_050 = {
    "0": (600, 60), "1": (600, 230), "3": (600, 400),
    "11": (600, 570), "12": (600, 740), "13": (600, 910),
    "14": (600, 1080), "15": (600, 1310), "9": (600, 1480),
    "16": (600, 1650), "17": (600, 1820), "19": (600, 2150),
    "END": (600, 2320),
    "8": (180, 1250),
    "MON_H": (980, 610),
    "18": (1070, 910),
    "EXT": (1500, 650),
    "MON_V": (920, 1110),
    "MON_D": (1600, 1110),
    "4": (1250, 1120),
    "5": (1250, 1370),
    "6": (1600, 1370),
    "J": (1070, 1910),
}
SMALL_050 = {"MON_H", "MON_V", "MON_D", "EXT", "J"}

# 023：主轴 0→1→3→4；7 是分支入口；8..14 是赋值目标；EXT 是外部写入。
POS_023 = {
    "0": (500, 40), "1": (500, 260), "3": (500, 480), "4": (500, 700),
    "14": (500, 920),
    "7": (950, 480),
    "8": (1350, 60), "9": (1350, 240), "10": (1350, 420), "11": (1350, 600),
    "12": (1350, 780), "13": (1350, 960),
    "EXT": (200, 880), "DEFAULT": (200, 200),
}
SMALL_023 = {"EXT"}

SIDES_023 = {
    ("0", "1"): ("bottom", "top"), ("1", "3"): ("bottom", "top"),
    ("3", "4"): ("bottom", "top"), ("4", "14"): ("bottom", "top"),
    ("7", "14"): ("left", "right"),
    ("EXT", "7"): ("right", "left"), ("EXT", "14"): ("right", "left"),
    ("EXT", "12"): ("right", "left"),
}
for _k in ("8", "9", "10", "11", "12", "13"):
    SIDES_023[("7", _k)] = ("right", "left")

# 025：主轴 0→1→2→4→5→8→10→11，13/14 是清理/善后；EXT 是外部失败/清理写入。
POS_025 = {
    "0": (560, 40), "1": (560, 250), "2": (560, 460), "4": (560, 670),
    "5": (560, 880), "8": (560, 1090), "10": (560, 1300), "11": (560, 1510),
    "13": (560, 1720), "14": (560, 1930),
    "EXT": (1100, 1800),
}
SMALL_025 = {"EXT"}

SIDES_025 = {}
for _a, _b in (("0", "1"), ("1", "2"), ("2", "4"), ("4", "5"), ("5", "8"),
               ("8", "10"), ("10", "11"), ("13", "14")):
    SIDES_025[(_a, _b)] = ("bottom", "top")
SIDES_025[("EXT", "13")] = ("left", "right")
SIDES_025[("EXT", "14")] = ("left", "right")

LAYOUTS = {
    "beat_injured_rider": {
        "pos": POS_050, "small": SMALL_050,
        "w": 1900, "h": 2480, "node_w": 320, "small_w": 260,
        "edge_style": "orthogonal",
    },
    "beat_dark_alley_stabber": {
        "pos": POS_023, "small": SMALL_023,
        "w": 1550, "h": 1100, "node_w": 260, "small_w": 220,
        "title_fs": 15.0, "detail_fs": 11.0,
        "edge_style": "straight",
        "default_fit": True,
        "sides": SIDES_023,
        "routes": {
            ("EXT", "7"): [(700, 900), (700, 527)],
            ("EXT", "12"): [(500, 1060), (1200, 1060)],
        },
        "label_offsets": {
            ("EXT", "7"): (0, -20),
            ("4", "14"): (0, -45),
            ("7", "14"): (0, 0),
            ("EXT", "14"): (0, 45),
            ("EXT", "12"): (0, 35),
        },
    },
    "beat_dead_john": {
        "pos": POS_025, "small": SMALL_025,
        "w": 1500, "h": 2220, "node_w": 320, "small_w": 240,
        "title_fs": 15.0, "detail_fs": 11.0,
        "edge_style": "straight",
        "default_fit": True,
        "sides": SIDES_025,
        "label_offsets": {
            ("EXT", "13"): (0, -22),
            ("EXT", "14"): (0, 22),
        },
    },
}


def _esc(value) -> str:
    return str(value).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _wrap(text, width=20):
    text = str(text)
    return [text[i:i + width] for i in range(0, len(text), width)] or [""]


def _node_box(node, pos, small, node_w, small_w):
    x, y = pos[node["id"]]
    w = small_w if node["id"] in small else node_w
    title_wrap = 17 if w >= 300 else (10 if node["id"] in small else 12)
    detail_wrap = 21 if w >= 300 else (14 if node["id"] in small else 15)
    title_lines = _wrap(node["title"], title_wrap)
    detail_lines = []
    for line in node.get("details", []):
        detail_lines += _wrap(line, detail_wrap)
    h = 36 + len(title_lines) * 21 + 6 + len(detail_lines) * 18 + 14
    return x - w / 2, y, w, h, title_lines, detail_lines


def _mid(box, side):
    x, y, w, h = box[:4]
    return {
        "top": (x + w / 2, y),
        "bottom": (x + w / 2, y + h),
        "left": (x, y + h / 2),
        "right": (x + w, y + h / 2),
    }[side]


def _route(a, b, sf, st):
    if sf in ("top", "bottom") and st in ("left", "right"):
        return [a, (a[0], b[1]), b]
    if sf in ("left", "right") and st in ("top", "bottom"):
        return [a, (b[0], a[1]), b]
    if sf in ("left", "right") and st in ("left", "right"):
        if abs(a[1] - b[1]) < 0.5:
            return [a, b]
        return [a, (b[0], a[1]), b]
    if sf in ("top", "bottom") and st in ("top", "bottom"):
        if abs(a[0] - b[0]) < 0.5:
            return [a, b]
        my = (a[1] + b[1]) / 2
        return [a, (a[0], my), (b[0], my), b]
    if abs(a[0] - b[0]) < 0.5 or abs(a[1] - b[1]) < 0.5:
        return [a, b]
    my = (a[1] + b[1]) / 2
    return [a, (a[0], my), (b[0], my), b]


def _center(box):
    x, y, w, h = box[:4]
    return x + w / 2, y + h / 2


def _boundary_point(box, tx, ty):
    """从矩形中心朝 (tx,ty) 方向，取矩形边上的交点（直线边用）。"""
    cx, cy = _center(box)
    dx, dy = tx - cx, ty - cy
    if abs(dx) < 1e-6 and abs(dy) < 1e-6:
        return cx, cy
    sx = (box[2] / 2) / abs(dx) if abs(dx) > 1e-6 else float("inf")
    sy = (box[3] / 2) / abs(dy) if abs(dy) > 1e-6 else float("inf")
    t = min(sx, sy)
    return cx + dx * t, cy + dy * t


def _point_at(points, frac):
    """沿折线按长度比例取点；用于 023 的直线扇形标签。"""
    if len(points) == 1:
        return points[0]
    segs = []
    total = 0.0
    for a, b in zip(points, points[1:]):
        d = ((b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2) ** 0.5
        segs.append((a, b, d))
        total += d
    if total <= 0:
        return points[0]
    want = total * max(0.0, min(1.0, frac))
    for a, b, d in segs:
        if want <= d:
            r = want / d if d else 0
            return a[0] + (b[0] - a[0]) * r, a[1] + (b[1] - a[1]) * r
        want -= d
    return points[-1]


def validate(data: dict) -> list[str]:
    """只校验语义引用与计数，不校验坐标。返回错误列表。"""
    errs = []
    if data.get("schema") not in ("rdr2-state-graph/v1", "rdr2.state_graph.v1"):
        errs.append("schema 不是 rdr2-state-graph/v1")
    nodes = data.get("nodes") or []
    edges = data.get("edges") or []
    monitors = data.get("monitors") or []
    if not nodes:
        errs.append("nodes 为空")
    ids = [n.get("id") for n in nodes]
    if len(ids) != len(set(ids)):
        errs.append("nodes.id 有重复")
    known = set(ids)
    kinds = {"state", "exception", "cleanup", "terminal", "external", "monitor"}
    for n in nodes:
        if n.get("kind") not in kinds:
            errs.append(f"node {n.get('id')} kind 非法：{n.get('kind')}")
        for key in ("id", "title", "kind", "source"):
            if not n.get(key):
                errs.append(f"node {n.get('id')} 缺 {key}")
    for e in edges:
        if e.get("from") not in known or e.get("to") not in known:
            errs.append(f"edge {e.get('id')} 引用了不存在的节点：{e.get('from')} → {e.get('to')}")
        if not e.get("id"):
            errs.append("edge 缺 id")
        if e.get("kind") not in {"switch", "failure", "cleanup", "terminal", "external", "monitor_write"}:
            errs.append(f"edge {e.get('id')} kind 非法：{e.get('kind')}")
        if e.get("style") not in ("solid", "dashed"):
            errs.append(f"edge {e.get('id')} style 非法：{e.get('style')}")
    counts = (data.get("meta") or {}).get("counts") or {}
    real = {
        "states": sum(1 for n in nodes if n.get("kind") in ("state", "exception", "cleanup")
                      or (n.get('kind') == 'external' and str(n.get('id','')).lstrip('-').isdigit())),
        "state_edges": len(edges),
        "monitors": len(monitors),
    }
    for key, value in real.items():
        if key in counts and counts[key] != value:
            errs.append(f"meta.counts.{key}={counts[key]} 与实际 {value} 不一致")
    return errs


def render(data: dict, theme_name: str) -> str:
    theme = THEMES[theme_name]
    data = copy.deepcopy(data)
    event = (data.get("meta") or {}).get("event", "")
    layout = LAYOUTS.get(event)
    if layout is None:
        raise ValueError(f"没有事件 {event!r} 的布局；请在 rdr2_state_graph.LAYOUTS 里补一份")
    W, H = layout["w"], layout["h"]
    pos = layout["pos"]
    nodes = list(data["nodes"])
    edges = list(data["edges"])

    # 逻辑善后汇合点：只在 050 的 5/6/18 → 19 图里加，不是 JSON 状态。
    if event == "beat_injured_rider" and any(
            e.get("from") in ("5", "6", "18") and e.get("to") == "19" for e in edges):
        nodes.append({
            "id": "J", "title": "善后汇合", "kind": "external",
            "details": ["5/6/18 的善后边在此汇合", "逻辑连接点，不是状态"], "source": "",
        })
        edges.extend([
            {"id": "j5", "from": "5", "to": "J", "kind": "cleanup", "label": "系统清理完场景", "style": "solid"},
            {"id": "j6", "from": "6", "to": "J", "kind": "cleanup", "label": "系统已安排医生逃离任务", "style": "solid"},
            {"id": "j18", "from": "18", "to": "J", "kind": "cleanup", "label": "18 放下伤者后系统善后", "style": "solid"},
            {"id": "j19", "from": "J", "to": "19", "kind": "cleanup", "label": "系统善后", "style": "solid"},
        ])
    boxes = {
        n["id"]: _node_box(n, pos, layout["small"], layout["node_w"], layout["small_w"])
        for n in nodes
    }

    out = []
    out.append(f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" '
               f'viewBox="0 0 {W} {H}" class="rdr2-state-graph" role="img" '
               f'aria-label="{_esc((data.get("meta") or {}).get("title", "状态机图"))}">')
    out.append("<defs>")
    for name, color in [
        ("switch", theme["edge"]["switch"]),
        ("failure", theme["edge"]["failure"]),
        ("cleanup", theme["edge"]["cleanup"]),
        ("terminal", theme["edge"]["terminal"]),
        ("external", theme["edge"]["external"]),
        ("monitor", theme["edge"]["monitor_write"]),
    ]:
        out.append(
            f'<marker id="a-{name}" viewBox="0 0 10 10" refX="9" refY="5" '
            f'markerWidth="7" markerHeight="7" orient="auto-start-reverse">'
            f'<path d="M0 0L10 5L0 10Z" fill="{color}"/></marker>'
        )
    out.append("</defs>")
    out.append(f'<rect width="{W}" height="{H}" fill="{theme["paper"]}"/>')

    edge_paths = []
    ext_seen = 0
    for index, edge in enumerate(edges):
        if edge["to"] == "19" and edge["from"] in ("5", "6", "18"):
            continue
        if layout.get("bus_targets") and edge["to"] in layout["bus_targets"]:
            b = _mid(boxes[edge["to"]], "left")
            if edge["from"] == "EXT":
                cfg = layout.get("ext_bus", {}).get(edge["to"], {})
                bus = cfg.get("x", layout["bus_x"])
                top = cfg.get("y", layout.get("top_bus_y", 100))
                a = _mid(boxes[edge["from"]], "top" if edge["to"] == "14" else "right")
                points = [a, (a[0], top), (bus, top), (bus, b[1]), b]
            else:
                a = _mid(boxes[edge["from"]], "right")
                bus = layout["bus_x"]
                points = [a, (bus, a[1]), (bus, b[1]), b]
        elif layout["edge_style"] == "straight":
            key = (edge["from"], edge["to"])
            sf, st = layout.get("sides", {}).get(key, (None, None))
            if sf and st:
                a = _mid(boxes[edge["from"]], sf)
                b = _mid(boxes[edge["to"]], st)
            else:
                ax, ay = _center(boxes[edge["from"]])
                bx, by = _center(boxes[edge["to"]])
                a = _boundary_point(boxes[edge["from"]], bx, by)
                b = _boundary_point(boxes[edge["to"]], ax, ay)
            points = [a, b]
            for wp in layout.get("routes", {}).get(key, []):
                points.insert(-1, tuple(wp))
        else:
            side_from, side_to = "bottom", "top"
            if edge["from"] == "13" and edge["to"] == "18":
                side_from, side_to = "right", "left"
            if edge["from"] == "15" and edge["to"] == "8":
                side_from, side_to = "left", "right"
            if edge["from"] == "8" and edge["to"] == "19":
                side_from, side_to = "bottom", "left"
            if edge["from"] in ("5", "6") and edge["to"] == "J":
                side_from, side_to = "bottom", ("left" if edge["from"] == "5" else "right")
            if edge["from"] == "18" and edge["to"] == "J":
                side_from, side_to = "bottom", "top"
            if edge["from"] == "J" and edge["to"] == "19":
                side_from, side_to = "bottom", "right"
            if edge["from"] == "MON_H" and edge["to"] == "11":
                side_from, side_to = "left", "right"
            if edge["from"] == "MON_V" and edge["to"] == "4":
                side_from, side_to = "right", "left"
            if edge["from"] == "MON_D" and edge["to"] == "4":
                side_from, side_to = "left", "right"
            if edge["from"] == "4" and edge["to"] == "5":
                side_from, side_to = "bottom", "top"
            if edge["from"] == "4" and edge["to"] == "6":
                side_from, side_to = "right", "left"
            if edge["from"] == "EXT" and edge["to"] == "18":
                side_from, side_to = ("left", "left") if ext_seen == 0 else ("right", "right")
                ext_seen += 1
            a = _mid(boxes[edge["from"]], side_from)
            b = _mid(boxes[edge["to"]], side_to)
            points = _route(a, b, side_from, side_to)
        path = "M " + " L ".join(f"{x:.1f} {y:.1f}" for x, y in points)
        color = theme["edge"][edge["kind"]]
        dash = ' stroke-dasharray="6 4"' if edge.get("style") == "dashed" else ""
        marker = "monitor" if edge["kind"] == "monitor_write" else edge["kind"]
        out.append(f'<g class="edge" id="e_{index}" data-edge="{_esc(edge["id"])}">')
        out.append(f'<path d="{path}" fill="none" stroke="{color}" stroke-width="1.8"'
                   f'{dash} marker-end="url(#a-{marker})"/>')
        out.append("</g>")
        edge_paths.append((edge, points))

    for index, node in enumerate(nodes):
        x, y, w, h, title_lines, detail_lines = boxes[node["id"]]
        fill, stroke = theme["node"][node["kind"]]
        title_fs = layout.get("title_fs", 14)
        detail_fs = layout.get("detail_fs", 10.5)
        out.append(f'<g class="node" id="n_{index}" data-node="{_esc(node["id"])}">')
        out.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" '
                   f'rx="7" fill="{fill}" stroke="{stroke}" stroke-width="1.8"/>')
        ty = y + 28
        for line in title_lines:
            out.append(f'<text x="{x + w / 2:.1f}" y="{ty:.1f}" text-anchor="middle" '
                       f'font-family="Microsoft YaHei" font-size="{title_fs}" font-weight="700" '
                       f'fill="{theme["ink"]}">{_esc(line)}</text>')
            ty += 21
        ty += 6
        for line in detail_lines:
            out.append(f'<text x="{x + w / 2:.1f}" y="{ty:.1f}" text-anchor="middle" '
                       f'font-family="Microsoft YaHei" font-size="{detail_fs}" '
                       f'fill="{theme["muted"]}">{_esc(line)}</text>')
            ty += 18
        out.append("</g>")

    for edge, points in edge_paths:
        if not edge.get("label"):
            continue
        mode = layout.get("label_mode")
        key = (edge["from"], edge["to"])
        if mode == "target" and key not in layout.get("mid_edges", set()):
            tbox = boxes[edge["to"]]
            ox, oy = layout.get("label_offsets", {}).get(key, (0, 0))
            mx = tbox[0] - 55 + ox
            my = tbox[1] + tbox[3] / 2 + oy
        elif mode == "target":
            sbox = boxes[edge["from"]]
            tbox = boxes[edge["to"]]
            mx = ((sbox[0] + sbox[2]) + tbox[0]) / 2
            my = min(sbox[1], tbox[1]) - 14
        elif layout["edge_style"] == "straight":
            frac = 0.66 if edge["from"] in ("7", "EXT") else 0.55
            mx, my = _point_at(points, frac)
            my -= 4
        else:
            mx = sum(x for x, _ in points) / len(points)
            my = sum(y for _, y in points) / len(points)
        lines = edge["label"].split("\n")
        bw = max(len(line) for line in lines) * 10.4 + 16
        bh = len(lines) * 15 + 8
        out.append(f'<rect x="{mx - bw / 2:.1f}" y="{my - bh / 2:.1f}" width="{bw:.1f}" '
                   f'height="{bh:.1f}" rx="3" fill="{theme["label_bg"]}" fill-opacity="0.94"/>')
        for i, line in enumerate(lines):
            out.append(f'<text x="{mx:.1f}" y="{my - bh / 2 + 12 + i * 14:.1f}" '
                       f'text-anchor="middle" font-family="Microsoft YaHei" font-size="10" '
                       f'fill="{theme["label_fg"]}">{_esc(line)}</text>')

    out.append("</svg>")
    return "\n".join(out)


def main(argv=None):
    ap = argparse.ArgumentParser(description="RDR2 随机事件状态机图：校验 JSON + 渲染 SVG")
    ap.add_argument("--json", default=str(DEFAULT_JSON), help="state_graph.json 路径")
    ap.add_argument("--theme", choices=sorted(THEMES), default="dark", help="dark（工作台）/ paper（书稿）")
    ap.add_argument("--out", default="", help="输出 SVG；默认 JSON 同目录 fig_6_10_rules_<theme>.svg")
    ap.add_argument("--check", action="store_true", help="只校验，不写文件")
    args = ap.parse_args(argv)

    path = Path(args.json)
    if not path.exists() and args.json == str(DEFAULT_JSON) and FALLBACK_JSON.exists():
        path = FALLBACK_JSON
        print(f"[fallback] _scratch 源不存在，改用耐久副本：{path}", flush=True)
    if not path.exists():
        print(f"[FAIL] JSON 不存在：{path}")
        return 1
    data = json.loads(path.read_text(encoding="utf-8"))
    errs = validate(data)
    counts = {
        "states": sum(1 for n in data["nodes"] if n["kind"] in ("state", "exception", "cleanup")),
        "edges": len(data["edges"]),
        "monitors": len(data.get("monitors") or []),
    }
    if errs:
        print(f"[FAIL] {path}")
        for err in errs:
            print("  -", err)
        return 1
    print(f"[check] PASS {path.name}: {counts['states']} 状态 / {counts['edges']} 边 / "
          f"{counts['monitors']} 监视器")
    if args.check:
        return 0

    out = Path(args.out) if args.out else path.with_name(f"fig_6_10_rules_{args.theme}.svg")
    svg = render(data, args.theme)
    out.write_text(svg, encoding="utf-8", newline="\n")
    print(f"[render] {args.theme} → {out} ({len(svg):,} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
