#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""RDR2 `beat_*.c`（环境随机事件）结构化解析器。

目的
----
把 `raw/script_full/<ver>/beat_*.c` 这批反编译脚本，批量抽成可查询的目录：
每个 beat 的**类型 / 出场角色 / 道具 / 动画场景 / 目标 / 荣誉 / 对白标签 /**
**外层状态机 / 内层状态机 / 状态转移 / 清理出口 / API 使用量**。

不追求“读懂每一行”，而是把 119 个脚本的**骨架**统一成同一张表，
方便横向比较，也方便照着它给自己的游戏设计 beat 系统。

用法
----
    python -X utf8 tools/parse_beats.py
    python -X utf8 tools/parse_beats.py --only beat_injured_rider beat_public_hanging
    python -X utf8 tools/parse_beats.py --out-dir export/story

输出
----
    export/story/beats_ambient.json   全量结构化数据
    export/story/beats_ambient.csv    一行一个 beat，便于 Excel / 筛选
    export/story/beats_ambient.md     可读目录（按类型分组）
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import re
from collections import Counter, defaultdict

ROOT = os.environ.get("RDR2_ROOT") or r"D:/BrainMaker/大镖客2解包分析"
SCRIPT_DIR = os.path.join(ROOT, "raw", "script_full", "1491.50")
DEFAULT_OUT = os.path.join(ROOT, "export", "story")

# ---------------------------------------------------------------- 基础工具

STR_RE = re.compile(r'"((?:[^"\\]|\\.){2,120})"')
CASE_RE = re.compile(r"^\s*case\s+(-?\d+)\s*:")
DEFAULT_RE = re.compile(r"^\s*default\s*:")
# 状态变量：局部 iLocal_/uLocal_/sLocal_ 字段，或全局字段
VAR_PAT = r"(?:iLocal_\d+|[subf]Local_\d+\.f_\d+|[subf]Local_\d+|Global_\d+(?:\.f_\d+)?)"
SWITCH_RE = re.compile(r"^\s*switch\s*\(\s*(" + VAR_PAT + r")\s*\)")
ASSIGN_RE = re.compile(r"\b(" + VAR_PAT + r")\s*=\s*(-?\d+)\s*;")
INC_RE = re.compile(r"\b(" + VAR_PAT + r")\s*\+\+\s*;")
ADD_RE = re.compile(r"\b(" + VAR_PAT + r")\s*\+=\s*(-?\d+)\s*;")
CALL_RE = re.compile(r"\b(func_\d+)\s*\(")
API_RE = re.compile(r"\b([A-Z][A-Z0-9_]+)::([A-Za-z_][A-Za-z0-9_]*)")
GXT_RE = re.compile(r"/\*\s*GXT:\s*(.*?)\s*\*/")

# 模型名前缀（RDR2 命名约定）
MODEL_PREFIXES = (
    "A_C_", "A_M_", "A_F_", "G_M_", "G_F_", "S_M_", "S_F_", "U_M_", "U_F_",
    "CS_", "MP_", "RE_", "RCSP_", "MES_", "MG_", "MB_", "MSP_", "IG_",
)
PROP_PREFIXES = ("P_", "S_", "W_", "PROP_", "PBL_", "WS_", "S_INV_", "P_CS_", "P_DR")

