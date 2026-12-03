#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""在全部本地化字幕里反查一句中文，并给出 yldb 文件 / 偏移 / 任务 / 脚本。

用法：
    python tools/find_dialogue.py "求你帮我"
    python tools/find_dialogue.py "求你帮我" --limit 10
    python tools/find_dialogue.py "求你帮我" --json
    python tools/find_dialogue.py "Ride" --bank arthur.yldb

数据源：
    export/story/dialogue_chinesesimp.txt   （全部 yldb 的汇总，339k 行）
    export/book_all/reference_subtitles.json（B 站 OCR）
    export/book_all/视频标题对照.csv        （P 号 -> beat 脚本）

注意：
    · 默认输出的是“字幕库文件”，不是 .c 源文件。
    · 任务字幕可映射到任务脚本；随机事件字幕只能给出 OCR 命中的 P 号+脚本。
    · OCR 的 P 号 → 脚本名按 `rdr2_video_map.py` 的 2026-12-02 修正表覆盖（旧 `视频标题对照.csv` 有错位）。
    · 不做模糊编造：查不到就输出空，不猜。
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import re
import sys
from collections import defaultdict
from pathlib import Path

try:
    import rdr2_video_map as video_map  # 145P 视频 → beat 的修正表（2026-12-02）
except Exception:
    video_map = None

# tools/ 是 H: 盘 Source 的 junction；数据在 D: 工作区。
ROOT = Path(os.environ.get("RDR2_ROOT", r"D:\BrainMaker\大镖客2解包分析"))
DIALOGUE = ROOT / "export" / "story" / "dialogue_chinesesimp.txt"
OCR = ROOT / "export" / "book_all" / "reference_subtitles.json"
CROSS = ROOT / "export" / "book_all" / "视频标题对照.csv"
MISSIONS = ROOT / "export" / "levels" / "world" / "missions_story.csv"
SCRIPTS = ROOT / "export" / "levels" / "world" / "mission_scripts_plus.json"
FLOW = ROOT / "export" / "levels" / "world" / "mission_flow.json"
LANG = ROOT / "raw" / "story" / "lang" / "chinesesimp"


def norm(s: str) -> str:
    """去掉 RDR2 富文本标记与标点/空白，只保留中英文数字，便于“求你帮我”命中“求你......帮我！”。"""
    s = re.sub(r"~[^~]*~", "", str(s))
    return "".join(
        ch for ch in s
        if ("\u4e00" <= ch <= "\u9fff") or ch.isascii() and ch.isalnum()
    ).lower()


def load_rows():
    rows = []
    if not DIALOGUE.exists():
        sys.exit(f"缺少汇总文件：{DIALOGUE}\n先跑 python tools/yldb_dump.py --dir raw/story/lang/chinesesimp --out export/story/dialogue_chinesesimp.txt")
    for line in DIALOGUE.open(encoding="utf-8", errors="replace"):
        if not line or line.startswith("#"):
            continue
        parts = line.rstrip("\n").split("\t", 2)
        if len(parts) != 3:
            continue
        bank, off, text = parts
        if not text.strip():
            continue
        rows.append((bank, off, text))
    return rows


def load_bank_tasks():
    tasks = defaultdict(list)
    scripts = {}
    if SCRIPTS.exists():
        scripts = json.loads(SCRIPTS.read_text(encoding="utf-8"))
    if MISSIONS.exists():
        for r in csv.DictReader(MISSIONS.open(encoding="utf-8-sig")):
            bank = (r.get("dialogue_bank") or "").strip()
            if not bank:
                continue
            tasks[bank].append({
                "id": r.get("id", ""),
                "title": r.get("title_zh", ""),
                "script": (scripts.get(r.get("id", "")) or {}).get("script", ""),
            })
    if FLOW.exists():
        flow = json.loads(FLOW.read_text(encoding="utf-8"))
        for mid, v in flow.items():
            bank = (v.get("bank") or "").strip()
            if not bank:
                continue
            item = {"id": mid, "title": v.get("title_zh", ""), "script": v.get("script", "")}
            if not any(x["id"] == mid for x in tasks[bank]):
                tasks[bank].append(item)
    return tasks


