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
- 不修改任何文件。
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import re
from collections import Counter, defaultdict

ROOT = r"D:/BrainMaker/大镖客2解包分析"
DATA_DIR = os.path.join(ROOT, "export", "script_viewer", "data")
NAMES_PATH = os.path.join(ROOT, "tools", "rdr2_beat_names.json")
OUT_DIR = os.path.join(ROOT, "_scratch")
BEATS = ["beat_injured_rider", "beat_dark_alley_stabber"]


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


def func_ranges(data: dict):
    fs = sorted((int(line), name) for name, line in (data.get("funcs") or {}).items())
    out = []
    if fs and fs[0][0] > 1:
        out.append((1, fs[0][0] - 1, "main"))
    for i, (a, name) in enumerate(fs):
        b = fs[i + 1][0] - 1 if i + 1 < len(fs) else len(data["rows"])
        out.append((a, b, name))
    return out


def scope_of(ln: int, ranges) -> str:
    for a, b, name in ranges:
        if a <= ln <= b:
            return name
    return "?"


def audit(beat: str, names: dict):
    data = load_data(beat)
    rows = data["rows"]
    meta = data.get("meta") or {}
    vars_ = meta.get("vars") or {}
    core = names.get(beat) or {}
    known_vars = core.get("vars") or {}
    scopes = core.get("scopes") or []
    ranges = func_ranges(data)

    # 临时变量：按作用域统计声明/首次赋值/引用次数
    temp = {}
    for ln, code in enumerate(rows, 1):
        scope = scope_of(ln, ranges)
        for m in re.finditer(r"\b([iufbsv]Var\d+)\b", code):
            name = m.group(1)
            rec = temp.setdefault((scope, name), {"decl": 0, "assign": 0, "uses": 0})
            if re.search(r"\b(int|float|bool|char\*?|char|Vector3|var)\s+" + re.escape(name) + r"\s*;", code):
                rec["decl"] = rec["decl"] or ln
            if re.search(r"\b" + re.escape(name) + r"\s*(=|[-+*/]=|\+\+|--)", code):
                rec["assign"] = rec["assign"] or ln
            rec["uses"] += 1

    out = []
    for orig, d in sorted(vars_.items()):
        label = (d or {}).get("l") or ""
        decl = (d or {}).get("n") or 0
        assign = (d or {}).get("al") or 0
        uses = (d or {}).get("c") or 0
        scope = "global" if (d or {}).get("g") else scope_of(decl, ranges)
        manual = alias_of(known_vars.get(orig))
        if manual:
            status, alias = "known", manual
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
        manual = ""
        for sc in scopes:
            if sc.get("from", 0) <= (d["decl"] or d["assign"] or 0) <= sc.get("to", 0):
                manual = alias_of((sc.get("vars") or {}).get(name))
                if manual:
                    break
        if manual:
            status, alias = "known", manual
            label = (core.get("notes") or {}).get(name) or "编译器临时变量"
        else:
            status, alias = "placeholder", "待核_" + name
            label = "编译器临时变量（作用域未核）"
        out.append([beat, "temp", scope, name, alias, status, d["decl"], d["assign"], d["uses"], label])

    # 函数参数：以前审计漏掉的一整类（iParam/uParam/fParam/vParam）
    params = {}
    for a, b, scope in ranges:
        if scope == "main":
            continue
        for ln in range(a, b + 1):
            code = rows[ln - 1]
            for m in re.finditer(r"\b([iufbsv]Param\d+)\b", code):
                name = m.group(1)
                rec = params.setdefault((scope, name), {"decl": a, "assign": 0, "uses": 0})
                if re.search(r"\b" + re.escape(name) + r"\s*(=|[-+*/]=|\+\+|--)", code):
                    rec["assign"] = rec["assign"] or ln
                rec["uses"] += 1
    for (scope, name), d in sorted(params.items()):
        p = ((meta.get("funcs") or {}).get(scope) or {}).get("p") or []
        try:
            label = p[int(name.split("Param")[1])]
        except Exception:
            label = "函数参数"
        manual = ""
        sc_note = ""
        for sc in scopes:
            if sc.get("from", 0) <= d["decl"] <= sc.get("to", 0):
                manual = alias_of((sc.get("vars") or {}).get(name))
                if manual:
                    sc_note = (sc.get("notes") or {}).get(name) or ""
                    break
        if manual:
            status, alias = "known", manual
            label = sc_note or (core.get("notes") or {}).get(name) or label
        else:
            status, alias = "placeholder", "待核_" + name
            label = "未核（参数说明不可信）"
        out.append([beat, "param", scope, name, alias, status,
                    d["decl"], d["assign"], d["uses"], label])

    return data, out


