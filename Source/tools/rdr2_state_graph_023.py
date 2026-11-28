#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""023 瓦伦丁女杀手：从源码生成 JSON 状态机（给工作台的正规数据源）。

数据来源：
  * 主 `switch (iLocal_647)`（L2225）内 19 次赋值；
  * 主 switch 外 5 处写入（L553=7、L708=14、L6475=12、L6523=14、L7084=7）；
  * 行号由 `rdr2_state_diagram_023.load_source_writes()` 回扫源码，1-based。

输出：
  export/story/state_graph_023.json

JSON 结构遵循 `rdr2-state-graph/v1`：
  * 12 个状态：0/1/3/4/7（主 switch case）+ 8/9/10/11/12/13/14（赋值目标）；
  * EXT：外部写入节点（不计入 states）；
  * 13 条不同边：主 switch 10 条 + 外部写入 3 条；
  * 24 次写入：主 switch 19 + 外部 5。

用法：
    python -X utf8 tools/rdr2_state_graph_023.py --check
    python -X utf8 tools/rdr2_state_graph_023.py
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import rdr2_state_diagram_023 as src023  # noqa: E402
import rdr2_state_graph as graph_tool  # noqa: E402

ROOT = Path(os.environ.get("RDR2_ROOT") or r"D:/BrainMaker/大镖客2解包分析")
OUT = ROOT / "export" / "story" / "state_graph_023.json"
BEAT = "beat_dark_alley_stabber"

TITLES = {
    "0": "0 女人拦下玩家求助",
    "1": "1 玩家跟她上楼",
    "3": "3 玩家看到尸体",
    "4": "4 她求玩家处理尸体",
    "7": "7 玩家回应她的请求",
    "8": "8 她翻脸/逃跑",
    "9": "9 她跑掉了",
    "10": "10 她掏钱给玩家",
    "11": "11 玩家走开，她不再等",
    "12": "12 玩家收下报酬",
    "13": "13 玩家拒绝，她离开",
    "14": "14 事件结束",
    "EXT": "EXT 外部阶段",
}
CASE_LINES = {"0": 2227, "1": 2238, "3": 2297, "4": 2339, "7": 2403}
DETAILS = {
    "0": ["女人在瓦伦丁街上拦住玩家", "玩家可以跟她上楼，也可以走开"],
    "1": ["玩家跟女人进酒馆、上楼", "她带玩家去看“出事的房间”"],
    "3": ["玩家看到屋里的尸体", "她解释：不杀他，死的就是我"],
    "4": ["她求玩家把尸体处理掉", "承诺把身上的钱都给玩家", "如果演出到逃跑节拍，她会跑掉（4→14）"],
    "7": ["玩家决定帮、不帮、动手还是报警", "7 由另一阶段写入，不是 4 的直接后继"],
    "8": ["玩家拒绝/动手 → 她翻脸逃跑", "本变量终点，事件收场"],
    "9": ["玩家没拦住/跟丢 → 她跑掉", "（本变量终点）"],
    "10": ["她把钱袋交给玩家（报酬）", "（本变量终点）"],
    "11": ["玩家走开 20 米 → 她不再等", "（本变量终点）"],
    "12": ["玩家收下报酬并道谢", "（本变量终点）"],
    "13": ["玩家拒绝 → 她收场离开", "（本变量终点）"],
    "14": ["她死/逃/被抓后结束", "清任务、清目标、关事件"],
    "EXT": ["5 处外部写入的汇总（不是监听）", "接回 7 / 推到 14 / 12"],
}
EDGE_LABELS = {
    ("0", "1"): "跟她上楼",
    ("1", "3"): "她带看尸体",
    ("3", "4"): "她求处理尸体",
    ("4", "14"): "演出到逃跑节拍",
    ("7", "8"): "拒绝/动手 → 她翻脸",
    ("7", "9"): "没拦住 → 她跑掉",
    ("7", "14"): "事件结束",
    ("7", "10"): "她掏钱",
    ("7", "13"): "玩家拒绝",
    ("7", "11"): "玩家走开 20 米",
    ("EXT", "7"): "其他阶段接回",
    ("EXT", "14"): "其他阶段结束",
    ("EXT", "12"): "玩家道谢/收钱",
}