# 文件名 -> 类型（顺序敏感）
TYPE_RULES = [
    (r"breakout", "rescue"),
    (r"ambush", "ambush"),
    (r"parlor_ambush|slum_ambush|campfire_ambush|dark_alley_ambush", "ambush"),
    (r"robbery|holdup", "robbery"),
    (r"execution|hanging", "execution"),
    (r"duel|sharp_shooter", "duel"),
    (r"race|chase|fussar|on_the_run|stalking_shadows", "chase"),
    (r"animal|bear_trap|spooked_horse|mauling|rat_infestation|moonshine", "animal"),
    (r"injured|stranded|washed_ashore|crashed_wagon|frozen_to_death|drown_murder|"
     r"poisoned|snake_bite|savage_warning|wild_man|trapped_woman", "rescue"),
    (r"kidnap|hostage|prisoner|prison_wagon|bounty_transport|outlaw_transport|escort", "rescue"),
    (r"encounter|approach|friendly_outdoorsman|hunter|gold_panner|naked_swimmer|"
     r"wealthy_couple|fleeing_family|fleeing_trespasser|disabled_beggar|dark_alley_bum", "encounter"),
    (r"town_|domestic_dispute|rowdy_drunks|street_fight|taunting|rally|confrontation|"
     r"intimidation|show_off|piss_pot|peeping_tom|skipping_stones|rifle_practice|"
     r"torch_procession|voice", "town"),
    (r"camp", "camp"),
    (r"arms_deal|booby_trap|consequence|dark_alley_stabber|outlaw_looter|chain_gang|"
     r"del_lobo_posse|laramie_gang_rustling|bronte_patrol|checkpoint|savage_fight|"
     r"savage_aftermath", "crime"),
    (r"lost_|dead_|corpse|burning_bodies|murder|torment|captive|torturing", "crime"),
    (r"attack", "attack"),
    (r"coach|train|wagon", "transport"),
    (r"pickpocket|foot_robbery|locked_safe|treasure", "crime"),
]


def classify_type(name: str) -> str:
    n = name.lower()
    for pat, typ in TYPE_RULES:
        if re.search(pat, n):
            return typ
    return "other"


def strip_strings(line: str) -> str:
    """去掉字符串字面量，避免大括号/冒号误判。"""
    return re.sub(r'"(?:\\.|[^"\\])*"', '""', line)


def find_block_end(lines, start):
    """从 start 行开始，找到第一个 '{' 对应的 '}' 行号。"""
    depth = 0
    seen = False
    for i in range(start, len(lines)):
        s = strip_strings(lines[i])
        for ch in s:
            if ch == "{":
                depth += 1
                seen = True
            elif ch == "}":
                depth -= 1
                if seen and depth == 0:
                    return i
    return len(lines) - 1


def parse_switch(lines, switch_line):
    """解析一个 switch(iLocal_X) 的 case 表。

    返回 dict: var, start, end, cases[{id,line,end,assigns,calls,apis}]
    """
    m = SWITCH_RE.match(lines[switch_line])
    if not m:
        return None
    var = m.group(1)
    end = find_block_end(lines, switch_line)
    # 找到 switch 体起点
    body_start = switch_line
    for i in range(switch_line, min(end, switch_line + 5)):
        if "{" in strip_strings(lines[i]):
            body_start = i
            break
    # 按 depth==1 找 case；case 体内的赋值可能在更深的 if 里，必须照收
    cases = []
    depth = 0
    cur = None
    for i in range(body_start, end + 1):
        raw = lines[i]
        s = strip_strings(raw)
        if depth == 1:
            cm = CASE_RE.match(raw)
            if cm:
                if cur:
                    cur["end"] = i - 1
                cur = {"id": int(cm.group(1)), "line": i, "end": end, "assigns": [], "calls": [], "apis": []}
                cases.append(cur)
                # 本行可能还有 '{'
                for ch in s:
                    if ch == "{":
                        depth += 1
                    elif ch == "}":
                        depth -= 1
                continue
            if DEFAULT_RE.match(raw):
                if cur:
                    cur["end"] = i - 1
                cur = None
                for ch in s:
                    if ch == "{":
                        depth += 1
                    elif ch == "}":
                        depth -= 1
                continue
        if cur:
            for am in ASSIGN_RE.finditer(raw):
                if am.group(1) == var:
                    cur["assigns"].append({"to": int(am.group(2)), "line": i, "op": "="})
            for am in INC_RE.finditer(raw):
                if am.group(1) == var:
                    cur["assigns"].append({"to": None, "line": i, "op": "++"})
            for am in ADD_RE.finditer(raw):
                if am.group(1) == var:
                    cur["assigns"].append({"to": None, "line": i, "op": "+=" + am.group(2)})
            for fm in CALL_RE.finditer(raw):
                cur["calls"].append(fm.group(1))
            for am in API_RE.finditer(raw):
                cur["apis"].append(f"{am.group(1)}::{am.group(2)}")
        for ch in s:
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
    # 去掉空 case 的重复调用
    for c in cases:
        c["calls"] = sorted(set(c["calls"]))
        c["apis"] = sorted(set(c["apis"]))
    return {"var": var, "start": switch_line, "end": end, "cases": cases}


