#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Hard readability/aesthetic gate for rdr2-state-graph-multism JSON.

Exit 1 if any checked artifact fails. This is the gate referenced by README.md
and docs/任务与剧情/RDR2_状态机交付品质门槛.md.

Checks (0 tolerance):
  1. no placeholder titles ("玩法待核") or placeholder details
  2. no generic edge labels ("源码条件满足", "系统执行子步骤")
  3. every machine has a real name, init_note, machine_note
  4. DYNAMIC nodes have authored copy, not "动态目标（未推断值域）"
  5. node text fits 460x165 (title 11 chars/line, details 16 chars/line)
  6. numeric state titles start with "<id> "
"""
from __future__ import annotations
import argparse
import json
import math
import os
import sys
from pathlib import Path

ROOT = Path(os.environ.get("RDR2_ROOT") or r"D:/BrainMaker/大镖客2解包分析")
STABLE = ROOT / "export" / "story"
GENERIC_TITLES = ("玩法待核", "系统检查此步骤")
GENERIC_LABELS = {"源码条件满足", "系统执行子步骤"}


def check_file(path: Path) -> tuple[list[str], dict]:
    errs: list[str] = []
    data = json.loads(path.read_text(encoding="utf-8"))
    machines = data.get("machines") or []
    nodes = [n for m in machines for n in (m.get("nodes") or [])]
    edges = [e for m in machines for e in (m.get("edges") or [])] + list(data.get("cross_edges") or [])
    stats = {"machines": len(machines), "nodes": len(nodes), "edges": len(edges)}

    for m in machines:
        name = (m.get("name") or "").strip()
        if not name or "源码switch写入组" in name:
            errs.append(f"{m.get('id')}: machine name still generic/empty: {name!r}")
        if not m.get("init_note"):
            errs.append(f"{m.get('id')}: missing init_note")
        if not m.get("machine_note"):
            errs.append(f"{m.get('id')}: missing machine_note")

    for m in machines:
        for n in m.get("nodes") or []:
            nid = str(n.get("id"))
            title = str(n.get("title") or "")
            details = [str(d) for d in (n.get("details") or [])]
            if not title:
                errs.append(f"{m['id']}/{nid}: empty title")
            if any(g in title for g in GENERIC_TITLES):
                errs.append(f"{m['id']}/{nid}: placeholder title {title!r}")
            if any("待核：本图仅提取源码条件与出口" in d for d in details):
                errs.append(f"{m['id']}/{nid}: placeholder details")
            if nid == "DYNAMIC":
                if "动态目标（未推断值域）" in title or any("不伪造0" in d for d in details):
                    errs.append(f"{m['id']}/DYNAMIC: still generic dynamic target")
            if nid.isdigit() and not title.startswith(nid + " "):
                errs.append(f"{m['id']}/{nid}: title does not start with '{nid} '")
            tlines = max(1, math.ceil(len(title) / 11))
            dlines = sum(max(1, math.ceil(len(d) / 16)) for d in details)
            height = 24 + tlines * 17 + 4 + dlines * 15
            if height > 165 - 8:
                errs.append(f"{m['id']}/{nid}: text overflow est {height}px > 157px")

    for e in edges:
        label = str(e.get("label") or "")
        if label in GENERIC_LABELS:
            errs.append(f"{e.get('id')}: generic edge label {label!r}")
    # 连通性：根机有 ≥3 个数字状态却 0 条状态→状态边，基本可以确定是“参数式写入没解析”
    # （004/006 的 func_130/func_499 就是这种：31 条写全指 DYNAMIC）。
    root = (data.get("meta") or {}).get("root_machine")
    rm = next((m for m in machines if m.get("id") == root), None)
    if rm:
        nums = [n for n in rm.get("nodes") or [] if str(n.get("id", "")).isdigit()]
        ss = [e for e in rm.get("edges") or []
              if str(e.get("from", "")).isdigit() and str(e.get("to", "")).isdigit()]
        if len(nums) >= 3 and not ss:
            # 被别的机驱动的状态机：本机没有内部迁移，但跨机边应当覆盖它的状态
            cross_in = [c for c in (data.get("cross_edges") or [])
                        if (c.get("to") or {}).get("machine") == root
                        and str((c.get("to") or {}).get("node", "")).isdigit()]
            if len(cross_in) < 2:
                if rm.get("external_driven"):
                    ev = (rm.get("debt") or {}).get("evidence") or []
                    if not ev:
                        errs.append(f"{root}: 声明 external_driven 但没有 debt.evidence 源码行")
                else:
                    errs.append(f"{root}: {len(nums)} 个数字状态但 0 条状态→状态边（参数式写入未解析？）")
    return errs, stats


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", action="append", default=[], help="specific JSON path(s)")
    args = ap.parse_args()
    paths = [Path(p) for p in args.json] or sorted(STABLE.glob("*_multism.json"))
    total = 0
    failed = 0
    for p in paths:
        if not p.exists():
            print(f"[missing] {p}")
            failed += 1
            continue
        errs, stats = check_file(p)
        total += 1
        if errs:
            failed += 1
            print(f"FAIL {p.name} {stats} errors={len(errs)}")
            for e in errs[:20]:
                print("  -", e)
            if len(errs) > 20:
                print(f"  ... {len(errs) - 20} more")
        else:
            print(f"PASS {p.name} {stats}")
    print(f"=== QUALITY GATE: {'PASS' if failed == 0 else 'FAIL'} === files={total} failed={failed}")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())