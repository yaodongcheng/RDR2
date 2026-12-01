#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""变量/函数命名审计：把“已核 / 自动 / 待核”分开，禁止拿类型占位当真实作用。

用法：
    python -X utf8 tools/rdr2_var_audit.py --beat beat_injured_rider
    python -X utf8 tools/rdr2_var_audit.py --all

输出：
    _scratch/var_audit_<beat>.csv    每个变量/临时变量一行
    _scratch/var_audit_summary.md    分类计数 + 最需要人工核的清单

口径：
- known：在 tools/rdr2_beat_names.json 里有人工别名（vars / scopes）。
- auto：变量说明本身具体，能自动生成名字，但尚未人工核。
- placeholder：只能给“待核_原名”或“待定函数_编号”，不算真实作用。
- 默认只写可重建审计CSV/报告，不修改源码或命名表；--no-write连报告也不写。
- known仅表示人工别名登记；strict核精确源码证据与作用域，不能代替独立语义监督。
- --quality在strict之外拒绝剩余待核/auto，绝不以登记名数量当完成率。
- 全量清单包括var/temp/param/func/field，字段数组下标归一为[]，不声称逐元素已核。
"""
from __future__ import annotations

import argparse
import csv
import json
import io
import hashlib
import os
import re
from collections import Counter, defaultdict

ROOT = os.environ.get("RDR2_ROOT") or r"D:/BrainMaker/大镖客2解包分析"
DATA_DIR = os.path.join(ROOT, "export", "script_viewer", "data")
NAMES_PATH = os.path.join(ROOT, "tools", "rdr2_beat_names.json")
OUT_DIR = os.path.join(ROOT, "_scratch")
BEATS = ["beat_injured_rider", "beat_dark_alley_stabber", "beat_dead_john"]


def load_data(beat: str) -> dict:
    p = os.path.join(DATA_DIR, beat + ".js")
    s = open(p, encoding="utf-8").read()
    return json.loads(s[s.index("=") + 1:].rstrip().rstrip(";"))


def load_names() -> dict:
    if not os.path.exists(NAMES_PATH):
        return {}
    return json.load(open(NAMES_PATH, encoding="utf-8"))


def alias_of(v):
    if isinstance(v, str):
        return v
    if isinstance(v, dict):
        return v.get("alias") or v.get("name") or ""
    return ""


def auto_var(label: str) -> str:
    if not label:
        return ""
    # 自动只用于低风险计时/坐标/地图标记；容器和剧情开关不得偷渡为有效语义。
    if not re.search(r"计时|冷却|坐标|地图标记|BLIP", str(label), re.I):
        return ""
    s = re.sub(r"^系统", "", str(label))
    s = re.split(r"[：，（]", s)[0].strip()
    s = re.sub(r"^(这个|一个|临时|声明)", "", s).strip()
    if re.search(r"一个临时|未命名变量|这一组数据临时值", s):
        return ""
    if re.search(r"把坐标先清零|坐标先清零", s):
        return ""
    if re.match(r"^(临时|未命名)?(值|变量|计数|数据|标记|开关|编号)", s) and re.search(r"\d", s):
        return ""
    if not (2 <= len(s) <= 12):
        return ""
    if s in ("值", "变量", "参数", "数据", "状态", "标记", "开关", "计数", "编号", "数组", "结构",
             "临时计数", "声明计数", "状态机"):
        return ""
    return s


def mask_non_code(text):
    """保留行号/列宽地屏蔽C字符串与注释，含跨行块注释。"""
    tokens = re.compile(r'//[^\n]*|/\*[\s\S]*?\*/|"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'')
    return tokens.sub(lambda m: re.sub(r"[^\n]", " ", m.group()), text)


def source_functions(data):
    """函数边界独立从源码重扫，包含struct<N> /*尺寸*/ 返回型，不信生成索引。"""
    rx = re.compile(r"^\s*(?:[\w<>*]+\s+)+(func_\d+|__SCRIPT)\s*\([^;]*\)\s*$")
    lines = mask_non_code("\n".join(data["rows"])).split("\n")
    return [(ln, m.group(1)) for ln, code in enumerate(lines, 1)
            if (m := rx.match(code))]


def func_ranges(data: dict):
    fs = source_functions(data)
    out = []
    if fs and fs[0][0] > 1:
        out.append((1, fs[0][0] - 1, "script"))
    for i, (a, name) in enumerate(fs):
        b = fs[i + 1][0] - 1 if i + 1 < len(fs) else len(data["rows"])
        out.append((a, b, "main" if name == "__SCRIPT" else name))
    return out


def scope_of(ln: int, ranges) -> str:
    for a, b, name in ranges:
        if a <= ln <= b:
            return name
    return "?"


def scoped_entry(core, name, line):
    """按符号逐一查范围；重叠范围不能使另一个符号的记录遮蔽本符号。"""
    matches = [s for s in core.get("scopes", [])
               if s.get("from", 0) <= line <= s.get("to", 0)
               and name in (s.get("vars") or {})]
    if len(matches) != 1:
        return "", ""
    sc = matches[0]
    return alias_of(sc["vars"][name]), (sc.get("notes") or {}).get(name, "")


def source_rows(beat):
    """050固定1491.50全文；023沿用材料全文，不从生成元数据反推真源。"""
    if beat == "beat_injured_rider":
        path = os.path.join(ROOT, "raw", "script_full", "1491.50", beat + ".c")
    else:
        path = os.path.join(ROOT, "大镖客2随机事件分析", "01_原材料", "01_游戏脚本", beat + ".c")
    with open(path, encoding="utf-8-sig") as f:
        return path, f.read().splitlines()


def source_violations(beat, data):
    path, source = source_rows(beat)
    rows = data["rows"]
    if len(source) != len(rows):
        return [("source", path, "源码/快照行数不符 %d/%d" % (len(source), len(rows)))]
    bad = [("source", str(i), "生成快照与源码不一致")
           for i, (a, b) in enumerate(zip(source, rows), 1) if a.strip() != b.strip()]
    if beat in BEATS:
        expected_sha = hashlib.sha256(('\n'.join(source) + '\n').encode('utf-8')).hexdigest()
        if data.get('source_sha256') != expected_sha:
            bad.append(('source_sha256', path, '阅读器缺少当前真源指纹或指纹不一致'))
    expected = {name: ln for ln, name in source_functions(data) if name != "__SCRIPT"}
    actual = {k: v for k, v in (data.get("funcs") or {}).items() if k != "__SCRIPT"}
    for name in expected.keys() | actual.keys():
        if expected.get(name) != actual.get(name):
            bad.append((name, "funcs", "生成函数索引缺失/错行/幽灵项：源码%s，快照%s" % (expected.get(name), actual.get(name))))
    return bad


def audit(beat: str, names: dict):
    data = load_data(beat)
    rows = data["rows"]
    masked_rows = mask_non_code("\n".join(rows)).split("\n")
    meta = data.get("meta") or {}
    vars_ = dict(meta.get("vars") or {})
    source_vars = Counter()
    # 全局/Local/脚本启动实参的源侧库存：不把公共元数据词典的幽灵项算进分母。
    for ln, code in enumerate(masked_rows, 1):
        code = re.sub(r'"(?:[^"\\]|\\.)*"|//.*|/\*.*?\*/', "", code)
        for original in re.findall(r"\b(?:[iufbsv](?:Local_|ScriptParam_)\d+|Global_\d+)\b", code):
            source_vars[original] += 1
            declaration = re.search(r'\b(?:int|float|bool|char\s*\*?|var|Vector3|struct<\d+>)\s+' + re.escape(original) + r'\b', code)
            vars_.setdefault(original, {"n": ln if declaration else 0, "first_ref": ln,
                                        "g": 1 if original.startswith('Global_') else 0, "l": ""})
    vars_ = {name: item for name, item in vars_.items() if name in source_vars}
    core = names.get(beat) or {}
    known_vars = core.get("vars") or {}
    scopes = core.get("scopes") or []
    ranges = func_ranges(data)

    # 临时变量：按作用域统计声明/首次赋值/引用次数
    temp = {}
    for ln, code in enumerate(masked_rows, 1):
        scope = scope_of(ln, ranges)
        for m in re.finditer(r"\b([iufbsv]Var\d+)\b", code):
            name = m.group(1)
            rec = temp.setdefault((scope, name), {"decl": 0, "assign": 0, "uses": 0, "first": ln})
            if re.search(r"\b(?:int|float|bool|char\s*\*?|Vector3|var|struct<\d+>)\s+" + re.escape(name) + r"\b(?:\s*\[[^\]]+\])?\s*(?:;|=)", code):
                rec["decl"] = rec["decl"] or ln
            if re.search(r"\b" + re.escape(name) + r"\s*(=(?!=)|[-+*/]=|\+\+|--)", code):
                rec["assign"] = rec["assign"] or ln
            rec["uses"] += 1

    out = []
    for orig, d in sorted(vars_.items()):
        label = (d or {}).get("l") or ""
        decl = (d or {}).get("n") or 0
        assign = (d or {}).get("al") or 0
        uses = source_vars[orig]
        scope = "global" if orig.startswith("Global_") else "script"
        manual = alias_of(known_vars.get(orig))
        if manual:
            status, alias = ("placeholder" if manual.startswith(("待核_", "待定函数_")) else "known"), manual
            label = (core.get("notes") or {}).get(orig) or label
        else:
            auto = auto_var(label)
            if auto:
                status, alias = "auto", auto
            else:
                status, alias = "placeholder", "待核_" + orig
                label = "未核（原说明不可信）"
        out.append([beat, "var", scope, orig, alias, status, decl, assign, uses, label])

    for (scope, name), d in sorted(temp.items()):
        manual, sc_note = scoped_entry(core, name, d["decl"] or d["assign"] or d["first"])
        if manual:
            status, alias = ("placeholder" if manual.startswith(("待核_", "待定函数_")) else "known"), manual
            label = sc_note or (core.get("notes") or {}).get(name) or "编译器临时变量"
        else:
            status, alias = "placeholder", "待核_" + name
            label = "编译器临时变量（作用域未核）"
        out.append([beat, "temp", scope, name, alias, status, d["decl"], d["assign"], d["uses"], label])

    # 函数参数：以前审计漏掉的一整类（iParam/uParam/fParam/vParam）
    params = {}
    for a, b, scope in ranges:
        if scope in ("main", "script"):
            continue
        for ln in range(a, b + 1):
            code = masked_rows[ln - 1]
            for m in re.finditer(r"\b([iufbsv]Param\d+)\b", code):
                name = m.group(1)
                rec = params.setdefault((scope, name), {"decl": a, "assign": 0, "uses": 0})
                if re.search(r"\b" + re.escape(name) + r"\s*(=(?!=)|[-+*/]=|\+\+|--)", code):
                    rec["assign"] = rec["assign"] or ln
                rec["uses"] += 1
    for (scope, name), d in sorted(params.items()):
        p = ((meta.get("funcs") or {}).get(scope) or {}).get("p") or []
        try:
            label = p[int(name.split("Param")[1])]
        except Exception:
            label = "函数参数"
        manual, sc_note = scoped_entry(core, name, d["decl"])
        if manual:
            status, alias = ("placeholder" if manual.startswith(("待核_", "待定函数_")) else "known"), manual
            label = sc_note or (core.get("notes") or {}).get(name) or label
        else:
            status, alias = "placeholder", "待核_" + name
            label = "未核（参数说明不可信）"
        out.append([beat, "param", scope, name, alias, status,
                    d["decl"], d["assign"], d["uses"], label])

    # 过去分母完全漏掉函数和字段，不能拿5999条称全量。
    for a, b, scope in ranges:
        if scope in ("main", "script"):
            continue
        entry = (core.get("funcs") or {}).get(scope)
        alias = alias_of(entry)
        label = (core.get("func_notes") or {}).get(scope) or "未核：尚未逐函数确认输入、输出和副作用"
        out.append([beat, "func", scope, scope, alias or "待定函数_" + scope.removeprefix("func_"),
                    "known" if alias and not alias.startswith(("待核_", "待定函数_")) else "placeholder", a, 0, 0, label])
    field_uses = {}
    field_rx = re.compile(r"\b((?:[iufbsv](?:Local_|Var|Param|ScriptParam_)\d+|Global_\d+)"
                          r"(?:\[[^\]\n]+\])?(?:(?:\.|->)f_\d+(?:\[[^\]\n]+\])?)+)")
    for ln, code in enumerate(masked_rows, 1):
        code = re.sub(r"/\*.*?\*/", "", code)
        code = re.sub(r'"(?:[^"\\]|\\.)*"|//.*', "", code)
        for m in field_rx.finditer(code):
            original = re.sub(r"\[[^\]]+\]", "[]", m.group()).replace("->", ".")
            scope = scope_of(ln, ranges) if re.match(r"[iufbsv](Var|Param)", original) else ("global" if original.startswith("Global_") else "script")
            rec = field_uses.setdefault((scope, original), [ln, 0])
            rec[1] += 1
    for (scope, original), (ln, uses) in sorted(field_uses.items()):
        key = scope + "::" + original
        entry = (core.get("fields") or {}).get(key, {})
        alias = alias_of(entry)
        label = entry.get("note", "") if isinstance(entry, dict) else ""
        out.append([beat, "field", scope, original, alias or "待核_" + original,
                    "known" if alias and not alias.startswith(("待核_", "待定函数_")) else "placeholder", ln, 0, uses,
                    label or "未核：仅确认该字段在此作用域被使用，尚未核清值域、读写方向及玩法后果"])
    return data, out


def unused_parameter_proof(data, scope, original):
    """仅证明本反编译版本完整函数体未显式引用该形参，不宣称ABI/实参求值无副作用。"""
    ranges = [item for item in func_ranges(data) if item[2] == scope]
    if len(ranges) != 1:
        raise ValueError('无法唯一定位源码函数')
    start, next_boundary, _ = ranges[0]
    masked = mask_non_code('\n'.join(data['rows'])).split('\n')
    header = masked[start - 1]
    arguments = header[header.index('(') + 1:header.rindex(')')]
    declaration = (r'(?:^|,)\s*(?:const\s+)?(?:int|float|bool|char|var|Vector3|struct<\d+>)'
                   r'\s*(?:\*+\s*)?\b' + re.escape(original) + r'\b(?:\s*\[\s*\d*\s*\])?\s*(?=,|$)')
    if not re.search(declaration, arguments):
        raise ValueError('真实函数签名未声明此形参')
    tail = '\n'.join(masked[start:next_boundary])
    opening = len(tail) - len(tail.lstrip())
    if opening >= len(tail) or tail[opening] != '{':
        raise ValueError('缺少函数体起始花括号')
    depth, closing = 0, None
    for index in range(opening, len(tail)):
        if tail[index] == '{': depth += 1
        elif tail[index] == '}': depth -= 1
        if depth == 0:
            closing = index
            break
    if closing is None:
        raise ValueError('函数体花括号未闭合/被截断')
    body = tail[opening:closing + 1]
    if re.search(r'\b' + re.escape(original) + r'\b', body):
        raise ValueError('函数体存在形参显式引用，不能签发零引用证明')
    if re.search(r'\bStackVal\b|\bJump\s*@|Stack\.Invoke', body):
        raise ValueError('函数体存在反编译缺损/动态调用，仅可列待复核结构事实')
    storage_flags = []
    if re.search(r'COPY_SCRIPT_STRUCT|\bmem(?:cpy|move)\b', body):
        storage_flags.append('整块内存/脚本结构复制：不得推导ABI未读')
    if re.search(r'(?:^|[(,=?:;{!])\s*&\s*\(?\s*[iufbsv]Param\d+\s*(?:\)|[,;])|\breturn\s+&\s*[iufbsv]Param\d+', body):
        storage_flags.append('其他形参本身取址：潜在跨槽访问需人工复核')
    if re.search(r'\*\s*\(\s*[iufbsv]Param\d+\s*[+-]', body):
        storage_flags.append('解引用形参算术地址：潜在间接读取需人工复核')
    return {'kind': 'unused-in-function', 'claim': 'source-no-explicit-reference-only',
            'storage_flags': storage_flags,
            'function': scope, 'line': start,
            'body_start_line': start + 1 + tail[:opening].count('\n'),
            'end_line': start + 1 + tail[:closing].count('\n'),
            'text': data['rows'][start - 1].strip(),
            'body_sha256': hashlib.sha256(body.encode('utf-8')).hexdigest()}


def evidence_violations(beat, data, rows, core):
    """证据必须显式保存精确源码行和原文，声明行不自动升格为语义证据。"""
    bad = source_violations(beat, data)
    evidence = core.get("evidence") or {}
    ranges = func_ranges(data)
    masked_rows = mask_non_code("\n".join(data["rows"])).split("\n")
    for r in rows:
        _, kind, scope, orig, alias, status, decl, assign, uses, label = r
        if status not in ("known", "auto"):
            continue
        key = scope + "::" + orig
        records = evidence.get(key) or []
        if not isinstance(records, list) or not records:
            bad.append((orig, scope, "缺少精确源码证据 evidence[" + key + "]"))
            continue
        valid = False
        for rec in records:
            if not isinstance(rec, dict):
                bad.append((orig, scope, "证据记录不是对象"))
                continue
            ln, text = rec.get("line"), rec.get("text")
            if not isinstance(ln, int) or isinstance(ln, bool) or not 1 <= ln <= len(data["rows"]):
                bad.append((orig, scope, "证据行越界或缺失"))
                continue
            if not isinstance(text, str) or not text.strip() or text.strip() != data["rows"][ln - 1].strip():
                bad.append((orig, scope, "L%d证据原文不匹配源码快照" % ln))
                continue
            if rec.get('kind') == 'decl-only':
                if kind != 'var':
                    bad.append((orig, scope, '仅声明证书只适用于脚本级变量'))
                    continue
                occ = sum(1 for code in masked_rows if re.search(r'\b' + re.escape(orig) + r'\b', code))
                if occ != 1 or decl != ln:
                    bad.append((orig, scope, '仅声明证书要求全文只出现一次且正是声明行'))
                    continue
                if not re.search(r'未使用|无引用|仅声明', label):
                    bad.append((orig, scope, '仅声明槽只能登记“本版本未使用”这一窄事实'))
                    continue
                valid = True
                continue
            if rec.get('kind') == 'unused-in-function':
                if not re.search(r'(?:未|无|零).*显式引用|no.*explicit|not.*explicit', label, re.I):
                    bad.append((orig, scope, '零显式引用证书只能支持该窄源码事实，不能支持任意玩法名或ABI未用断言'))
                    continue
                if kind != 'param' or rec.get('function') != scope:
                    bad.append((orig, scope, '未用证明只适用于本函数实际参数'))
                    continue
                try:
                    expected = unused_parameter_proof(data, scope, orig)
                except ValueError as exc:
                    bad.append((orig, scope, str(exc)))
                    continue
                if any(rec.get(key) != value for key, value in expected.items()):
                    bad.append((orig, scope, '完整函数无引用证明的边界/体指纹不符'))
                    continue
                valid = True
                continue
            if rec.get('kind') not in (None, 'source'):
                bad.append((orig, scope, '未知证据种类'))
                continue
            # 非函数符号须原文出现；字段允许数组下标归一化。
            code = masked_rows[ln - 1]
            normalized = re.sub(r"\[[^\]]+\]", "[]", code).replace("->", ".")
            if kind == "field":
                # 精确 token：.f_3 不能被 .f_30 满足（旧版裸子串会放过错证据）。
                has_symbol = bool(re.search(r"(?<![\w.])" + re.escape(orig) + r"(?!\w)", normalized))
            elif kind == "func":
                has_symbol = (rec.get("function") == orig and scope_of(ln, ranges) == orig and ln != data.get("funcs", {}).get(orig) and bool(code.strip("{} \t"))) or bool(re.search(r"\b" + re.escape(orig) + r"\s*\(", code))
            else:
                has_symbol = bool(re.search(r"\b" + re.escape(orig) + r"\b", code))
            if not has_symbol:
                bad.append((orig, scope, "L%d证据不含此符号" % ln))
                continue
            if (kind in ("temp", "param") or (kind == "field" and scope not in ("global", "script"))) and scope_of(ln, ranges) != scope:
                bad.append((orig, scope, "L%d证据来自其他函数，不能跨作用域套名" % ln))
                continue
            if re.match(r"^\s*(?:var|int|float|bool|Vector3|char\*?|struct<\d+>)\s+" + re.escape(orig) + r"\b(?:\s*\[[^\]]*\])?\s*(?:;|=)", code):
                bad.append((orig, scope, "L%d只有声明/默认值，不能证明玩法含义" % ln))
                continue
            if kind in ("param", "func") and re.match(
                    r"^\s*(?:void|bool|int|var|float|Vector3|char|struct\s*<\s*\d+\s*>)\b[^;{}]*\b(?:func_\d+|__SCRIPT)\s*\([^;{}]*\)\s*$",
                    text.strip()):
                bad.append((orig, scope, "L%d只有函数签名，不能证明玩法含义" % ln))
                continue
            valid = True
        if not valid:
            bad.append((orig, scope, "没有可回源的使用/写入证据"))
    return bad


def scope_violations(core, data):
    bad = []
    by_symbol = defaultdict(list)
    ranges = func_ranges(data)
    for sc in core.get("scopes") or []:
        start, end = sc.get("from", 0), sc.get("to", 0)
        if not (isinstance(start, int) and isinstance(end, int) and 1 <= start <= end <= len(data["rows"])):
            bad.append(("scope", str(start) + "-" + str(end), "scope边界非法"))
            continue
        if scope_of(start, ranges) != scope_of(end, ranges):
            bad.append(("scope", str(start) + "-" + str(end), "scope跨函数边界"))
        for name in sc.get("vars") or {}:
            for a, b in by_symbol[name]:
                if max(a, start) <= min(b, end):
                    bad.append((name, str(start) + "-" + str(end), "同符号scope重叠，显示和审计可能取不同记录"))
            by_symbol[name].append((start, end))
    return bad


def inventory_violations(core, rows):
    bad = []
    by_kind = defaultdict(set)
    keys = set()
    for r in rows:
        by_kind[r[1]].add(r[3])
        keys.add(r[2] + "::" + r[3])
    for section, kind in (("vars", "var"), ("funcs", "func")):
        for name in core.get(section) or {}:
            if name not in by_kind[kind]:
                bad.append((name, section, "命名表幽灵项：源码清单没有此符号"))
    for section in ("fields", "evidence"):
        for key in core.get(section) or {}:
            if key not in keys:
                bad.append((key, section, "命名/证据表幽灵项：源码无此作用域符号"))
    return bad


def strict_violations(beat, rows):
    """100% 不糊弄的机械口径：known/auto 必须有非占位别名 + 非占位证据；
    placeholder 必须显式 待核_；不允许四类假名。"""
    bad = []
    fake_alias = re.compile(r"^(待核_|待定函数_|临时值_|临时整数_|未命名)")
    fake_label = re.compile(r"^(未核|待核|推断|系统声明|系统把坐标先清零|转发给子函数|函数参数|编译器临时变量|临时值|临时计数)|表结构推断|无调用点")
    for r in rows:
        _beat, kind, scope, orig, alias, status, decl, assign, uses, label = r
        if status not in ("known", "auto", "placeholder"):
            bad.append((orig, scope, "未知状态 " + status))
            continue
        if status in ("known", "auto"):
            if not alias or alias == orig:
                bad.append((orig, scope, "known/auto 没有别名"))
            elif fake_alias.search(alias):
                bad.append((orig, scope, "known/auto 用了假名 " + alias))
            if not label or fake_label.search(label):
                bad.append((orig, scope, "known/auto 没有可信证据：" + (label or "空")))
        else:
            if not alias.startswith("待核_") and not (kind == "func" and alias.startswith("待定函数_")):
                bad.append((orig, scope, "placeholder 未显式待核：" + alias))
            if not (label.startswith(("未核", "待核：")) or label.startswith("编译器临时变量（作用域未核）")):
                bad.append((orig, scope, "placeholder label 仍像证据：" + label))
    return bad


def completion_violations(rows):
    """登记别名不能掩盖说明里明确未解决的值域/玩法问题。"""
    uncertain = re.compile(r'待核|尚未(?:确认|核实|证实)|未证实|仍须.*(?:核清|回溯)|仍需.*(?:核清|回溯)|无调用点')
    return [(r[3], r[2], '人工别名仍有明确语义欠账：' + r[9])
            for r in rows if r[5] == 'known' and uncertain.search(r[9])]


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--beat")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--strict", action="store_true", help="全量符号及精确源码证据门禁；有违规返回1")
    ap.add_argument("--quality", action="store_true", help="完成门禁：含strict，待核/未人工核auto仍有欠账即FAIL")
    ap.add_argument("--no-write", action="store_true", help="只读：不创建目录、不写CSV/报告，适合监督复核")
    ap.add_argument('--prove-unused', nargs='+', metavar='FUNC::PARAM', help='只读生成完整函数未引用参数的精确证明，不修改命名表')
    options = ap.parse_args(argv)
    beats = BEATS if options.all or not options.beat else [options.beat]
    if options.prove_unused:
        proposals = []
        for beat in beats:
            _, source = source_rows(beat)
            for spec in options.prove_unused:
                scope, original = spec.split('::', 1)
                proposals.append({'beat': beat, 'key': spec,
                                  'evidence': [unused_parameter_proof({'rows': source}, scope, original)]})
        print(json.dumps(proposals, ensure_ascii=False, indent=2))
        return 0
    names = load_names()
    if not options.no_write and not os.path.isdir(OUT_DIR):
        ap.error("输出目录不存在；请先选择已批准的目录，不自动创建目录")
    summary = []
    detail = []
    for beat in beats:
        data, rows = audit(beat, names)
        p = os.path.join(OUT_DIR, "var_audit_%s.csv" % beat)
        if not options.no_write:
            with open(p, "w", encoding="utf-8-sig", newline="") as f:
                w = csv.writer(f)
                w.writerow(["beat", "kind", "scope", "original", "alias", "status", "decl_line", "assign_line", "uses", "label"])
                w.writerows(rows)
        c = Counter(r[5] for r in rows)
        k = Counter(r[1] for r in rows)
        summary.append((beat, len(rows), c, k, p))
        detail.append((beat, rows))
        print("%-26s %4d 行 known=%d auto=%d placeholder=%d → %s" %
              (beat, len(rows), c["known"], c["auto"], c["placeholder"], "只读，不写报告" if options.no_write else p))
        structural_only = sum(any(rec.get('kind') == 'unused-in-function' for rec in records)
                              for records in (names.get(beat, {}).get('evidence') or {}).values())
        print('  零显式引用证书登记=%d（单列结构事实，不冒充玩法命名吞吐或运行时ABI未读）' % structural_only)
    mp = os.path.join(OUT_DIR, "var_audit_summary.md")
    with (io.StringIO() if options.no_write else open(mp, "w", encoding="utf-8", newline="\n")) as f:
        f.write("# 变量/命名审计（rdr2_var_audit.py）\n\n")
        f.write("口径：known = 人工别名；auto = 说明具体但未人工核；placeholder = 待核_/待定函数_，不算真实作用。\n\n")
        f.write("| beat | 全量符号 | 人工别名登记 | auto未复核 | 待核 | 登记占比（非玩法完成率） | CSV |\n|---|---:|---:|---:|---:|---:|---|\n")
        for beat, n, c, k, p in summary:
            eff = (c["known"] + c["auto"]) / n * 100 if n else 0
            f.write("| %s | %d | %d | %d | %d | %.1f%% | `%s` |\n" %
                    (beat, n, c["known"], c["auto"], c["placeholder"], eff, os.path.basename(p)))
        f.write("\n## 按类型\n\n| beat | kind | 总数 | known | auto | placeholder |\n|---|---|---:|---:|---:|---:|\n")
        for beat, rows in detail:
            for kind in ("var", "temp", "param", "func", "field"):
                kc = Counter(r[5] for r in rows if r[1] == kind)
                if sum(kc.values()):
                    f.write("| %s | %s | %d | %d | %d | %d |\n" %
                            (beat, kind, sum(kc.values()), kc["known"], kc["auto"], kc["placeholder"]))
    print("[inventory] 人工别名登记数不代表语义或证据验收通过；完成须quality + 独立监督。")
    if not options.no_write:
        print("→", mp)
    if options.strict or options.quality:
        bad_all = []
        for beat in beats:
            data, rows = audit(beat, names)
            bad_all += [(beat,) + b for b in strict_violations(beat, rows)]
            core = names.get(beat) or {}
            bad_all += [(beat,) + b for b in evidence_violations(beat, data, rows, core)]
            bad_all += [(beat,) + b for b in scope_violations(core, data)]
            bad_all += [(beat,) + b for b in inventory_violations(core, rows)]
            if options.quality:
                bad_all += [(beat,) + b for b in completion_violations(rows)]
                debt = Counter(r[5] for r in rows if r[5] != "known")
                if debt:
                    bad_all.append((beat, "quality", "all", "尚未人工核清：" + str(dict(debt))))
            for sc in core.get("scopes") or []:
                a, b = sc.get("from", 0), sc.get("to", 0)
                if not (1 <= a <= b <= len(data["rows"])):
                    bad_all.append((beat, "scope", "%s-%s" % (a, b), "scope 边界非法"))
                    continue
                body = "\n".join(data["rows"][a - 1:b])
                for key in (sc.get("vars") or {}):
                    if not re.search(r"\b" + re.escape(key) + r"\b", body):
                        bad_all.append((beat, key, "%s-%s" % (a, b), "scope 里不存在这个变量"))
            for fn in (core.get("func_notes") or {}):
                if fn not in (data.get("funcs") or {}):
                    bad_all.append((beat, fn, "func_notes", "func_notes 指向不存在的函数"))
        vp = os.path.join(OUT_DIR, "var_audit_violations.md")
        with (io.StringIO() if options.no_write else open(vp, "w", encoding="utf-8", newline="\n")) as f:
            f.write("# 命名门禁违规（%d）\n\n" % len(bad_all))
            for beat, orig, scope, why in bad_all:
                f.write("- `%s` %s / %s：%s\n" % (beat, orig, scope, why))
        print("[strict] %s 违规=%d → %s" % ("PASS" if not bad_all else "FAIL", len(bad_all), "只读，不写报告" if options.no_write else vp))
        if options.no_write:
            for item in bad_all[:30]:
                print("  %s / %s / %s: %s" % item)
        if bad_all:
            raise SystemExit(1)


if __name__ == "__main__":
    main()