def load_ocr():
    if not OCR.exists():
        return {}
    raw = json.loads(OCR.read_text(encoding="utf-8"))
    cross = {}
    if CROSS.exists():
        for r in csv.DictReader(CROSS.open(encoding="utf-8-sig")):
            try:
                cross[int(r["page"])] = {"script": r.get("script", ""), "title": r.get("title", "")}
            except ValueError:
                pass
    out = []
    for page_s, v in raw.items():
        try:
            page = int(page_s)
        except ValueError:
            continue
        for row in v.get("rows", []):
            text = row.get("text", "")
            if not norm(text):
                continue
            script = cross.get(page, {}).get("script", "")
            if video_map is not None:
                b = video_map.page_beat(page)
                script = (b + ".c") if b else ""  # 旧表有错位，按修正表覆盖
            out.append({
                "page": page,
                "page_title": v.get("title", ""),
                "time": row.get("t", 0),
                "text": text,
                "script": script,
            })
    return out


def main():
    ap = argparse.ArgumentParser(description="中文台词 -> yldb 文件 / 偏移 / 任务 / 脚本")
    ap.add_argument("query", help="要查的中文台词（可只写关键词）")
    ap.add_argument("--limit", type=int, default=30)
    ap.add_argument("--bank", default="", help="只查某个 yldb，例如 reir_rider.yldb")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--no-ocr", action="store_true", help="不查 B 站 OCR")
    args = ap.parse_args()

    q = norm(args.query)
    if not q:
        sys.exit("查询串去掉标点后为空")

    tasks = load_bank_tasks()
    rows = load_rows()
    hits = []
    for bank, off, text in rows:
        if args.bank and bank != args.bank:
            continue
        if q in norm(text):
            hits.append({"bank": bank, "offset": off, "text": text, "tasks": tasks.get(bank, [])})

    ocr_hits = []
    if not args.no_ocr:
        for r in load_ocr():
            if q in norm(r["text"]):
                ocr_hits.append(r)

    if args.json:
        hits.sort(key=lambda h: (norm(h["text"]) != q, len(h["text"]), h["bank"]))
        print(json.dumps({
            "query": args.query,
            "yldb_hits": hits[:args.limit],
            "ocr_hits": ocr_hits[:args.limit],
            "yldb_total": len(hits),
            "ocr_total": len(ocr_hits),
        }, ensure_ascii=False, indent=2))
        return

    hits.sort(key=lambda h: (norm(h["text"]) != q, len(h["text"]), h["bank"]))
    print(f"查询：{args.query}")
    print(f"字幕库命中：{len(hits)} 条；OCR 命中：{len(ocr_hits)} 条\n")
    for i, h in enumerate(hits[:args.limit], 1):
        src = LANG / h["bank"]
        exact = "★ 同文" if norm(h["text"]) == q else ""
        print(f"[{i}] {h['text'].strip()} {exact}")
        print(f"    yldb：{src}  offset={h['offset']}")
        if h["tasks"]:
            for t in h["tasks"][:4]:
                print(f"    任务：{t['id']} {t['title']}  脚本：{t['script'] or '—'}")
        else:
            print("    任务/脚本：—（该 bank 没有任务映射；随机事件请看下面 OCR 命中）")
        print()

    if ocr_hits:
        print("OCR 命中（B 站视频画面，不是 yldb 的 key 映射）：")
        for o in ocr_hits[:args.limit]:
            print(f"  P{o['page']} {o['page_title']}  {o['time']}s  脚本：{o['script'] or '—'}")
            print(f"    {o['text'].strip()}")


if __name__ == "__main__":
    main()