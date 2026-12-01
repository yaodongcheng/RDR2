#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""把"逐函数命名"作者产出的 JSON 合并进 tools/rdr2_beat_names.json，并做回源校验。

作者输入（每个文件一个 beat 的多函数）：
{
  "beat": "beat_dead_john",
  "functions": [
    {
      "name": "func_4",
      "alias": "替换门旁的场景道具并开关声呐标记",
      "note": "……",
      "evidence_line": 1290,
      "params": [{"name": "uParam0", "alias": "任务记录", "note": "……", "line": 1291}],
      "temps":  [{"name": "iVar0",  "alias": "……", "note": "……", "line": 123}],
      "fields": [{"expr": "uParam0.f_161", "alias": "……", "note": "……", "line": 1291}]
    }
  ],
  "vars": [{"name": "iLocal_1011", "alias": "……", "note": "……", "line": 1302}]
}

校验（与 rdr2_var_audit.py --strict 同一口径，提前拦）：
  * 证据行必须在该函数/作用域内，原文逐字等于源码快照，且真含该符号；
  * 证据不能是声明行/函数签名行；
  * alias 不能是 待核_/待定函数_/临时值_，不能含代码符号；
  * note 不能含 待核/尚未确认/未证实/仍须核清/无调用点 等欠账词；
  * 符号必须真实存在于审计库存（防幽灵项）。

用法：
    python -X utf8 tools/rdr2_names_merge.py --input _scratch/names_025/out/chunk_000.json --dry-run
    python -X utf8 tools/rdr2_names_merge.py --input ... --apply
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sys
from datetime import datetime
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
ROOT = Path(os.environ.get("RDR2_ROOT") or r"D:/BrainMaker/大镖客2解包分析")
NAMES = TOOLS / "rdr2_beat_names.json"
sys.path.insert(0, str(TOOLS))

import rdr2_var_audit as VA  # noqa: E402

FAKE_ALIAS = re.compile(r"^(待核_|待定函数_|临时值_|临时整数_|未命名)")
CODE_IN_ALIAS = re.compile(r"[iufbsv](?:Local|Param|Var|ScriptParam)_?\d+|func_\d+|sLocal_|Global_\d+|->|::")
BAD_NOTE = re.compile(r"待核|尚未(?:确认|核实|证实)|未证实|仍须.*(?:核清|回溯)|仍需.*(?:核清|回溯)|无调用点|"
                      r"^(?:未核|推断|系统声明|函数参数|编译器临时变量)")
GENERIC_ALIAS = {
    "参数", "变量", "数据", "状态", "标志", "计数", "结构", "数组", "临时值", "函数参数",
    "事件参数包", "演出数据", "加载状态", "事件数据", "任务结构", "配置", "设置", "处理",
}
BANNED_NOTE_TERMS = ("置位", "判标志", "句柄", "参数", "原语", "标志位", "位标志", "赋值", "调用",
                     "数组", "循环", "指针", "枚举", "结构体", "构造函数", "投射", "偏移",
                     "返回值", "这一项", "这个临时值", "开关/分支标志", "NPC", "::", "joaat(",
                     "_0x", "bit", "flag", "iVar", "uLocal", "sLocal", "fLocal", "iLocal_",
                     "func_", "return", "switch", "case ", "break", "if (", "else")


def fail(msg: str) -> None:
    raise SystemExit("[merge] " + msg)


def load_json(p: Path) -> dict:
    try:
        return json.loads(p.read_text(encoding="utf-8-sig"))
    except Exception as exc:
        fail(f"无法解析 {p}: {exc}")


def alias_ok(alias: str, orig: str, kind: str) -> str:
    alias = (alias or "").strip()
    if not alias:
        return "空别名"
    if alias == orig:
        return "别名等于原名"
    if FAKE_ALIAS.search(alias):
        return "占位别名"
    if alias in GENERIC_ALIAS:
        return "容器名/泛名"
    if CODE_IN_ALIAS.search(alias):
        return "别名里含代码符号"
    if len(alias) < 2 or len(alias) > 28:
        return "别名长度不在 2–28"
    return ""


def note_ok(note: str) -> str:
    note = (note or "").strip()
    if len(note) < 10:
        return "说明过短（<10 字）"
    if len(note) > 240:
        return "说明过长（>240 字）"
    if BAD_NOTE.search(note):
        return "说明含欠账词/审稿腔"
    hits = [t for t in BANNED_NOTE_TERMS if t in note]
    if hits:
        return "说明含代码术语：" + ",".join(hits[:4])
    return ""