def parse_all_switches(lines):
    out = []
    i = 0
    while i < len(lines):
        if SWITCH_RE.match(lines[i]):
            sw = parse_switch(lines, i)
            if sw and sw["cases"]:
                out.append(sw)
            i = sw["end"] + 1 if sw else i + 1
        else:
            i += 1
    return out


def extract_strings(lines):
    out = []
    for i, l in enumerate(lines):
        for m in STR_RE.finditer(l):
            out.append((i + 1, m.group(1)))
    return out


def _looks_like_model(s: str) -> bool:
    if not s.startswith(MODEL_PREFIXES):
        return False
    if s.startswith("RE_"):
        # RE_ 既可能是 ped 模型，也可能是台词标签/音频场景
        if "_V1_" in s or "_V2_" in s or s.startswith("RE_INTER_"):
            return False
        if s.endswith("_scene") or "_Sounds" in s:
            return False
        return bool(re.search(r"_(MALES|FEMALES|TEENS|BOYS|GIRLS|CHILD|CHILDREN)_\d+", s))
    return True


def classify_strings(strings):
    """把字符串字面量分类；保留顺序、去重。"""
    res = defaultdict(list)
    for line, s in strings:
        if s.startswith("SCRIPT_RE@") or s.lower().startswith("script_re@"):
            res["clip_sets"].append(s)
        elif "@" in s and not s.startswith("RE_"):
            res["anim_scenes"].append(s)
        elif "_OBJ_" in s or s.startswith("RE_INTER_"):
            res["objectives"].append(s)
        elif "HONOR" in s:
            res["honor"].append(s)
        elif s.startswith("WS_"):
            res["world_states"].append(s)
        elif s.startswith("PBL_"):
            res["pbl"].append(s)
        elif _looks_like_model(s):
            res["models"].append(s)
        elif s.startswith(PROP_PREFIXES):
            res["props"].append(s)
        elif s.startswith("BLIP_"):
            res["blips"].append(s)
        elif s.startswith("TASK_"):
            res["tasks"].append(s)
        elif re.fullmatch(r"[A-Z][A-Z0-9_]{2,}", s) and s.count("_") >= 1:
            # 只收“像语音标签”的全大写串，过滤掉普通英文
            if not s.startswith(("SPEECH_PARAMS", "COLOR_", "INPUT_", "ITEMTYPE", "SLOTID", "REL_")):
                res["labels"].append(s)
    # 去重保序
    for k in list(res):
        seen = set()
        vals = []
        for v in res[k]:
            if v not in seen:
                seen.add(v)
                vals.append(v)
        res[k] = vals
    return res


def extract_gxt(lines):
    out = []
    for i, l in enumerate(lines):
        for m in GXT_RE.finditer(l):
            out.append((i + 1, m.group(1)))
    return out


def humanize(name: str) -> str:
    if name.endswith(".c"):
        name = name[:-2]
    s = name[5:] if name.startswith("beat_") else name
    return " ".join(w.capitalize() for w in s.split("_"))


def guess_title(lines, strings, gxt, name):
    """优先：__SCRIPT 开头 sLocal_* = "..." 的可读串；其次文件名。"""
    in_script = False
    for i, l in enumerate(lines):
        if l.startswith("void __SCRIPT()"):
            in_script = True
            continue
        if in_script:
            if l.strip().startswith("while (true)"):
                break
            m = re.search(r'sLocal_\d+\s*=\s*"([^"]+)"', l)
            if m:
                s = m.group(1)
                # 只要“像人读的名字”（带空格、非全大写代码）
                if (not s.startswith(("SCRIPT_", "WS_", "PBL_", "RE_", "PROP_"))
                        and " " in s and not s.isupper() and len(s) > 3):
                    return s
    return humanize(name)


def api_counts(lines):
    c = Counter()
    for l in lines:
        for m in API_RE.finditer(l):
            c[f"{m.group(1)}::{m.group(2)}"] += 1
    groups = Counter()
    for k, v in c.items():
        ns = k.split("::")[0]
        groups[ns] += v
    return c, groups


# ---------------------------------------------------------------- 单文件解析

