#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""生成 050 截肢男的多状态机 JSON（rdr2-state-graph-multism/v1）。

结构（源码依据）：
  M1 iLocal_887 外层阶段机：0 加载 → 1 准备 → 3 布置 → 4 运行（L406–L622）
  M2 iLocal_885 加载机：0 发请求 → 1 逐项等加载（L874–L945，由 M1.0 的 func_10 调用）
  M3 iLocal_659 监视器轮询：0 马 → 1 伤者 → 2 医生（L481–L609，在 M1.4 内）
  M4 iLocal_886 主事件机：17 状态 / 25 边（L2331 起，由 M1.4 的 func_42 调用，L611）

M4 直接复用 export/story/state_graph_050.json 的节点/边（去掉 3 个监视器节点和
monitor_write 边，改由 M3 的跨机写入表示）。

用法：
  python -X utf8 tools\\rdr2_state_graph_multism_050.py --check
  python -X utf8 tools\\rdr2_state_graph_multism_050.py
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(os.environ.get("RDR2_ROOT") or r"D:/BrainMaker/大镖客2解包分析")
SRC = ROOT / "export" / "story" / "state_graph_050.json"
OUT = ROOT / "export" / "story" / "state_graph_050_multism.json"


def N(nid, title, details, source="", kind="state", terminal=False):
    return {"id": nid, "title": title, "details": details, "source": source,
            "kind": kind, "terminal": terminal}


def E(eid, frm, to, condition, label, source, style="solid", kind="switch"):
    return {"id": eid, "from": frm, "to": to, "condition": condition,
            "label": label, "source": source, "style": style, "kind": kind}


M1_NODES = [
    N("0", "0 加载资源", ["系统先请求这一局要用的资源"], "L408"),
    N("1", "1 事件准备", ["系统初始化事件参数、定位伤者/马/诊所"], "L414"),
    N("3", "3 布置场景", ["系统摆好触发区/镜头/追踪点"], "L430"),
    N("4", "4 事件开始", ["伤者倒地，主事件机开始跑"], "L445"),
]
M1_EDGES = [
    E("E1", "0", "1", "加载机返回「可以开场」", "资源加载完成", "L409/L411"),
    E("E2", "1", "3", "事件参数初始化完成", "初始化完成", "L415/L423"),
    E("E3", "3", "4", "场景/镜头/追踪点布置完成", "布置完成", "L431/L442"),
]

M2_NODES = [
    N("0", "0 发出加载请求", ["系统请求动画片段集、可背起配置、模型"], "L876"),
    N("1", "1 逐项等加载", ["没齐就这一帧先回去，齐了返回可以开场"], "L897"),
]
M2_EDGES = [E("E4", "0", "1", "请求都发出去了", "开始等加载", "L894")]

M3_NODES = [
    N("0", "0 查马", ["看马有没有被玩家动/受伤"], "L483"),
    N("1", "1 查伤者", ["看伤者有没有被玩家打/威胁"], "L507"),
    N("2", "2 查医生", ["看医生有没有被威胁/着火/倒地"], "L577"),
]
M3_EDGES = [
    E("E5", "0", "1", "这一帧查完马，轮到伤者", "轮到伤者", "L505"),
    E("E6", "1", "2", "这一帧查完伤者，轮到医生", "轮到医生", "L575"),
    E("E7", "2", "0", "三个都查完，回到马", "回到马", "L607"),
]

