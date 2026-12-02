#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""通用多状态机 builder：不需要每事件手写 seed 模块（025/050 那种）。

P1 目标：把 116 个事件里的事件局部状态机（switch(iLocal_*)）全部落成
rdr2-state-graph-multism/v1 JSON——机、状态、边、跨机写入、外部端口，
外加 meta.intro（玩法介绍）与 meta.forks（主要流程分叉）。

边界（必须知道）：
  * 文案是自动生成的（semantic_status=auto_unreviewed），只保证「每句话都有源码行号」，
    不保证演出语义；P3 再逐事件精修成 025/050 那种人工文案。
  * 只提升事件局部 lvalue 的 switch；参数/全局/读选择器留在 Ledger 清单里，不冒充玩法机。
  * 跨机边只取「写另一个事件局部状态变量」；调用关系（cross call）暂不生成。

用法：
    python -X utf8 tools/rdr2_state_graph_generic.py --beat beat_washed_ashore
    python -X utf8 tools/rdr2_state_graph_generic.py --all
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from rdr2_state_graph_source import Ledger            # noqa: E402
from rdr2_state_graph_multism import validate         # noqa: E402
import rdr2_beat_funcs as beat_funcs                  # noqa: E402
from rdr2_event_names import EVENTS                   # noqa: E402

ROOT = Path(os.environ.get("RDR2_ROOT") or r"D:/BrainMaker/大镖客2解包分析")
SRC = ROOT / "大镖客2随机事件分析" / "01_原材料" / "01_游戏脚本"
OUT = ROOT / "export" / "story" / "auto"

VERB = [(re.compile(rx), phrase) for rx, phrase in beat_funcs.VERB]
NATIVE = re.compile(r'\b([A-Z][A-Z0-9_]{2,})::([A-Za-z_][A-Za-z0-9_]*)\s*\(')
SUBCALL = re.compile(r'\b(func_\d+)\s*\(')
NOISE = re.compile(r"原样返回|算一个数值|等一帧|设置一段计时?$|把这一段的状态数值")
PREF = re.compile(r"演出|动画|播放|生成|传送|绑|台词|对话|对白|开门|给|拿|打|杀|搜刮|钱|荣誉|结果|阶段|标记|任务|载入|加载|创建|删除|清|放开|收尾")
COLOR = "#4d9fd0"


def verb_of(name: str) -> str:
    for rx, phrase in VERB:
        if rx.search(name):
            return phrase
    return ""


def trunc(s: str, n: int) -> str:
    s = re.sub(r"\s+", " ", s).strip()
    return s if len(s) <= n else s[: n - 1] + "…"


def note_score(t: str) -> int:
    """给一条行注释打分：越像“这一步做了什么”，分越高。"""
    if re.search(r"演出|动画|播放|生成|传送|绑|台词|对白", t):
        return 3
    if re.search(r"开门|给|拿|杀|搜刮|钱|荣誉|结果|任务|载入|加载|创建|删除|收尾|放开", t):
        return 2
    return 1


def case_copy(lines, case_line, next_case_line, notes=None):
    """从 case 到下一个 case 之间的行里提炼一句动作 + 最多 3 条明细。

    优先用阅读器 data/<beat>.js 的逐行中文注释（同一套源码行号），
    没有再退回 native 动词表。
    """
    notes = notes or {}
    end = next_case_line if next_case_line else len(lines) + 1
    title, best_score, details, picked = "", 0, [], []
    for ln in range(case_line + 1, min(end, len(lines) + 1)):
        n = notes.get(ln)
        if n and len(n) > 1:
            txt = re.sub(r"^系统", "", n[1]).strip()
            txt = re.sub(r"^(阶段|状态|表项)\s*\d+\s*[：:]\s*", "", txt).strip()
            if not txt or NOISE.search(txt) or txt.startswith("按这一步的条件选分支"):
                continue
            if txt not in picked and len(details) < 2:
                picked.append(txt)
                details.append(trunc(f"L{ln} {txt}", 30))
            sc = note_score(txt)
            if sc > best_score:
                title, best_score = txt, sc
    if not title and picked:
        title = picked[0]
    if not title:
        verbs, seen = [], set()
        for ln in range(case_line, min(end, len(lines) + 1)):
            text = lines[ln - 1]
            for m in NATIVE.finditer(text):
                ph = verb_of(f"{m.group(1)}::{m.group(2)}")
                if ph and ph not in seen:
                    seen.add(ph); verbs.append(ph); details.append(trunc(f"L{ln} {ph}", 30))
            for m in SUBCALL.finditer(text):
                ph = f"调用 {m.group(1)}"
                if ph not in seen:
                    seen.add(ph); verbs.append(ph); details.append(trunc(f"L{ln} {ph}", 30))
            if len(verbs) >= 3:
                break
        title = verbs[0] if verbs else ""
    if not title:
        title = "按条件分支"
    return trunc(title, 22), details[:2]