def parse_one(path):
    name = os.path.basename(path)
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        lines = f.read().splitlines()
    strings = extract_strings(lines)
    cls = classify_strings(strings)
    gxt = extract_gxt(lines)

    switches = parse_all_switches(lines)

    # 外层：__SCRIPT 里 while(true) 后第一个 switch
    outer = None
    script_line = next((i for i, l in enumerate(lines) if l.startswith("void __SCRIPT()")), None)
    if script_line is not None:
        w = next((i for i in range(script_line, len(lines)) if "while (true)" in lines[i]), None)
        if w is not None:
            outer = next((s for s in switches if s["start"] > w), None)
    if outer is None and switches:
        outer = switches[0]

    # 内层：除外层外，按 case 数排序。很多 beat 不止一个状态机
    # （主流程 / 变体选择 / 对话子场景 / 收尾），所以全部保留，取前 6 个。
    inner_candidates = [s for s in switches if outer is None or s["var"] != outer["var"]]
    inner_candidates.sort(key=lambda s: (len(s["cases"]), s["start"]), reverse=True)
    state_machines = []
    seen_sm = set()
    for s in inner_candidates[:10]:
        key = (s["var"], tuple(c["id"] for c in s["cases"]))
        if key in seen_sm:
            continue
        seen_sm.add(key)
        tr = []
        for c in s["cases"]:
            for a in c["assigns"]:
                tr.append({"from": c["id"], "to": a["to"], "op": a.get("op", "="), "line": a["line"]})
        state_machines.append({
            "var": s["var"],
            "line": s["start"] + 1,
            "cases": [c["id"] for c in s["cases"]],
            "sorted_cases": sorted(c["id"] for c in s["cases"]),
            "count": len(s["cases"]),
            "transitions": tr,
        })
        if len(state_machines) >= 6:
            break
    inner = state_machines[0] if state_machines else None

    # 外层转移
    transitions = []
    if outer:
        for c in outer["cases"]:
            for a in c["assigns"]:
                transitions.append({"from": c["id"], "to": a["to"], "op": a.get("op", "="), "line": a["line"]})

    # 清理出口
    term_lines = [i + 1 for i, l in enumerate(lines) if "TERMINATE_THIS_THREAD" in l]
    force_line = next((i + 1 for i, l in enumerate(lines) if "HAS_FORCE_CLEANUP_OCCURRED" in l), None)
    # 入口条件（常见访问器）
    gate_funcs = Counter()
    for l in lines:
        for fn in ("func_55(", "func_56(", "func_295(", "func_94(", "func_119(", "func_2("):
            if fn in l:
                gate_funcs[fn.strip("(")] += 1

    calls, groups = api_counts(lines)
    key_api = {
        "CREATE_PED": calls.get("PED::CREATE_PED", 0),
        "CREATE_OBJECT": calls.get("OBJECT::CREATE_OBJECT", 0) + calls.get("OBJECT::CREATE_OBJECT_NO_OFFSET", 0),
        "CREATE_VEHICLE": sum(v for k, v in calls.items() if k.startswith("VEHICLE::CREATE")),
        "TASK_*": sum(v for k, v in calls.items() if k.startswith("TASK::")),
        "ANIMSCENE::*": groups.get("ANIMSCENE", 0),
        "PLAYER::*": groups.get("PLAYER", 0),
        "HONOR": sum(v for k, v in calls.items() if "HONOR" in k),
        "BLIP": groups.get("BLIP", 0) + groups.get("MAP", 0),
        "INTERIOR::*": groups.get("INTERIOR", 0),
        "PHYSICS::*": groups.get("PHYSICS", 0),
    }

    return {
        "script": name,
        "name": name[:-2],
        "type": classify_type(name),
        "title": guess_title(lines, strings, gxt, name),
        "lines": len(lines),
        "bytes": os.path.getsize(path),
        "clip_sets": cls.get("clip_sets", [])[:6],
        "anim_scenes": cls.get("anim_scenes", [])[:10],
        "models": cls.get("models", [])[:20],
        "props": cls.get("props", [])[:30],
        "pbl": cls.get("pbl", [])[:20],
        "world_states": cls.get("world_states", [])[:10],
        "objectives": cls.get("objectives", [])[:15],
        "honor": cls.get("honor", [])[:40],
        "labels": cls.get("labels", [])[:40],
        "gxt": gxt[:20],
        "outer": {
            "var": outer["var"] if outer else None,
            "line": outer["start"] + 1 if outer else None,
            "cases": [c["id"] for c in outer["cases"]] if outer else [],
        },
        "inner": {
            "var": inner["var"] if inner else None,
            "line": inner["line"] if inner else None,
            "cases": inner["cases"] if inner else [],
            "states": inner["count"] if inner else 0,
        },
        "state_machines": state_machines,
        "outer_transitions": transitions,
        "sub_switches": [
            {"var": s["var"], "line": s["start"] + 1, "cases": [c["id"] for c in s["cases"]]}
            for s in sorted(switches, key=lambda x: -len(x["cases"]))[:4]
        ],
        "terminate_lines": term_lines[:3],
        "force_cleanup_line": force_line,
        "gate_calls": dict(gate_funcs.most_common(6)),
        "api": key_api,
        "api_total": sum(groups.values()),
    }