CROSS = [
    {"id": "X1", "from": {"machine": "M1", "node": "0"}, "to": {"machine": "M2", "node": "0"},
     "condition": "M1.0 调加载机，先发资源请求", "label": "调加载机", "source": "L409", "style": "call"},
    {"id": "X2", "from": {"machine": "M2", "node": "1"}, "to": {"machine": "M1", "node": "1"},
     "condition": "加载机返回「可以开场」", "label": "加载完，外层进 1", "source": "L944/L411",
     "style": "return"},
    {"id": "X3", "from": {"machine": "M1", "node": "4"}, "to": {"machine": "M4", "node": "0"},
     "condition": "M1.4 每帧调主事件机", "label": "启动主事件机", "source": "L611", "style": "call"},
    {"id": "X4", "from": {"machine": "M1", "node": "4"}, "to": {"machine": "M3", "node": "0"},
     "condition": "M1.4 每帧轮询监视器", "label": "轮询监视器", "source": "L481", "style": "call"},
    {"id": "X5", "from": {"machine": "M3", "node": "0"}, "to": {"machine": "M4", "node": "11"},
     "condition": "玩家动了马/马受威胁", "label": "写 11：伤者等扛", "source": "L496/L520", "style": "write"},
    {"id": "X6", "from": {"machine": "M3", "node": "1"}, "to": {"machine": "M4", "node": "4"},
     "condition": "伤者被玩家打/威胁", "label": "写 4：医生翻脸支线", "source": "L532/L550", "style": "write"},
    {"id": "X7", "from": {"machine": "M3", "node": "2"}, "to": {"machine": "M4", "node": "4"},
     "condition": "医生被威胁/着火/倒地", "label": "写 4：医生翻脸支线", "source": "L600", "style": "write"},
]

LAYOUT = {
    "canvas": {"w": 2800, "h": 1900},
    "frames": {
        "M1": {"x": 60, "y": 110, "w": 1200, "h": 300},
        "M2": {"x": 2020, "y": 110, "w": 700, "h": 300},
        "M3": {"x": 2020, "y": 480, "w": 700, "h": 420},
        "M4": {"x": 60, "y": 480, "w": 1900, "h": 1320},
    },
    "nodes": {
        "M1": {"0": [110, 200, 220, 110], "1": [400, 200, 220, 110],
               "3": [690, 200, 220, 110], "4": [980, 200, 220, 110]},
        "M2": {"0": [2070, 205, 280, 90], "1": [2070, 315, 280, 90]},
        "M3": {"0": [2070, 550, 280, 90], "1": [2070, 660, 280, 90],
               "2": [2070, 770, 280, 90]},
        "M4": {},
    },
}