def load_notes(beat: str):
    """阅读器的逐行中文注释：{行号: (类型, 文本)}。缺失就返回空表。"""
    p = ROOT / "export" / "script_viewer" / "data" / f"{beat}.js"
    if not p.exists():
        return {}
    try:
        txt = p.read_text(encoding="utf-8")
        d = json.loads(txt[txt.index("{"):txt.rindex("}") + 1])
        return {int(k): v for k, v in (d.get("notes") or {}).items()}
    except Exception:  # noqa: BLE001
        return {}


def node_id(to: str) -> str:
    return to if re.fullmatch(r"-?\d+", str(to)) else "DYNAMIC"


def enclosing_conditions(ledger, write):
    """写语句被哪些 if 块包着（外层→内层）。用于 if 链推进 / 跨变量驱动。"""
    f = next((x for x in ledger.functions if x["name"] == write.get("function")), None)
    if not f or write.get("offset") is None:
        return []
    start, end = f["body"], write["offset"]
    if not start or start >= end:
        return []
    conds = []
    for m in re.finditer(r"\bif\s*\(", ledger.code[start:end]):
        op = start + m.end() - 1
        cp = ledger.parens.get(op)
        if cp is None or cp >= end:
            continue
        b = cp + 1
        while b < end and ledger.code[b].isspace():
            b += 1
        if ledger.code[b:b + 1] != "{":
            continue
        be = ledger.braces.get(b)
        if be is not None and b < end < be:
            conds.append(ledger.text[op + 1:cp])
    return conds


def pointer_call_lines(ledger, var):
    """变量按地址传给 helper 时，只收**真正写这个变量**的调用点，并把 callee 的写点带上。

    `func_9(&sLocal_14, &sLocal_399, ...)` 里 `*iParam1 = 8;`（L640）才是写点，
    调用点 L363 只算入口。只读传入的 helper（如只 `switch (*iParam1)`）不计入写证据。
    """
    out = []
    base = var.split(".f_")[0]
    for call in ledger.calls:
        op = ledger.code.find("(", call["pos"])
        cp = ledger.parens.get(op)
        if cp is None:
            continue
        args = ledger.code[op + 1:cp]
        if not re.search(r"&\s*" + re.escape(base) + r"\b", args):
            continue
        callee = next((f for f in ledger.functions if f["name"] == call["function"]), None)
        if not callee:
            continue
        # 实参里 &base 是第几个（0-based）
        parts, begin, depth = [], 0, 0
        for i, ch in enumerate(args):
            if ch in "([":
                depth += 1
            elif ch in ")]":
                depth -= 1
            elif ch == "," and depth == 0:
                parts.append(args[begin:i]); begin = i + 1
        parts.append(args[begin:])
        idx = next((k for k, a in enumerate(parts)
                    if re.fullmatch(r"\s*&\s*" + re.escape(base) + r"\s*", a)), None)
        if idx is None:
            continue
        sig = ledger.code[callee["start"]:callee["body"]]
        params = re.findall(r"\b(?:int|var|bool|float|Vector3|char|struct\s*<\s*\d+\s*>)\s*(?:\*\s*)?([iubfv]Param\d+)", sig)
        if idx >= len(params):
            continue
        pname = params[idx]
        body = ledger.code[callee["body"]:callee["end"] + 1]
        writes = []
        for m in re.finditer(r"\*\s*" + re.escape(pname) + r"\s*=\s*(-?\d+)\s*;", body):
            writes.append((ledger.line(callee["body"] + m.start()), m.group(1)))
        if writes:
            out.append(f"L{call['line']} {call['function']}(…&{base}…) → " +
                       " / ".join(f"L{ln} *{pname}={val}" for ln, val in writes[:3]))
    return out[:4]