# ---------------------------------------------------------------- 输出

def write_json(rows, path):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(rows, f, ensure_ascii=False, indent=1)


def write_csv(rows, path):
    cols = [
        "script", "type", "title", "lines", "outer_var", "outer_cases",
        "inner_var", "inner_states", "models", "props", "objectives", "honor",
        "terminate", "api_total",
    ]
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        for r in rows:
            w.writerow({
                "script": r["script"],
                "type": r["type"],
                "title": r["title"],
                "lines": r["lines"],
                "outer_var": r["outer"]["var"] or "",
                "outer_cases": "/".join(map(str, r["outer"]["cases"])),
                "inner_var": r["inner"]["var"] or "",
                "inner_states": r["inner"]["states"],
                "models": len(r.get("models_core", r["models"])),
                "props": len(r.get("props_core", r["props"])),
                "objectives": ";".join(r.get("objectives_core", r["objectives"])[:5]),
                "honor": ";".join(r.get("honor_core", r["honor"])[:3]),
                "terminate": r["terminate_lines"][0] if r["terminate_lines"] else "",
                "api_total": r["api_total"],
            })


def fmt_list(xs, n=6):
    return " · ".join(f"`{x}`" for x in xs[:n]) if xs else "—"


def write_md(rows, path):
    by_type = defaultdict(list)
    for r in rows:
        by_type[r["type"]].append(r)
    out = []
    out.append("# RDR2 环境随机事件（beat_*）全量骨架目录\n")
    out.append("> 由 `tools/parse_beats.py` 自动生成。只抽结构，不翻译逻辑；"
               "`func_N` 是反编译后的通用函数名，语义靠调用点推断。"
               "模型/道具/世界状态已过滤掉跨 beat 复用的样板串（`*_core` 字段；JSON 里保留全量）。\n")
    out.append("## 总览\n")
    out.append(f"- beat 脚本：**{len(rows)}** 个")
    out.append(f"- 总行数：**{sum(r['lines'] for r in rows):,}**")
    out.append("- 类型分布：" + " · ".join(f"{k} {len(v)}" for k, v in sorted(by_type.items(), key=lambda kv: -len(kv[1]))))
    has_outer = sum(1 for r in rows if r["outer"]["var"])
    has_inner = sum(1 for r in rows if r["state_machines"])
    out.append(f"- 有外层 switch：**{has_outer}**；有候选内层状态机：**{has_inner}**")
    out.append(f"- 有 `HAS_FORCE_CLEANUP_OCCURRED`：**{sum(1 for r in rows if r['force_cleanup_line'])}**")
    out.append(f"- 有 `TERMINATE_THIS_THREAD`：**{sum(1 for r in rows if r['terminate_lines'])}**")
    out.append("")
    out.append("## 每个 beat\n")
    for typ in sorted(by_type):
        out.append(f"### 类型：{typ}（{len(by_type[typ])}）\n")
        for r in sorted(by_type[typ], key=lambda x: x["name"]):
            out.append(f"#### `{r['script']}`  — {r['title'] or r['name']}\n")
            out.append(f"- 行数 {r['lines']:,} · API 调用 {r['api_total']:,}")
            out.append(f"- 角色模型：{fmt_list(r.get('models_core', r['models']))}")
            out.append(f"- 道具：{fmt_list(r.get('props_core', r['props']))}")
            out.append(f"- 动画播放列表：{fmt_list(r['pbl'], 8)}")
            out.append(f"- 世界状态：{fmt_list(r.get('world_states_core', r['world_states']))}")
            out.append(f"- 动画场景：{fmt_list(r['anim_scenes'], 4)}")
            out.append(f"- 目标/提示：{fmt_list(r.get('objectives_core', r['objectives']))}")
            out.append(f"- 荣誉：{fmt_list(r.get('honor_core', r['honor']), 4)}")
            ov = r["outer"]
            out.append(f"- 外层 `{ov['var']}`（L{ov['line']}）：{ov['cases']}")
            if r["outer_transitions"]:
                def _e(t):
                    return f"{t['from']}→{t['to'] if t['to'] is not None else t.get('op', '?')}"
                out.append("- 外层转移：" + ", ".join(_e(t) for t in r["outer_transitions"][:14]))
            for sm in r["state_machines"][:3]:
                out.append(f"- 内层候选 `{sm['var']}`（L{sm['line']}）：{sm['count']} 个状态 {sm['cases']}")
                if sm["transitions"]:
                    def _e2(t):
                        return f"{t['from']}→{t['to'] if t['to'] is not None else t.get('op', '?')}"
                    out.append("  - 转移：" + ", ".join(_e2(t) for t in sm["transitions"][:20]))
            out.append(f"- 清理出口：L{r['terminate_lines'][0] if r['terminate_lines'] else '?'}"
                       f" · force_cleanup L{r['force_cleanup_line'] or '?'}")
            out.append(f"- 关键 API：{', '.join(f'{k}={v}' for k, v in r['api'].items() if v)}")
            out.append("")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(out))


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--script-dir", default=SCRIPT_DIR)
    ap.add_argument("--out-dir", default=DEFAULT_OUT)
    ap.add_argument("--only", nargs="*", default=None, help="只解析这些 beat 名（不带 .c）")
    a = ap.parse_args(argv)

    files = sorted(
        os.path.join(a.script_dir, f) for f in os.listdir(a.script_dir)
        if f.startswith("beat_") and f.endswith(".c")
    )
    # 三个纯工具脚本不是事件
    skip = {"beat_diagnostics.c", "beat_layout_editor.c", "beat_author.c"}
    files = [f for f in files if os.path.basename(f) not in skip]
    if a.only:
        want = set(a.only)
        files = [f for f in files if os.path.basename(f)[:-2] in want or os.path.basename(f) in want]

    rows = []
    for idx, p in enumerate(files, 1):
        try:
            rows.append(parse_one(p))
        except Exception as e:
            print(f"[warn] {os.path.basename(p)}: {e}")
        if idx % 20 == 0 or idx == len(files):
            print(f"[beat] {idx}/{len(files)}")

    os.makedirs(a.out_dir, exist_ok=True)

    # 跨 beat 的“样板串”过滤：同一个模型/道具/世界状态/荣誉在大量脚本里出现，
    # 多半是共享枚举表而不是本事件真正用的。保留全量字段，另给 *_core 供阅读。
    n = len(rows)
    for field in ("models", "props", "world_states", "honor", "objectives"):
        df = Counter()
        for r in rows:
            df.update(set(r[field]))
        for r in rows:
            if field == "honor":
                # RE_HONOR_* 是事件级标签，尽管共用也保留；只过滤泛用 HONOR_EVENT_*
                r[field + "_core"] = [x for x in r[field] if x.startswith("RE_HONOR") or df[x] <= max(3, int(n * 0.35))]
            else:
                r[field + "_core"] = [x for x in r[field] if df[x] <= max(3, int(n * 0.35))]

    jp = os.path.join(a.out_dir, "beats_ambient.json")
    cp = os.path.join(a.out_dir, "beats_ambient.csv")
    mp = os.path.join(a.out_dir, "beats_ambient.md")
    write_json(rows, jp)
    write_csv(rows, cp)
    write_md(rows, mp)
    print(f"[done] {len(rows)} beats -> {jp}")
    print(f"[done] -> {cp}")
    print(f"[done] -> {mp}")
    print("[stat] type:", dict(Counter(r["type"] for r in rows)))


if __name__ == "__main__":
    main()
