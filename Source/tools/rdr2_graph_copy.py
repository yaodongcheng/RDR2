#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""把「人工文案 overlay」合并进自动结构图，产出 curated 版多状态机 JSON。

分工：
  export/story/auto/     结构（机器自动生成，可重跑，不手改）
  export/story/copy/     人工文案 overlay（每事件一个 JSON，只写文案，不写结构）
  export/story/curated/  合并产物（阅读器优先读这里，其次 auto）

overlay 格式（最小可用）：
{
  "beat": "beat_animal_attack",
  "intro": "120–220 字玩法介绍……",
  "forks": [{"at": "0", "to": "1", "line": "L2862", "label": "玩家靠近"}],
  "machines": {"M6": {"name": "主事件：野兽袭击", "init_note": "初值 0：还没开始",
                       "machine_note": "只推进袭击阶段，不写结果槽"}},
  "nodes": {"M6": {"0": {"title": "0 载入袭击演出", "details": ["L2825 取位置", "L2830 绑定演出"]}}}
}

规则（工具会硬校验）：
  * machines / nodes 的 id 必须存在；数字节点 title 必须以 "<id> " 开头且 ≤22 字；
  * details 最多 2 条、每条 ≤30 字（含 L####）；
  * intro 非空、≤400 字；forks 里 at/to 必须是该机节点，line 必须 L####；
  * 合并后必须过 rdr2_state_graph_multism.validate + _check_state_graph_quality.check_file。

用法：
    python -X utf8 tools/rdr2_graph_copy.py --beat beat_animal_attack
    python -X utf8 tools/rdr2_graph_copy.py --all
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rdr2_state_graph_multism import validate  # noqa: E402
from _check_state_graph_quality import check_file  # noqa: E402
from rdr2_event_names import EVENTS  # noqa: E402

ROOT = Path(os.environ.get("RDR2_ROOT") or r"D:/BrainMaker/大镖客2解包分析")
STORY = ROOT / "export" / "story"
AUTO = STORY / "auto"
COPY = STORY / "copy"
CURATED = STORY / "curated"
# 手写 canonical 的事件：不许用 auto 图覆盖（025/050 的机数/结构与 auto 不同）
CANON_ONLY = {"beat_dead_john", "beat_injured_rider", "beat_dark_alley_stabber"}


def auto_path(no: int, beat: str) -> Path:
    return AUTO / f"state_graph_{no:03d}_{beat}_multism.json"


def apply_overlay(data: dict, ov: dict) -> list[str]:
    errs: list[str] = []
    meta = data.setdefault("meta", {})
    if ov.get("intro"):
        if len(ov["intro"]) > 400:
            errs.append("intro 超过 400 字")
        meta["intro"] = ov["intro"]
    if ov.get("forks"):
        meta["forks"] = ov["forks"]
    by_id = {m["id"]: m for m in data.get("machines") or []}
    for mid, patch in (ov.get("machines") or {}).items():
        m = by_id.get(mid)
        if not m:
            errs.append(f"machines.{mid}: 机不存在")
            continue
        for k in ("name", "init_note", "machine_note"):
            if patch.get(k):
                m[k] = patch[k]
    for mid, nodes in (ov.get("nodes") or {}).items():
        m = by_id.get(mid)
        if not m:
            errs.append(f"nodes.{mid}: 机不存在")
            continue
        ids = {n["id"]: n for n in m["nodes"]}
        for nid, patch in nodes.items():
            n = ids.get(str(nid))
            if not n:
                errs.append(f"nodes.{mid}.{nid}: 节点不存在")
                continue
            title = patch.get("title")
            if title:
                if str(nid).isdigit() and not title.startswith(str(nid) + " "):
                    errs.append(f"nodes.{mid}.{nid}: title 必须以 '{nid} ' 开头")
                if len(title) > 22:
                    errs.append(f"nodes.{mid}.{nid}: title 超过 22 字")
                n["title"] = title
            if patch.get("details"):
                ds = patch["details"]
                if len(ds) > 2:
                    errs.append(f"nodes.{mid}.{nid}: details 超过 2 条")
                for d in ds:
                    if not isinstance(d, str):
                        errs.append(f"nodes.{mid}.{nid}: details 必须是字符串（发现 {type(d).__name__}）")
                        continue
                    if len(d) > 30:
                        errs.append(f"nodes.{mid}.{nid}: 详情超过 30 字：{d}")
                n["details"] = ds
            n["semantic_status"] = "curated"
    for mid, edges in (ov.get("edges") or {}).items():
        m = by_id.get(mid)
        if not m:
            errs.append(f"edges.{mid}: 机不存在")
            continue
        eids = {e["id"]: e for e in m["edges"]}
        for eid, patch in edges.items():
            e = eids.get(eid)
            if not e:
                errs.append(f"edges.{mid}.{eid}: 边不存在")
                continue
            if patch.get("label"):
                if len(patch["label"]) > 16:
                    errs.append(f"edges.{mid}.{eid}: label 超过 16 字")
                e["label"] = patch["label"]
            if patch.get("condition"):
                e["condition"] = patch["condition"]
    for f in meta.get("forks") or []:
        m = by_id.get(f.get("m", "")) or None
        if m is None:
            # forks 默认属于 root machine
            m = by_id.get(data["meta"].get("root_machine"))
        ids = {n["id"] for n in (m or {}).get("nodes", [])}
        if str(f.get("at")) not in ids or str(f.get("to")) not in ids:
            errs.append(f"forks: {f.get('at')}->{f.get('to')} 节点不存在")
        if not str(f.get("line", "")).startswith("L"):
            errs.append(f"forks: {f.get('at')}->{f.get('to')} 缺 L#### 行号")
    data["meta"]["notes"] = list(meta.get("notes") or []) + ["人工文案 overlay 已合并：export/story/copy/"]
    return errs