def infer_from_state(ledger, write, var):
    """写在 if 链里而不是 switch case 里时，从包围的 `if (var == N)` 反推起始状态。"""
    for cond in reversed(enclosing_conditions(ledger, write)):
        m = (re.search(re.escape(var) + r"\s*==\s*(-?\d+)", cond)
             or re.search(r"(-?\d+)\s*==\s*" + re.escape(var), cond))
        if m:
            return m.group(1)
    return None


def infer_driver(ledger, write, var, var_ids):
    """写 A 的条件判的是另一个状态机 B：返回 (B 的状态, B 的变量)。"""
    for cond in reversed(enclosing_conditions(ledger, write)):
        for m in re.finditer(r"([isubfv]Local_\d+(?:\.f_\d+)*)\s*==\s*(-?\d+)", cond):
            if m.group(1) != var and m.group(1) in var_ids:
                return m.group(2), m.group(1)
    return None


def build_graph(beat: str, no: int, cn: str, path: Path):
    text = path.read_text(encoding="utf-8")
    lines = text.split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    ledger = Ledger(text)
    notes = load_notes(beat)

    # 参数式写入内联。Ledger 只能记到函数里的 iParam0/iParam1，事件局部变量收不到写入，
    # 整台机就只剩一个 DYNAMIC 目标、状态之间 0 条迁移。识别的三种纯 setter：
    #   ① `void f(int iParam0){ iLocal_X = iParam0; ... }`                → f(7)
    #   ② `void f(int iParam0,int iParam1){ *iParam0 = iParam1; ... }`    → f(&iLocal_X, 7)
    #   ③ `void f(var uParam0,int iParam1){ uParam0->f_390 = iParam1; }`  → f(&sLocal_14, 7)
    # 赋值点必须在函数体第一层（深度 1），嵌在 if 里的不算无条件写。
    def depth_at(s, idx):
        return s[:idx].count("{") - s[:idx].count("}")

    setters = {}   # fname -> ("direct", var) | ("ptr", None) | ("field", fnum)
    for f in ledger.functions:
        body = ledger.code[f["body"]:f["end"] + 1]
        m = re.search(r"([isubfv]Local_\d+(?:\.f_\d+)*)\s*=\s*iParam0\s*;", body)
        if m and depth_at(body, m.start()) == 1:
            setters[f["name"]] = ("direct", m.group(1))
            continue
        m = re.search(r"\*\s*iParam0\s*=\s*iParam1\s*;", body)
        if m and depth_at(body, m.start()) == 1:
            setters[f["name"]] = ("ptr", None)
            continue
        m = re.search(r"\buParam0\s*->\s*f_(\d+)\s*=\s*iParam1\s*;", body)
        if m and depth_at(body, m.start()) == 1:
            setters[f["name"]] = ("field", m.group(1))

    synthetic = []
    if setters:
        for call in ledger.calls:
            fname = call["function"]
            kind = setters.get(fname)
            if not kind:
                continue
            op = ledger.code.find("(", call["pos"])
            cp = ledger.parens.get(op)
            if cp is None:
                continue
            argtext = ledger.code[op + 1:cp]
            var = to = None
            if kind[0] == "direct":
                var = kind[1]
                to = argtext.strip()
            else:
                m = re.match(r"\s*&\s*([isubfv]Local_\d+(?:\.f_\d+)*)\s*,\s*(.+)$", argtext, re.S)
                if m:
                    base, value = m.group(1), m.group(2).strip()
                    cand = base if kind[0] == "ptr" else f"{base}.f_{kind[1]}"
                    if cand in ledger.variables:
                        var, to = cand, value
            if not var or not to:
                continue
            ctxs_all = ledger.contexts(call["pos"])
            ctxs = [c for c in ctxs_all if c["var"] == var]
            case = ctxs[-1]["case"] if ctxs else None
            literal = bool(re.fullmatch(r"-?\d+", to))
            synthetic.append({"id": f"{var}@{call['pos']}/setter", "var": var,
                              "line": call["line"], "offset": call["pos"], "op": "setter_call",
                              "expression": to, "to": to if literal else "DYNAMIC",
                              "case": case, "contexts": ctxs_all, "function": ledger.function(call["pos"]),
                              "initialization": False,
                              "target_status": "literal" if literal else "symbolic_expression",
                              "source_case_status": ledger.case_grade(call["pos"]) if hasattr(ledger, "case_grade") else "",
                              "text": f"{fname}(...{to}); // 经 setter 写 {var}"})
    # setter 函数体里的赋值是定义点，不是运行时写入：丢掉，只保留调用点
    all_writes = [w for w in ledger.writes
                  if not (w["function"] in setters and not w.get("initialization"))] + synthetic
    # 只提升「真的会迁移」的状态机：只有声明初值、或只被赋一个未知表达式（func_16(...)）的
    # 变量是读选择器/外部拍板，不该冒充玩法机（否则图上只剩一排孤立状态）。
    # 不丢机：读选择器/外部驱动的机保留在库存里（curated 文案可能已经写了它），
    # 只在机器层面标 selector + 待核，交给闸门如实报缺口。
    variables = list(ledger.variables)
    if not variables:
        return None, ["no event-local switch variable"]
    first = lambda v: min(s["line"] for s in ledger.switches if s["var"] == v)  # noqa: E731
    order = sorted(variables, key=first)
    var_ids = {v: f"M{i+1}" for i, v in enumerate(order)}

    def func_span(name):
        f = next((x for x in ledger.functions if x["name"] == name), None)
        return ledger.line(f["end"]) - f["line"] if f else 0

    # 主事件机 = switch 所在函数体最大的一台（025 里是 func_66，不是对话派发机）
    def machine_weight(v):
        fns = {s["function"] for s in ledger.switches if s["var"] == v}
        return (max((func_span(f) for f in fns), default=0),
                sum(len(s["cases"]) for s in ledger.switches if s["var"] == v))
    primary = max(order, key=machine_weight)

    machines, crosses, machine_debt = [], [], {}
    serial = 0

    def next_sid():
        nonlocal serial
        serial += 1
        return f"S{serial}"

    for v in order:
        mid = var_ids[v]
        sws = [s for s in ledger.switches if s["var"] == v]
        fns = sorted({s["function"] for s in sws})
        # 本机状态值（数值 case 去重）
        values, case_first_line, case_sites = [], {}, []
        for sw in sws:
            cases = []
            for c in sw["cases"]:
                if c["value"] == "default":
                    continue
                cases.append(c)
                if c["value"] not in case_first_line:
                    case_first_line[c["value"]] = c["line"]
                    values.append(c["value"])
            case_sites.append({"switch_line": sw["line"], "function": sw["function"], "cases": cases,
                               "non_numeric_cases": sw["non_numeric_cases"]})
        writes = [w for w in all_writes if w["var"] == v]
        values.sort(key=lambda x: int(x))
        if not values:
            continue
        case_ids = set(values)
        # 源码里只写、没有对应 case 的目标值：合并成一个 OTHER 节点，不逐个画成假状态。
        extra_vals = sorted({str(w["to"]) for w in writes
                             if re.fullmatch(r"-?\d+", str(w["to"]))} - case_ids, key=int)

        nodes, edges = [], []
        # 状态节点
        for val in values:
            cl = case_first_line[val]
            # 同一 switch 内下一个 case 的行号；跨 switch 时用最近的下一个 case
            nxt = None
            for sw in sws:
                for i, c in enumerate(sw["cases"]):
                    if c["line"] == cl and i + 1 < len(sw["cases"]):
                        nxt = sw["cases"][i + 1]["line"]
                        break
                if nxt:
                    break
            title, details = case_copy(lines, cl, nxt, notes)
            nodes.append({"id": val, "source": f"case {val} L{cl}", "kind": "state", "terminal": False,
                          "title": f"{val} {title}", "details": details, "case_lines": [cl],
                          "semantic_status": "auto_unreviewed"})
        if extra_vals:
            nodes.append({"id": "OTHER", "title": "无 case 的写入目标", "kind": "external", "source": "",
                          "details": [f"源码只写不切换的值：{'/'.join(extra_vals[:8])}"],
                          "terminal": False})

        init = next((w for w in writes if w.get("initialization")), None)
        if init is not None:
            nodes.append({"id": "INIT", "title": f"INIT 声明初值 {init['to']}", "kind": "external",
                          "source": f"L{init['line']}",
                          "details": [f"L{init['line']} 声明处写 {init['to']}"],
                          "terminal": False, "hidden": True})

        # 写入边：机内 case → 目标；外部/无条件 → EXT
        ext_used = False

        def target_of(raw):
            raw = str(raw)
            if re.fullmatch(r"-?\d+", raw):
                return raw if raw in case_ids else "OTHER"
            return "DYNAMIC"

        for w in writes:
            to = target_of(w["to"])
            if to == "DYNAMIC" and not any(n["id"] == "DYNAMIC" for n in nodes):
                nodes.append({"id": "DYNAMIC", "title": "动态目标（表达式）", "kind": "state",
                              "source": "", "details": ["源码目标不是字面量；不伪造数值"],
                              "terminal": False, "semantic_status": "auto_unreviewed"})
            if w.get("initialization"):
                edges.append({"id": next_sid(), "from": "INIT", "to": to, "source": f"L{w['line']}",
                              "kind": "initialization", "style": "write", "label": "系统设置初值",
                              "condition": w["text"], "write_ids": [w["id"]],
                              "source_case_status": w.get("source_case_status", ""),
                              "target_status": w.get("target_status", "")})
                continue
            src = None
            for c in w.get("contexts") or []:
                if c["var"] == v:
                    src = c["case"]
            if src is None or src not in {n["id"] for n in nodes}:
                # if 链推进（不在 switch case 里）：用包围的 if (var == N) 反推起始状态
                fr = infer_from_state(ledger, w, v)
                if fr is not None and fr in {n["id"] for n in nodes}:
                    src = fr
                else:
                    src = "EXT"; ext_used = True
            edges.append({"id": next_sid(), "from": src, "to": to, "source": f"L{w['line']}",
                          "kind": "write", "style": "solid", "label": f"改为 {to}",
                          "condition": w["text"], "write_ids": [w["id"]],
                          "source_case_status": w.get("source_case_status", ""),
                          "target_status": w.get("target_status", "")})
            # 写本机、条件判的是另一台机：补一条跨机边（B 的状态 N → 本机目标）
            drv = infer_driver(ledger, w, v, var_ids)
            if drv:
                dstate, dvar = drv
                crosses.append({"id": f"C{len(crosses)+1}",
                                "from": {"machine": var_ids[dvar], "node": dstate},
                                "to": {"machine": mid, "node": to},
                                "source": f"L{w['line']}", "kind": "write", "style": "write",
                                "label": f"按 {var_ids[dvar]}.{dstate} 改 {to}",
                                "condition": w["text"], "write_ids": [w["id"]],
                                "source_case_status": w.get("source_case_status", ""),
                                "target_status": w.get("target_status", ""),
                                "inferred": True})
        # 计数器机：只有 iLocal_X++ 时补 0→1→2… 的推断状态链（025 的 chain_rules 同口径）
        inc = next((w for w in writes
                    if re.fullmatch(r"[isubfv]Local_\d+(?:\.f_\d+)*\s*\+\+", str(w.get("expression", "")).strip())), None)
        has_ss = any(str(e["from"]).isdigit() and str(e["to"]).isdigit() for e in edges)
        if inc is not None and not has_ss and len(values) >= 2:
            for a, b in zip(values, values[1:]):
                edges.append({"id": next_sid(), "from": a, "to": b, "source": f"L{inc['line']}",
                              "kind": "chain", "style": "dashed", "label": f"自增到 {b}（推断）",
                              "condition": inc["text"], "write_ids": [inc["id"]],
                              "source_case_status": inc.get("source_case_status", ""),
                              "target_status": "inferred_chain", "inferred": True})
        if ext_used:
            nodes.append({"id": "EXT", "title": "外部写入端口", "kind": "external", "source": "",
                          "details": ["其他函数直接写本机状态；不是剧情步骤"],
                          "terminal": False})
        # return true 的返回点在 P1 里不单独建节点（P3 再按 025/050 的 RETURN_TRUE 口径补）。
        # 去掉没有任何边的 DYNAMIC（避免孤立框）；INIT 保留。
        used = {e["to"] for e in edges} | {e["from"] for e in edges}
        # 数值 case 节点全部保留（状态库存要完整，孤立状态也是源码证据）；只丢没被引用的 DYNAMIC/OTHER/EXT
        nodes = [n for n in nodes if n["id"] not in ("DYNAMIC", "OTHER", "EXT") or n["id"] in used]

        # 跨机：写别的机器的状态变量
        for w in ledger.writes:
            if w["var"] == v or w["var"] not in var_ids:
                continue
            for c in w.get("contexts") or []:
                if c["var"] == v:
                    crosses.append({"id": f"C{len(crosses)+1}",
                                    "from": {"machine": mid, "node": c["case"]},
                                    "to": {"machine": var_ids[w["var"]],
                                           "node": str(w["to"]) if re.fullmatch(r"-?\d+", str(w["to"])) else "DYNAMIC"},
                                    "source": f"L{w['line']}", "kind": "write", "style": "write",
                                    "label": f"写 {var_ids[w['var']]}.{w['to']}",
                                    "condition": w["text"], "write_ids": [w["id"]],
                                    "source_case_status": w.get("source_case_status", ""),
                                    "target_status": w.get("target_status", "")})
                    break

        # 孤立状态诚实标注：本段没有解析到任何写入（常见于参数式间接写，setter 未识别时）
        deg = {}
        for e in edges:
            deg[e["from"]] = deg.get(e["from"], 0) + 1
            deg[e["to"]] = deg.get(e["to"], 0) + 1
        for n in nodes:
            if str(n["id"]).isdigit() and deg.get(n["id"], 0) == 0:
                ds = list(n.get("details") or [])
                note = "待核：本段没有解析到写入（可能是参数式间接写）"
                n["details"] = [ds[0], note] if len(ds) >= 2 else ds + [note]

        machines.append({
            "id": mid, "var": v, "name": f"{'主事件' if v == primary else '步骤'}机 {v}",
            "role": "outer" if v == primary else "inner", "parent": None, "entry": values[0] if values else "0",
            "color": COLOR, "cases": "/".join(values), "default_lines": [],
            "case_sites": case_sites, "alias_case_sites": [], "nodes": nodes, "edges": edges,
            "contains": [], "semantic_class": "auto_extracted", "parent_state": None,
            "init_note": f"{v} 的声明初值是 {init['to']}" if init else f"{v} 没有声明初值",
            "machine_note": f"{v}：{len(values)} 段、{len(writes)} 个写入；由 {', '.join(fns)} 推进。",
        })
        ev = [f"L{w['line']}" for w in writes if not w.get("initialization")][:6]
        if not ev and init is not None:
            ev = [f"L{init['line']} 只有声明初值"] + pointer_call_lines(ledger, v)
        if not ev:
            ev = pointer_call_lines(ledger, v)
        if not ev and sws:
            ev = [f"L{sws[0]['line']} 只有 switch 读取，脚本内没有其它写入"]
        machine_debt[mid] = ev

    # setter 调用落在别的机的 case 里：补跨机边（B.case → A.目标），别把可解析迁移当外部驱动
    for w in synthetic:
        tvar = w.get("var")
        if tvar not in var_ids:
            continue
        for c in w.get("contexts") or []:
            if c.get("var") in var_ids and c.get("var") != tvar:
                crosses.append({"id": f"C{len(crosses)+1}",
                                "from": {"machine": var_ids[c["var"]], "node": c["case"]},
                                "to": {"machine": var_ids[tvar],
                                       "node": str(w["to"]) if re.fullmatch(r"-?\d+", str(w["to"])) else "DYNAMIC"},
                                "source": f"L{w['line']}", "kind": "write", "style": "write",
                                "label": f"写 {var_ids[tvar]}.{w['to']}", "condition": w["text"],
                                "write_ids": [w["id"]], "source_case_status": w.get("source_case_status", ""),
                                "target_status": w.get("target_status", ""), "inferred": True})
                break

    # 跨机边的目标必须是存在的节点
    by_id = {m["id"]: m for m in machines}
    good = []
    for c in crosses:
        tgt = by_id.get(c["to"]["machine"])
        srcm = by_id.get(c["from"]["machine"])
        if not tgt or not srcm:
            continue
        tids = {n["id"] for n in tgt["nodes"]}
        node = str(c["to"]["node"])
        if node not in tids:
            if "OTHER" in tids:
                node = "OTHER"
                c["to"]["node"] = "OTHER"
                c["label"] = f"写 {c['to']['machine']}.OTHER"
            else:
                continue
        if c["from"]["node"] not in {n["id"] for n in srcm["nodes"]}:
            continue
        good.append(c)
    crosses = good

    # 读选择器 / 外部驱动的机：保留在库存里，但显式声明 external_driven 并附源码证据，
    # 不伪造迁移（025 的“不确定就明说”口径）。
    for m in machines:
        nums = [n for n in m["nodes"] if str(n["id"]).isdigit()]
        ss = [e for e in m["edges"] if str(e["from"]).isdigit() and str(e["to"]).isdigit()]
        ci = [c for c in crosses if c["to"]["machine"] == m["id"] and str(c["to"]["node"]).isdigit()]
        if len(nums) >= 3 and not ss and len(ci) < 2:
            m["role"] = "external_driven"
            m["external_driven"] = True
            ev = machine_debt.get(m["id"]) or []
            m["debt"] = {
                "kind": "no_resolvable_transition",
                "evidence": ev,
                "note": "脚本内没有可解析的 from 状态：写入在 if 链/其他函数里，或只由外部字段、引擎推进",
            }
            m["machine_note"] = m.get("machine_note", "") + " 待核：状态由外部字段/引擎写，脚本内没有可解析的迁移（见 debt.evidence）。"

    # 布局
    COLS, X0, XSTEP, Y0, YSTEP, NW, NH = 4, 110, 560, 80, 250, 460, 165
    frame_w = X0 + (COLS - 1) * XSTEP + NW + 110
    layout = {"canvas": {"w": frame_w + 120, "h": 0}, "frames": {}, "nodes": {}}
    y = 110
    for m in machines:
        rows = (len(m["nodes"]) + COLS - 1) // COLS
        height = Y0 + (rows - 1) * YSTEP + NH + 50
        layout["frames"][m["id"]] = {"x": 60, "y": y, "w": frame_w, "h": height}
        layout["nodes"][m["id"]] = {n["id"]: [X0 + (i % COLS) * XSTEP, y + Y0 + (i // COLS) * YSTEP, NW, NH]
                                    for i, n in enumerate(m["nodes"])}
        y += height + 40
    layout["canvas"]["h"] = y

    primary_m = by_id[var_ids[primary]]
    forks = []
    for e in primary_m["edges"]:
        if e["kind"] == "write" and e["from"] not in ("INIT", "EXT"):
            forks.append({"at": e["from"], "to": e["to"], "line": e["source"], "cond": trunc(e["condition"], 60)})
    seq = [f"{n['id']} {n['title'].split(' ', 1)[1]}" for n in primary_m["nodes"]
           if re.fullmatch(r"-?\d+", n["id"])][:6]
    flow = " → ".join(seq) if seq else primary_m["cases"]
    intro = (f"{cn}：源码里共 {len(machines)} 台事件局部状态机；主事件机 {primary}"
             f"（{len(primary_m['cases'].split('/'))} 段：{primary_m['cases']}）。"
             f"主流程前几段：{flow}。"
             f"本图 {sum(len(m['nodes']) for m in machines)} 节点 / "
             f"{sum(len(m['edges']) for m in machines)} 条机内边 / {len(crosses)} 条跨机写入。"
             f"文案是自动草案（每句带源码行号），演出语义待人工精修。")

    data = {
        "schema": "rdr2-state-graph-multism/v1",
        "meta": {"event": beat, "no": no, "cn": cn,
                 "title": f"{cn} · 事件局部状态/选择器写入账本（自动草案）",
                 "root_machine": var_ids[primary], "source_file": str(path.relative_to(ROOT)).replace("\\", "/"),
                 "source_sha256": ledger.sha256,
                 "counts": {"machines": len(machines),
                            "nodes": sum(len(m["nodes"]) for m in machines),
                            "edges": sum(len(m["edges"]) for m in machines),
                            "cross_edges": len(crosses), "writes": len(ledger.writes), "monitors": 0},
                 "notes": ["自动草案：文案由源码调用/条件生成，未做演出语义审阅。",
                           "只提升事件局部 lvalue 的 switch；参数/全局/读选择器不冒充玩法机。",
                           "跨机边只含写另一个事件局部状态变量；调用关系未生成。"],
                 "intro": intro, "forks": forks[:16]},
        "machines": machines, "cross_edges": crosses, "layout": layout,
    }
    errs = validate(data)
    return data, errs


def one(beat: str, no: int, cn: str, outdir: Path):
    path = SRC / f"{beat}.c"
    t0 = time.time()
    data, errs = build_graph(beat, no, cn, path)
    if data is None:
        return {"no": no, "beat": beat, "cn": cn, "ok": 0, "err": "; ".join(errs), "sec": 0}
    out = outdir / f"state_graph_{no:03d}_{beat}_multism.json"
    out.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    c = data["meta"]["counts"]
    return {"no": no, "beat": beat, "cn": cn, "ok": 0 if errs else 1,
            "machines": c["machines"], "nodes": c["nodes"], "edges": c["edges"],
            "cross": c["cross_edges"], "err": "; ".join(errs[:4]), "sec": round(time.time() - t0, 1)}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--beat")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--out", default=str(OUT))
    a = ap.parse_args(argv)
    outdir = Path(a.out)
    outdir.mkdir(parents=True, exist_ok=True)
    todo = [(e["no"], e["beat"], e["cn"]) for e in EVENTS]
    if a.beat:
        todo = [x for x in todo if x[1] == a.beat]
    elif not a.all:
        ap.error("--beat 或 --all")
    rows = []
    for no, beat, cn in todo:
        try:
            r = one(beat, no, cn, outdir)
        except Exception as exc:  # noqa: BLE001
            r = {"no": no, "beat": beat, "cn": cn, "ok": 0, "err": f"{type(exc).__name__}: {exc}"[:200], "sec": 0}
        rows.append(r)
        print(f"[{no:03d}] {beat:28s} machines={r.get('machines','-')} nodes={r.get('nodes','-')} "
              f"edges={r.get('edges','-')} cross={r.get('cross','-')} {r['sec']}s {'PASS' if r['ok'] else 'FAIL ' + r.get('err','')}",
              flush=True)
    csvp = outdir / "index.csv"
    with csvp.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["no", "beat", "cn", "ok", "machines", "nodes", "edges", "cross", "sec", "err"])
        w.writeheader()
        w.writerows(rows)
    ok = sum(r["ok"] for r in rows)
    print(f"[done] {ok}/{len(rows)} 结构校验 PASS → {outdir}")
    return 0 if ok == len(rows) else 1


if __name__ == "__main__":
    sys.exit(main())