def build() -> dict:
    transitions = src023.load_transitions()
    main_writes, external, sw_line = src023.load_source_writes()
    mapped = src023.pair_lines(transitions, main_writes)
    groups: dict[tuple[str, str], list[int]] = {}
    for t in mapped:
        groups.setdefault((str(t["from"]), str(t["to"])), []).append(int(t["line"]))
    ext_groups: dict[tuple[str, str], list[int]] = {}
    for w in external:
        ext_groups.setdefault(("EXT", str(w["to"])), []).append(int(w["line"]))

    nodes = []
    for nid in ("0", "1", "3", "4", "7", "8", "9", "10", "11", "12", "13", "14"):
        details = list(DETAILS.get(nid, []))
        lines = []
        for key, vals in groups.items():
            if key[1] == nid:
                lines += vals
        for key, vals in ext_groups.items():
            if key[1] == nid:
                lines += vals
        if nid in CASE_LINES:
            source = f"case {nid} L{CASE_LINES[nid]}"
        else:
            source = "/".join(f"L{x}" for x in sorted(lines)) or ("iLocal_647 = " + nid)
        nodes.append({
            "id": nid,
            "title": TITLES[nid],
            "kind": "state",
            "details": details,
            "source": source,
        })
    ext_lines = [int(w["line"]) for w in external]
    nodes.append({
        "id": "EXT",
        "title": TITLES["EXT"],
        "kind": "external",
        "details": list(DETAILS["EXT"]),
        "source": "/".join(f"L{x}" for x in ext_lines),
    })

    edges = []
    order = [("0", "1", 1), ("1", "3", 2), ("3", "4", 3), ("4", "14", 4),
             ("7", "8", 5), ("7", "9", 6), ("7", "14", 7), ("7", "10", 8),
             ("7", "13", 9), ("7", "11", 10)]
    for a, b, pri in order:
        lines = groups.get((a, b), [])
        if not lines:
            raise SystemExit(f"[FAIL] 缺少主 switch 边 {a}→{b}")
        label = EDGE_LABELS.get((a, b), f"iLocal_647 = {b}")
        edges.append({
            "id": f"e{a}_{b}",
            "from": a,
            "to": b,
            "kind": "switch",
            "label": label,
            "style": "solid",
            "color": "normal",
            "priority": pri,
            "source": "/".join(f"L{x}" for x in sorted(lines)),
        })
    for i, (a, b) in enumerate([("EXT", "7"), ("EXT", "14"), ("EXT", "12")], start=11):
        lines = ext_groups.get((a, b), [])
        if not lines:
            raise SystemExit(f"[FAIL] 缺少外部写入边 {a}→{b}")
        edges.append({
            "id": f"x{b}",
            "from": a,
            "to": b,
            "kind": "external",
            "label": EDGE_LABELS.get((a, b), f"外部写 {b}"),
            "style": "dashed",
            "color": "muted",
            "priority": i,
            "source": "/".join(f"L{x}" for x in sorted(lines)),
        })

    return {
        "schema": "rdr2-state-graph/v1",
        "meta": {
            "event": BEAT,
            "title": "023 瓦伦丁女杀手 · iLocal_647 状态机（主 switch + 外部写入）",
            "variant": "source",
            "source_file": "大镖客2随机事件分析/01_原材料/01_游戏脚本/beat_dark_alley_stabber.c",
            "counts": {"states": 12, "state_edges": 13, "monitors": 0, "control_edges": 0},
            "notes": [
                f"主 switch 在 L{sw_line}；主 switch 内 19 次赋值，外部写入 5 次，共 24 次。",
                "13 条不同边 = 主 switch 10 条 + 外部写入 3 条（EXT→7/14/12）。",
                "12 号状态只由 L6475 的外部写入引入。",
                "本图只覆盖 iLocal_647；4→7 没有直接赋值，7 由 iLocal_648 case4 / func_195 等阶段写入（L553/L7084）。",
                "所以 4 只有 14 这个提前收场出口；正常玩家选择在 7，不是 4→14。",
                "4→14 触发：动画事件 811542464（L2355）或 func_190() 的 phase>0.59/0.865（L2396）；触发后 TASK_FLEE_PED，置 14。",
                "EXT 是 5 处外部写入的汇总节点，不是 AUX 监听；本图没有持续监视器。",
                "8–13 在 iLocal_647 中只写不读（无 case、无条件读取），是本变量的终点；后续由 iLocal_431/iLocal_820 等外部变量继续。",
                "节点标题/边标签按源码可见动作 + 第 7 章五种走法写成玩法话术；",
                "8/9/10/11/12/13/14 的剧情语义是人工解读，非源码枚举；source 字段保留 1-based 行号。",
            ],
        },
        "nodes": nodes,
        "monitors": [],
        "edges": edges,
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description="生成 023 的 JSON 状态机")
    ap.add_argument("--check", action="store_true", help="只校验，不写文件")
    args = ap.parse_args(argv)
    data = build()
    errs = graph_tool.validate(data)
    counts = data["meta"]["counts"]
    print(f"[check] {BEAT}: {counts['states']} 状态 / {counts['state_edges']} 边 / "
          f"{len(data['nodes'])} 节点（含 EXT）", flush=True)
    if errs:
        print("[FAIL] JSON 校验失败：")
        for e in errs:
            print("  -", e)
        return 1
    if args.check:
        return 0
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"[json] {OUT} ({OUT.stat().st_size:,} bytes)", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
