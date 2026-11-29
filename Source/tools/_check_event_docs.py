#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""随机事件文档总闸门：状态机四方对账 + 逐行可读性，两条都过才 PASS。

用法：
    python -X utf8 tools/_check_event_docs.py
    python -X utf8 tools/_check_event_docs.py --strict

退出码 1 = 任一检查有硬失败。
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))

import _check_beat_readability as readability  # noqa: E402
import _check_state_graph_source as consistency  # noqa: E402


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="随机事件文档总闸门")
    ap.add_argument("--strict", action="store_true", help="复核项/全量空白也算失败")
    ap.add_argument("--quality", action="store_true", help="模板空话也算失败")
    args = ap.parse_args(argv)
    print("=== 1/2 状态机四方对账 ===", flush=True)
    rc1 = consistency.main(["--all"] + (["--strict"] if args.strict else []))
    print("\n=== 2/2 逐行可读性 ===", flush=True)
    rc2 = readability.main(["--all"] + (["--strict"] if args.strict else [])
                            + (["--quality"] if args.quality else []))
    ok = rc1 == 0 and rc2 == 0
    print(f"\n=== EVENT DOCS GATE: {'PASS' if ok else 'FAIL'} ===")
    print(f"state_graph={rc1} readability={rc2}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())