def strict_violations(beat, rows):
    """100% 不糊弄的机械口径：known/auto 必须有非占位别名 + 非占位证据；
    placeholder 必须显式 待核_；不允许四类假名。"""
    bad = []
    fake_alias = re.compile(r"^(待核_|待定函数_|临时值_|临时整数_|未命名)")
    fake_label = re.compile(r"^(系统声明|系统把坐标先清零|转发给子函数|函数参数|编译器临时变量|临时值|临时计数)")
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
            if not alias.startswith("待核_"):
                bad.append((orig, scope, "placeholder 未显式待核：" + alias))
            if not (label.startswith("未核") or label.startswith("编译器临时变量（作用域未核）")):
                bad.append((orig, scope, "placeholder label 仍像证据：" + label))
    return bad


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--beat")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--strict", action="store_true", help="100%% 不糊弄机械门禁；有违规返回 1")
    a = ap.parse_args()
    beats = BEATS if a.all or not a.beat else [a.beat]
    names = load_names()
    os.makedirs(OUT_DIR, exist_ok=True)
    summary = []
    detail = []
    for beat in beats:
        data, rows = audit(beat, names)
        p = os.path.join(OUT_DIR, "var_audit_%s.csv" % beat)
        with open(p, "w", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f)
            w.writerow(["beat", "kind", "scope", "original", "alias", "status", "decl_line", "assign_line", "uses", "label"])
            w.writerows(rows)
        c = Counter(r[5] for r in rows)
        k = Counter(r[1] for r in rows)
        summary.append((beat, len(rows), c, k, p))
        detail.append((beat, rows))
        print("%-26s %4d 行 known=%d auto=%d placeholder=%d → %s" %
              (beat, len(rows), c["known"], c["auto"], c["placeholder"], p))
    mp = os.path.join(OUT_DIR, "var_audit_summary.md")
    with open(mp, "w", encoding="utf-8", newline="\n") as f:
        f.write("# 变量/命名审计（rdr2_var_audit.py）\n\n")
        f.write("口径：known = 人工别名；auto = 说明具体但未人工核；placeholder = 待核_/待定函数_，不算真实作用。\n\n")
        f.write("| beat | 变量+临时+参数 | known | auto | placeholder | 有效语义率 | CSV |\n|---|---:|---:|---:|---:|---:|---|\n")
        for beat, n, c, k, p in summary:
            eff = (c["known"] + c["auto"]) / n * 100 if n else 0
            f.write("| %s | %d | %d | %d | %d | %.1f%% | `%s` |\n" %
                    (beat, n, c["known"], c["auto"], c["placeholder"], eff, os.path.basename(p)))
        f.write("\n## 按类型\n\n| beat | kind | 总数 | known | auto | placeholder |\n|---|---|---:|---:|---:|---:|\n")
        for beat, rows in detail:
            for kind in ("var", "temp", "param"):
                kc = Counter(r[5] for r in rows if r[1] == kind)
                if sum(kc.values()):
                    f.write("| %s | %s | %d | %d | %d | %d |\n" %
                            (beat, kind, sum(kc.values()), kc["known"], kc["auto"], kc["placeholder"]))
    print("→", mp)
    if a.strict:
        bad_all = []
        for beat in beats:
            data, rows = audit(beat, names)
            bad_all += [(beat,) + b for b in strict_violations(beat, rows)]
            core = names.get(beat) or {}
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
        with open(vp, "w", encoding="utf-8", newline="\n") as f:
            f.write("# 命名门禁违规（%d）\n\n" % len(bad_all))
            for beat, orig, scope, why in bad_all:
                f.write("- `%s` %s / %s：%s\n" % (beat, orig, scope, why))
        print("[strict] %s 违规=%d → %s" % ("PASS" if not bad_all else "FAIL", len(bad_all), vp))
        if bad_all:
            raise SystemExit(1)


if __name__ == "__main__":
    main()
