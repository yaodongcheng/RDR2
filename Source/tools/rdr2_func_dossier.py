#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""为"逐函数命名"生成可核对的源码档案（dossier），不改任何数据。

用途：050 / 025 全量符号定名（var/temp/param/func/field）时，把 33k 行源码
按函数切成小档案，供作者/子代理逐函数阅读并产出名字+证据行；证据行号最终由
`rdr2_names_merge.py` 回源校验，本工具只负责给足上下文。

用法：
    python -X utf8 tools/rdr2_func_dossier.py --beat beat_dead_john --out _scratch/names_025
    python -X utf8 tools/rdr2_func_dossier.py --beat beat_injured_rider --out _scratch/names_050 --max-lines 700
    python -X utf8 tools/rdr2_func_dossier.py --beat beat_dead_john --out ... --only func_4,func_5

输出：
    <out>/chunk_000.json ...   每块 <= --max-lines 行源码，含函数全文/调用/字段/状态写入
    <out>/index.json           块清单 + 每个函数的结构摘要（不含全文）

口径：
  * 函数边界独立从源码重扫（与 rdr2_var_audit.py 同一正则），不信生成索引；
  * 状态写入用词法扫描，只作"候选证据"，不做语义结论；
  * reader 现有的自动注释只作 machine_hint，作者不得直接抄。
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
ROOT = Path(os.environ.get("RDR2_ROOT") or r"D:/BrainMaker/大镖客2解包分析")
sys.path.insert(0, str(TOOLS))

import rdr2_var_audit as VA  # noqa: E402

FUNC_RX = re.compile(r"^\s*(?:[\w<>*]+\s+)+(func_\d+|__SCRIPT)\s*\([^;]*\)\s*$")
NATIVE_RX = re.compile(r"\b([A-Z][A-Z0-9_]*)::([A-Za-z_]\w*)\s*\(")
LOCAL_CALL_RX = re.compile(r"\b(func_\d+)\s*\(")
STRING_RX = re.compile(r'"((?:\\.|[^"\\])*)"')
DECL_RX = re.compile(r"\b(iLocal_\d+|Global_\w+|[iufbsv]Var\d+|sLocal_\d+|uLocal_\d+|fLocal_\d+|iLocal_\d+)"
                     r"(?:\s*\[[^\]]*\])?\s*(?:=|;)")
TEMP_DECL_RX = re.compile(r"\b(?:int|float|bool|char\s*\*?|Vector3|var|struct<\d+>)\s+([iufbsv]Var\d+)\b")
PARAM_RX = re.compile(r"(?:^|,)\s*(?:const\s+)?(?:int|float|bool|char|var|Vector3|struct<\d+>)\s*"
                      r"(?:\*+\s*)?\b([iufbsv]Param\d+)\b")
FIELD_RX = re.compile(r"\b((?:[iufbsv](?:Local_|Var|Param|ScriptParam_)\d+|Global_\d+)"
                      r"(?:\[[^\]\n]+\])?(?:(?:\.|->)f_\d+(?:\[[^\]\n]+\])?)+)")
STATE_WRITE_RX = re.compile(r"^\s*(?:[iufbsv]Local_\d+|Global_\w+|[iufbsv]Var\d+|sLocal_\d+"
                            r"(?:\s*\[[^\]]*\])?(?:(?:\.|->)f_\d+)?)\s*(?:=(?!=)|\+\+|--|[-+*/]?=)")


def read_source(beat: str) -> tuple[str, list[str]]:
    return VA.source_rows(beat)


def reader_notes(beat: str) -> dict[int, str]:
    p = ROOT / "export" / "script_viewer" / "data" / (beat + ".js")
    if not p.exists():
        return {}
    text = p.read_text(encoding="utf-8")
    data = json.JSONDecoder().raw_decode(text[text.index("=") + 1:])[0]
    out = {}
    for k, v in (data.get("notes") or {}).items():
        try:
            out[int(k)] = v[1] if isinstance(v, (list, tuple)) and len(v) > 1 else str(v)
        except Exception:
            continue
    return out


def balanced_call(lines: list[str], ln: int, col: int, limit: int = 6) -> str:
    """从 (ln, col) 起截取一段调用文本，最多 limit 行；不保证括号闭合时原样截断。"""
    buf = []
    depth = 0
    for i in range(ln - 1, min(len(lines), ln - 1 + limit)):
        seg = lines[i][col:] if i == ln - 1 else lines[i]
        buf.append(seg.strip())
        depth += seg.count("(") - seg.count(")")
        col = 0
        if depth <= 0:
            break
    return " ".join(x for x in buf if x)[:400]


def signature_params(lines: list[str], start: int) -> list[str]:
    header = lines[start - 1]
    if "(" not in header or ")" not in header:
        return []
    args = header[header.index("(") + 1:header.rindex(")")]
    out = []
    for m in PARAM_RX.finditer(args):
        out.append(m.group(1))
    if not out:  # 无类型名前缀的少见签名
        for part in args.split(","):
            part = part.strip().lstrip("*").strip()
            if re.fullmatch(r"[iufbsv]Param\d+", part):
                out.append(part)
    return out