def build_m4() -> tuple[list, list]:
    g = json.loads(SRC.read_text(encoding="utf-8"))
    nodes, edges = [], []
    for n in g["nodes"]:
        if n["id"] in ("MON_H", "MON_V", "MON_D"):
            continue
        kind = n.get("kind", "state")
        terminal = n["id"] == "END"
        if n["id"] == "EXT":
            kind = "external"
        nodes.append(N(n["id"], n["title"], n.get("details") or [], n.get("source", ""), kind, terminal))
    for e in g["edges"]:
        if e.get("kind") == "monitor_write":
            continue
        style = "write" if e.get("style") == "dashed" else "solid"
        edges.append(E(e["id"], e["from"], e["to"], e.get("label", ""), e.get("label", ""),
                       e.get("source", ""), style, e.get("kind", "switch")))
    # 手排：4 列 × 5 行（只保证不重叠，不追求最优）
    order = ["0", "1", "3", "11", "12", "13", "14", "15", "9", "16", "17", "19",
             "4", "5", "6", "8", "18", "EXT", "END"]
    xs = [160, 640, 1120, 1600]
    ys = [550, 720, 890, 1060, 1230]
    for i, nid in enumerate(order):
        LAYOUT["nodes"]["M4"][nid] = [xs[i % 4], ys[i // 4], 220, 100]
    return nodes, edges


M4_NODES, M4_EDGES = build_m4()

MACHINES = [
    {"id": "M1", "var": "iLocal_887", "cases": "0/1/3/4", "name": "事件阶段推进", "role": "outer",
     "parent": None, "entry": "0", "color": "#a879e0",
     "contains": [{"machine": "M4", "at_state": "4"}],
     "nodes": M1_NODES, "edges": M1_EDGES},
    {"id": "M2", "var": "iLocal_885", "cases": "0/1", "name": "开场资源加载", "role": "helper",
     "parent": "M1", "parent_state": "0", "entry": "0", "color": "#4fb3ad",
     "nodes": M2_NODES, "edges": M2_EDGES},
    {"id": "M3", "var": "iLocal_659", "cases": "0/1/2", "name": "异常监视器轮询", "role": "helper",
     "parent": "M1", "parent_state": "4", "entry": "0", "color": "#d86b7c",
     "nodes": M3_NODES, "edges": M3_EDGES},
    {"id": "M4", "var": "iLocal_886", "cases": "0/1/3/4/5/6/8/9/11/12/13/14/15/16/17/18/19",
     "name": "主事件", "role": "inner", "parent": "M1", "parent_state": "4", "entry": "0",
     "color": "#4d9fd0", "nodes": M4_NODES, "edges": M4_EDGES},
]

DATA = {
    "schema": "rdr2-state-graph-multism/v1",
    "meta": {
        "event": "beat_injured_rider",
        "no": 50,
        "cn": "受伤的骑手（截肢男）",
        "en": "Injured Rider",
        "title": "截肢男 · 多状态机事件图（外层阶段 / 加载 / 监视器 / 主事件）",
        "root_machine": "M1",
        "counts": {
            "machines": len(MACHINES),
            "nodes": sum(len(m["nodes"]) for m in MACHINES),
            "edges": sum(len(m["edges"]) for m in MACHINES),
            "cross_edges": len(CROSS),
            "monitors": 1,
        },
        "notes": [
            "M4 用 parent=M1 / parent_state=4 嵌在 M1.4 内：L611 的 func_42 调主事件机。",
            "M2 是 M1.0 的加载机（L409 func_10）；M3 是 M1.4 里的监视器轮询（L481）。",
            "M4 直接复用 state_graph_050.json 的节点/边；3 个监视器节点改成 M3 的跨机写入。",
            "solid=机内顺序；call=调另一台机；write=跨机写状态；return=子机返回父机。",
            "M4 的 5/6/18→19 善后汇合边仍在 M4 内，不另画汇合点。",
        ],
    },
    "machines": MACHINES,
    "cross_edges": CROSS,
    "layout": LAYOUT,
}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="生成 050 多状态机 JSON")
    ap.add_argument("--check", action="store_true", help="只校验，不写文件")
    args = ap.parse_args(argv)
    ids = {m["id"] for m in MACHINES}
    errs = []
    for m in MACHINES:
        nids = {n["id"] for n in m["nodes"]}
        for e in m["edges"]:
            if e["from"] not in nids or e["to"] not in nids:
                errs.append(f"{m['id']} {e['id']} 节点引用无效")
        if m.get("parent") and m["parent"] not in ids:
            errs.append(f"{m['id']} parent 无效")
        for n in m["nodes"]:
            if n["id"] not in LAYOUT["nodes"].get(m["id"], {}):
                errs.append(f"{m['id']}.{n['id']} 没有布局坐标")
    for c in CROSS:
        if c["from"]["machine"] not in ids or c["to"]["machine"] not in ids:
            errs.append(f"{c['id']} machine 无效")
    if errs:
        print("[check] FAIL")
        for e in errs:
            print(" -", e)
        return 1
    print(f"[check] PASS {len(MACHINES)} machines / {DATA['meta']['counts']['nodes']} nodes / "
          f"{DATA['meta']['counts']['edges']} edges / {len(CROSS)} cross_edges")
    if not args.check:
        OUT.parent.mkdir(parents=True, exist_ok=True)
        OUT.write_text(json.dumps(DATA, ensure_ascii=False, indent=2), encoding="utf-8")
        print("[json]", OUT)
    return 0


if __name__ == "__main__":
    sys.exit(main())