def func_span(data: dict, ranges: list, name: str):
    hits = [(a, b) for a, b, n in ranges if n == name]
    return hits[0] if len(hits) == 1 else None


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True)
    ap.add_argument("--apply", action="store_true", help="真正写入命名真身（默认只校验）")
    ap.add_argument("--force", action="store_true", help="覆盖已有非占位别名")
    a = ap.parse_args(argv)

    payload = load_json(Path(a.input))
    beat = payload.get("beat")
    if not beat:
        fail("输入缺少 beat")
    names = load_json(NAMES)
    core = names.setdefault(beat, {})
    data, rows = VA.audit(beat, names)
    ranges = VA.func_ranges(data)
    inventory = {(r[1], r[2], r[3]): r for r in rows}
    source = data["rows"]
    src_notes = core.get("notes") or {}

    problems: list[str] = []
    added = {"func": 0, "param": 0, "temp": 0, "field": 0, "var": 0}
    skipped = 0

    def evidence_line(kind: str, scope: str, orig: str, ln, span) -> str:
        if not isinstance(ln, int) or isinstance(ln, bool):
            return "证据行缺失/不是整数"
        if kind == "func" and isinstance(ln, int) and 1 <= ln <= len(source):
            code0 = source[ln - 1]
            inside = bool(span) and span[0] <= ln <= span[1]
            if not inside and re.search(r"\b" + re.escape(orig) + r"\s*\(",
                                        VA.mask_non_code(code0)):
                return ""
        if not span or not (span[0] <= ln <= span[1]):
            return f"证据 L{ln} 不在作用域 {span}"
        code = source[ln - 1]
        masked = VA.mask_non_code(code)
        if not masked.strip():
            return f"L{ln} 是空行/纯注释"
        if re.match(r"^\s*(?:void|bool|int|var|float|Vector3|char|struct\s*<\s*\d+\s*>)\b[^;{}]*\b(?:func_\d+|__SCRIPT)\s*\([^;{}]*\)\s*$", code.strip()):
            return f"L{ln} 只有函数签名"
        if kind == "func":
            return ""
        if kind == "field":
            norm = re.sub(r"\[[^\]]+\]", "[]", masked).replace("->", ".")
            return "" if re.search(r"(?<![\w.])" + re.escape(orig) + r"(?!\w)", norm) else f"L{ln} 不含 {orig}"
        if not re.search(r"\b" + re.escape(orig) + r"\b", masked):
            return f"L{ln} 不含 {orig}"
        if re.match(r"^\s*(?:int|float|bool|char\s*\*?|var|Vector3|struct<\d+>)\s+" + re.escape(orig) + r"\b(?:\s*\[[^\]]*\])?\s*(?:;|=)", masked):
            return f"L{ln} 只是声明/默认值"
        return ""

    def add_symbol(kind: str, scope: str, orig: str, alias: str, note: str, ln,
                   decl_only: bool = False, unused: bool = False) -> None:
        nonlocal skipped
        key = (kind, scope, orig)
        if key not in inventory:
            problems.append(f"{kind} {scope}::{orig} 不在源码库存（幽灵项）")
            return
        why = alias_ok(alias, orig, kind)
        if why:
            problems.append(f"{kind} {scope}::{orig} {why}: {alias!r}")
            return
        why = note_ok(note)
        if why:
            problems.append(f"{kind} {scope}::{orig} {why}")
            return
        current = inventory[key][4]
        if current and inventory[key][5] == "known" and not a.force:
            skipped += 1
            return
        span = func_span(data, ranges, scope) if kind in ("param", "temp", "field", "func") and scope not in ("script", "global") else (1, len(source))
        if kind == "func":
            span = func_span(data, ranges, scope)
        if decl_only:
            if kind != 'var':
                problems.append(f"仅声明证书只适用于变量：{scope}::{orig}")
                return
            masked_all = [VA.mask_non_code(x) for x in source]
            occ = sum(1 for x in masked_all if re.search(r'\b' + re.escape(orig) + r'\b', x))
            if occ != 1 or ln != inventory[key][6]:
                problems.append(f"仅声明证书要求全文只出现一次且正是声明行：{scope}::{orig}")
                return
            if not re.search(r'未使用|无引用|仅声明', note or ''):
                problems.append(f"仅声明槽只能登记“本版本未使用”：{scope}::{orig}")
                return
            core.setdefault('evidence', {})[f"{scope}::{orig}"] = [
                {'line': ln, 'text': source[ln - 1].strip(), 'kind': 'decl-only'}]
            core.setdefault('vars', {})[orig] = alias
            core.setdefault('notes', {})[orig] = note
            added['var'] += 1
            return
        if unused:
            if kind != 'param':
                problems.append(f"未用证书只适用于函数形参：{scope}::{orig}")
                return
            try:
                proof = VA.unused_parameter_proof(data, scope, orig)
            except ValueError as exc:
                problems.append(f"未用证书失败：{scope}::{orig}（{exc}）")
                return
            if not re.search(r'(?:未|无|零).*显式引用', note or ''):
                problems.append(f"未用证书的说明必须写“未显式引用”：{scope}::{orig}")
                return
            header = (data.get('funcs') or {}).get(scope)
            if not header:
                problems.append(f"未用证书找不到函数签名行：{scope}::{orig}")
                return
            entry = next((s for s in core.setdefault('scopes', [])
                          if s.get('from') == span[0] and s.get('to') == span[1]), None)
            if entry is None:
                entry = {'from': span[0], 'to': span[1], 'vars': {}, 'notes': {}}
                core['scopes'].append(entry)
            entry.setdefault('vars', {})[orig] = alias
            entry.setdefault('notes', {})[orig] = note
            core.setdefault('evidence', {})[f'{scope}::{orig}'] = [
                dict({'line': header, 'text': source[header - 1].strip(),
                      'function': scope, 'kind': 'unused-in-function'}, **proof)]
            added['param'] += 1
            return
        why = evidence_line(kind, scope, orig, ln, span)
        if why:
            problems.append(f"{kind} {scope}::{orig} 证据不合格：{why}")
            return
        text = source[ln - 1].strip()
        ev_key = f"{scope}::{orig}"
        core.setdefault("evidence", {})[ev_key] = [{"line": ln, "text": text, "function": scope}
                                                   if kind in ("param", "temp", "func") else
                                                   {"line": ln, "text": text}]
        if kind == "func":
            core.setdefault("funcs", {})[scope] = alias
            core.setdefault("func_notes", {})[scope] = note
        elif kind in ("param", "temp"):
            # 每个函数一条 scope，覆盖整个函数体；同名符号不同函数互不重叠。
            entry = next((s for s in core.setdefault("scopes", [])
                          if s.get("from") == span[0] and s.get("to") == span[1]), None)
            if entry is None:
                entry = {"from": span[0], "to": span[1], "vars": {}, "notes": {}}
                core["scopes"].append(entry)
            entry.setdefault("vars", {})[orig] = alias
            entry.setdefault("notes", {})[orig] = note
        elif kind == "field":
            core.setdefault("fields", {})[ev_key] = {"alias": alias, "note": note}
        elif kind == "var":
            core.setdefault("vars", {})[orig] = alias
            core.setdefault("notes", {})[orig] = note
            if not src_notes.get(orig):
                src_notes[orig] = note
        added[kind] += 1

    for f in payload.get("functions") or []:
        fname = f.get("name")
        span = func_span(data, ranges, fname)
        if not span:
            problems.append(f"函数 {fname} 不存在或边界不唯一")
            continue
        if fname in (data.get("funcs") or {}):
            add_symbol("func", fname, fname, f.get("alias"), f.get("note"), f.get("evidence_line"))
        allowed = {r[3] for r in rows if r[1] in ("param", "temp") and r[2] == fname}
        for section, kind in (("params", "param"), ("temps", "temp")):
            for item in f.get(section) or []:
                nm = item.get("name")
                if nm not in allowed:
                    problems.append(f"{kind} {fname}::{nm} 不在该函数的参数/临时量清单")
                    continue
                add_symbol(kind, fname, nm, item.get("alias"), item.get("note"), item.get("line"),
                           unused=bool(item.get("unused")))
        for item in f.get("fields") or []:
            expr = re.sub(r"\s+", "", item.get("expr") or "").replace("->", ".")
            # 字段作用域与审计一致：临时量/形参带出的字段归本函数，其余归 script/global。
            if re.match(r"[iufbsv](Var|Param)", expr):
                fscope = fname
            elif expr.startswith("Global_"):
                fscope = "global"
            else:
                fscope = "script"
            add_symbol("field", fscope, expr, item.get("alias"), item.get("note"), item.get("line"))

    for item in payload.get("vars") or []:
        nm = item.get("name")
        scope = "global" if str(nm).startswith("Global_") else "script"
        add_symbol("var", scope, nm, item.get("alias"), item.get("note"), item.get("line"),
                   decl_only=bool(item.get("decl_only")))

    print(f"[merge] beat={beat} input={a.input}")
    print("  added:", added, "skipped(existing known):", skipped, "problems:", len(problems))
    for p in problems[:40]:
        print("   -", p)
    if len(problems) > 40:
        print(f"   ... 还有 {len(problems) - 40} 条")
    if problems:
        print("[merge] FAIL：有未通过校验的条目，未写盘" if a.apply else "[merge] 校验 FAIL")
        return 1

    # 二次校验：直接跑 strict 口径，防止合并出结构问题
    bad = VA.strict_violations(beat, rows) + VA.evidence_violations(beat, data, rows, core) + \
        VA.scope_violations(core, data) + VA.inventory_violations(core, rows)
    if bad:
        print(f"[merge] strict 二次校验 FAIL：{len(bad)} 条")
        for b in bad[:20]:
            print("   -", b)
        if not a.apply:
            return 1
        print("[merge] 拒绝写盘")
        return 1

    if not a.apply:
        print("[merge] PASS（dry-run，未写盘）")
        return 0

    backup_dir = ROOT / "_scratch" / "names_backup"
    backup_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    shutil.copy2(NAMES, backup_dir / f"rdr2_beat_names_{stamp}.json")
    tmp = NAMES.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(names, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    os.replace(tmp, NAMES)
    print(f"[merge] PASS → 写入 {NAMES}（备份 {backup_dir.name}/rdr2_beat_names_{stamp}.json）")
    return 0


if __name__ == "__main__":
    main()