def collect_function(name: str, start: int, end: int, lines: list[str], notes: dict[int, str]) -> dict:
    body = []
    natives, calls, strings, writes = [], [], [], []
    fields, temps = {}, {}
    for ln in range(start, end + 1):
        code = lines[ln - 1]
        masked = VA.mask_non_code(code)
        if start < ln and not re.match(r"^\s*\}", code):
            body.append([ln, code.rstrip()])
        for m in NATIVE_RX.finditer(masked):
            natives.append({"line": ln, "ns": m.group(1), "name": m.group(2),
                            "call": balanced_call(lines, ln, m.start())})
        for m in LOCAL_CALL_RX.finditer(masked):
            if m.group(1) != name:
                calls.append({"line": ln, "callee": m.group(1),
                              "call": balanced_call(lines, ln, m.start())})
        for m in STRING_RX.finditer(code):
            s = m.group(1)
            if len(s) >= 2 and not re.fullmatch(r"[\d\.\s,{}/*-]+", s):
                strings.append({"line": ln, "text": s})
        for m in FIELD_RX.finditer(masked):
            expr = re.sub(r"\[[^\]]+\]", "[]", m.group()).replace("->", ".")
            rec = fields.setdefault(expr, {"expr": expr, "lines": []})
            rec["lines"].append(ln)
        if STATE_WRITE_RX.match(masked):
            writes.append({"line": ln, "code": code.strip()[:160]})
        for m in TEMP_DECL_RX.finditer(masked):
            temps.setdefault(m.group(1), m.start())
    # 大函数：全文太长时保留头尾 + 所有结构行，并显式标注被省略区间。
    full = len(body)
    if full > 500:
        keep_lns = {ln for ln, _ in body[:140]} | {ln for ln, _ in body[-60:]}
        for item in natives + calls + strings + writes:
            keep_lns.add(item["line"])
        for ln in range(start, end + 1):
            if re.match(r"^\s*(case\b|default\s*:|switch\s*\(|break;|\})", lines[ln - 1]):
                keep_lns.add(ln)
        body = [[ln, txt] for ln, txt in body if ln in keep_lns]
        omitted = full - len(body)
    else:
        omitted = 0
    return {
        "name": name, "start": start, "end": end, "size": end - start + 1,
        "signature": lines[start - 1].strip(),
        "params": [{"name": p} for p in signature_params(lines, start)],
        "temps": [{"name": k, "decl_line": start} for k in sorted(temps)],
        "fields": list(fields.values()),
        "natives": natives,
        "calls": calls,
        "strings": strings,
        "writes": writes,
        "body": body,
        "omitted_body_lines": omitted,
        "reader_hints": {str(ln): notes[ln] for ln in range(start, end + 1) if notes.get(ln)},
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--beat", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--max-lines", type=int, default=600, help="每块源码行预算（含全文，不含 JSON 包装）")
    ap.add_argument("--only", help="只导出这些函数（逗号分隔），用于试点")
    a = ap.parse_args(argv)

    path, lines = read_source(a.beat)
    data = {"rows": lines}
    ranges = [(s, e, n) for s, e, n in VA.func_ranges(data) if n not in ("script", "main")]
    if a.only:
        want = [x.strip() for x in a.only.split(",") if x.strip()]
        ranges = [r for r in ranges if r[2] in want]
        missing = sorted(set(want) - {r[2] for r in ranges})
        if missing:
            print("missing functions:", missing)
    notes = reader_notes(a.beat)
    out_dir = Path(a.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    funcs = []
    for s, e, n in ranges:
        funcs.append(collect_function(n, s, e, lines, notes))

    # 按源码行预算分块，块内函数不跨行
    chunks, cur, cur_lines = [], [], 0
    for f in funcs:
        if cur and cur_lines + f["size"] > a.max_lines:
            chunks.append(cur)
            cur, cur_lines = [], 0
        cur.append(f)
        cur_lines += f["size"]
    if cur:
        chunks.append(cur)

    index = {"beat": a.beat, "source": path, "source_lines": len(lines),
             "functions": len(funcs), "chunks": []}
    for i, chunk in enumerate(chunks):
        name = "chunk_%03d.json" % i
        payload = {"beat": a.beat, "source": path, "chunk": name, "functions": chunk}
        (out_dir / name).write_text(json.dumps(payload, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
        index["chunks"].append({"file": name, "functions": [f["name"] for f in chunk],
                                "lines": sum(f["size"] for f in chunk),
                                "range": [chunk[0]["start"], chunk[-1]["end"]]})
    (out_dir / "index.json").write_text(json.dumps(index, ensure_ascii=False, indent=1) + "\n",
                                        encoding="utf-8", newline="\n")

    print("beat=%s source=%s" % (a.beat, path))
    print("functions=%d chunks=%d out=%s" % (len(funcs), len(chunks), out_dir))
    print("symbol_slots: funcs=%d params=%d temps=%d fields=%d" % (
        len(funcs), sum(len(f["params"]) for f in funcs),
        sum(len(f["temps"]) for f in funcs), sum(len(f["fields"]) for f in funcs)))
    return 0


if __name__ == "__main__":
    sys.exit(main())