def merge_one(no: int, beat: str, cn: str) -> tuple[bool, str]:
    ap = auto_path(no, beat)
    cp = COPY / f"{beat}.json"
    if not ap.exists():
        return False, f"缺自动结构图：{ap.name}"
    if not cp.exists():
        return False, "缺 overlay"
    data = json.loads(ap.read_text(encoding="utf-8"))
    ov = json.loads(cp.read_text(encoding="utf-8"))
    errs = apply_overlay(data, ov)
    errs += validate(data)
    CURATED.mkdir(parents=True, exist_ok=True)
    out = CURATED / f"state_graph_{no:03d}_{beat}_multism.json"
    out.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    qerrs, _ = check_file(out)
    errs += [f"gate: {e}" for e in qerrs]
    return (not errs), "; ".join(errs[:6])


def merge_custom(no: int, beat: str, cn: str, src: Path, out: Path) -> tuple[bool, str]:
    """用指定源文件 + overlay 合并到指定路径（023 这种手写图补文案用）。"""
    cp = COPY / f"{beat}.json"
    if not src.exists():
        return False, f"缺源图：{src}"
    if not cp.exists():
        return False, "缺 overlay"
    data = json.loads(src.read_text(encoding="utf-8"))
    ov = json.loads(cp.read_text(encoding="utf-8"))
    errs = apply_overlay(data, ov)
    errs += validate(data)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    qerrs, _ = check_file(out)
    errs += [f"gate: {e}" for e in qerrs]
    return (not errs), "; ".join(errs[:6])


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--beat")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--source", help="显式源 JSON（默认 export/story/auto/<no>_<beat>）")
    ap.add_argument("--out", help="显式输出路径（默认 export/story/curated/<no>_<beat>）")
    a = ap.parse_args(argv)
    todo = [(e["no"], e["beat"], e["cn"]) for e in EVENTS]
    if a.beat:
        todo = [x for x in todo if x[1] == a.beat]
    elif not a.all:
        ap.error("--beat 或 --all")
    if not COPY.is_dir():
        COPY.mkdir(parents=True, exist_ok=True)
    ok = 0
    for no, beat, cn in todo:
        # 手写 canonical 的 3 个事件：无论 --all 还是 --beat，都不许走 auto 源
        if beat in CANON_ONLY and not a.source:
            if a.all:
                ok += 1
                print(f"[{no:03d}] {beat:28s} SKIP canonical（手写版，禁止用 auto 覆盖）", flush=True)
            else:
                print(f"[{no:03d}] {beat:28s} REFUSE：手写 canonical 必须显式 --source <canonical，--out 目标>",
                      flush=True)
            continue
        if a.source or a.out:
            src = Path(a.source) if a.source else auto_path(no, beat)
            out = Path(a.out) if a.out else CURATED / f"state_graph_{no:03d}_{beat}_multism.json"
            good, msg = merge_custom(no, beat, cn, src, out)
        else:
            good, msg = merge_one(no, beat, cn)
        ok += good
        print(f"[{no:03d}] {beat:28s} {'PASS' if good else 'FAIL ' + msg}", flush=True)
    print(f"[done] {ok}/{len(todo)} curated 合并通过 → {CURATED}")
    return 0 if ok == len(todo) else 1


if __name__ == "__main__":
    sys.exit(main())