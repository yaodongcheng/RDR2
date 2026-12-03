# -*- coding: utf-8 -*-
"""批量生成 116 个随机事件的「玩法还原说明」文档。

输入（只读）：
    tools/rdr2_event_names.py（编号/中英名/类型/beat）
    export/story/curated/state_graph_<no>_<beat>_multism.json（114 份）
    export/story/state_graph_<025|050>_multism.json（canonical）
    export/story/speech_by_beat.json（逐调用点台词）
    export/story/beats_dossier_enhanced.json（模型/道具/目标/荣誉/动画场景）
    tools/rdr2_video_map.py（B 站分P）
输出：
    docs/任务与剧情/玩法还原说明/<no>_<cn>.md
    docs/任务与剧情/玩法还原说明/索引.csv
    docs/任务与剧情/玩法还原说明/_模板.md
人工补充放 `_manual/<no>.md`，生成时追加，不直接改生成物。

用法：
    python -X utf8 tools/rdr2_event_gameplay_docs.py
    python -X utf8 tools/rdr2_event_gameplay_docs.py --only 002
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(os.environ.get("RDR2_ROOT") or r"D:/BrainMaker/大镖客2解包分析")
TOOLS = Path(__file__).resolve().parent
OUT = ROOT / "docs" / "任务与剧情" / "玩法还原说明"
MANUAL = OUT / "_manual"
STORY = ROOT / "export" / "story"
CURATED = STORY / "curated"

sys.path.insert(0, str(TOOLS))
import rdr2_event_names as names  # noqa: E402
try:
    import rdr2_video_map as video_map  # noqa: E402
except Exception:
    video_map = None


def clean(s: str) -> str:
    s = str(s or "")
    s = re.sub(r"~z~|~n~", "", s)
    s = re.sub(r"~[a-z]{1,6}(?::[^~]*)?~", "", s)
    return re.sub(r"\s+", " ", s).strip()


def cell(s: str) -> str:
    return clean(s).replace("|", "\\|").replace("\n", " ")


def load_json(p: Path):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return None


def load_graph(no: int, beat: str):
    cands = [
        CURATED / ("state_graph_%03d_%s_multism.json" % (no, beat)),
        STORY / ("state_graph_%03d_multism.json" % no),
        STORY / ("state_graph_%s_multism.json" % beat),
    ]
    for p in cands:
        if p.exists():
            d = load_json(p)
            if d:
                return p, d
    return None, None


def root_machine(graph: dict):
    machines = graph.get("machines") or []
    if not machines:
        return None
    rid = (graph.get("meta") or {}).get("root_machine")
    for m in machines:
        if m.get("id") == rid:
            return m
    return max(machines, key=lambda x: len(x.get("nodes") or []))


# 只在视频/说明里有明确出处的触发条件；其余不猜。
TRIGGER_NOTES = {
    "beat_peeping_tom": [("章节", "第三章触发结束（章节限定）", "视频 P126–P128 简介")],
    "beat_dead_john": [("时间", "“童叟无欺的蛇油”后，24 点触发（章节限定）", "视频 P129 简介")],
    "beat_naked_swimmer": [("前置", "第三章基兰钓鱼任务后触发（章节限定）", "视频 P71 简介")],
    "beat_town_widow": [("行为", "恶意降低荣誉值后，任意城镇触发（行为限定）", "视频 P139 简介")],
    "beat_public_hanging": [("前置", "“瓦伦丁妓女”“赏金猎人”“淹死女人”“受重伤的人”后触发", "视频 P107/P108 简介")],
}


def trigger_rows(ev, graph):
    beat = ev["beat"]
    notes = TRIGGER_NOTES.get(beat, [])
    note_map = {k: (v, s) for k, v, s in notes}
    rows = []
    for k, default in [
        ("区域", "待核"),
        ("位置/刷点", "待核"),
        ("时间窗", "待核"),
        ("章节", "待核"),
        ("概率", "待核"),
        ("冷却", "待核"),
        ("前置", "待核"),
    ]:
        if k in note_map:
            rows.append((k, note_map[k][0], note_map[k][1]))
        else:
            rows.append((k, default, "待核（beat 脚本不含世界调度）"))
    return rows


def dialogue_rows(beat, limit=30):
    sb = load_json(STORY / "speech_by_beat.json") or {}
    row = (sb.get("beats") or {}).get(beat) or {}
    calls = row.get("calls") or []
    seen = set()
    out = []
    for c in calls:
        zh = clean(c.get("zh"))
        if not zh:
            continue
        nodes = c.get("nodes") or []
        node_key = ",".join("%s.%s" % (n.get("m"), n.get("n")) for n in nodes[:2])
        key = (zh, (c.get("names") or [""])[0], c.get("branch") or "", node_key)
        if key in seen:
            continue
        seen.add(key)
        out.append({
            "line": c.get("line"),
            "who": c.get("who") or c.get("owner") or "",
            "name": (c.get("names") or [""])[0] if (c.get("names") or []) else "",
            "zh": zh,
            "en": clean(c.get("en")),
            "src": c.get("src") or "",
            "score": c.get("score") or "",
            "bank": c.get("bank") or "",
            "branch": c.get("branch") or "",
            "ctx": c.get("ctx") or "",
            "nodes": nodes,
        })
    return row.get("counts") or {}, out, limit


def edge_label(e, node_map):
    """把源码里通用的“改为 N”换成目标阶段标题；仍保留源码行在 source。"""
    lab = clean(e.get("label") or e.get("condition"))
    to = str(e.get("to"))
    if not lab or re.fullmatch(r"改为\s*-?\d+", lab) or lab == "写 %s" % to:
        title = node_map.get(to) or ("进入 " + to)
        return re.sub(r"^\d+\s+", "", title)
    return re.sub(r"^改为\s*", "", lab)


def filter_models(models):
    out = []
    for m in models or []:
        if not m or m.startswith("CS_") or m.startswith("MP_"):
            continue
        if m not in out:
            out.append(m)
    return out[:8]


def event_json(ev, graph, root, dlg):
    stages = []
    node_map = {str(n.get("id")): clean(n.get("title")) for n in (root.get("nodes") or [])} if root else {}
    if root:
        for n in (root.get("nodes") or [])[:10]:
            nid = str(n.get("id"))
            title = clean(n.get("title")) or ("%s.%s" % (root.get("id"), nid))
            details = [clean(x) for x in (n.get("details") or []) if clean(x)]
            exits = []
            seen = set()
            for e in root.get("edges") or []:
                if str(e.get("from")) == nid:
                    to = str(e.get("to"))
                    lab = edge_label(e, node_map)
                    key = (to, lab)
                    if key in seen:
                        continue
                    seen.add(key)
                    exits.append({
                        "to": to,
                        "label": lab,
                        "source": e.get("source") or "",
                    })
            stages.append({
                "id": nid,
                "name": title,
                "wait": details[0] if details else "",
                "exits": exits[:5],
            })
    choices = []
    for f in (graph.get("meta") or {}).get("forks") or []:
        choices.append({
            "from": f.get("at"),
            "to": f.get("to"),
            "label": clean(f.get("label")),
            "source": f.get("line") or "",
        })
    actors = []
    dossier = load_json(STORY / "beats_dossier_enhanced.json") or []
    d = next((x for x in dossier if x.get("name") == ev["beat"]), {})
    for m in filter_models(d.get("models_core") or []):
        actors.append({"role": "model", "name": m})
    obj = {
        "event_id": "re_%03d_%s" % (ev["no"], ev["beat"].replace("beat_", "")),
        "type": ev["type"],
        "source": {
            "beat": ev["beat"],
            "script": "大镖客2随机事件分析/01_原材料/01_游戏脚本/%s.c" % ev["beat"],
        },
        "trigger": {
            "region_tags": [],
            "position": None,
            "time_window": None,
            "chapter": None,
            "chance": None,
            "cooldown_s": None,
            "prerequisites": [],
            "note": "RDR2 世界调度不在 beat 脚本内；未知字段保持 null + 待核",
        },
        "actors": actors,
        "props": (d.get("props_core") or [])[:8],
        "stages": stages,
        "choices": choices[:8],
        "outcomes": {
            "honor": (d.get("honor_core") or [])[:6],
            "objectives": (d.get("objectives_core") or [])[:6],
        },
        "assets": {
            "anim_scenes": (d.get("anim_scenes") or [])[:6],
            "speech_names": [x["name"] for x in dlg if x["name"]][:10],
            "audio_banks": sorted({x["bank"] for x in dlg if x["bank"]})[:6],
        },
        "cleanup": ["delete prompts", "release actors", "clear blips", "restore player control"],
        "status": "auto_draft",
    }
    return obj


def emit_stage_table(A, machine, limit=12):
    node_map = {str(n.get("id")): clean(n.get("title")) for n in (machine.get("nodes") or [])}
    A("| 阶段 | 玩家看到/能做 | 出口 |")
    A("|---|---|---|")
    for n in (machine.get("nodes") or [])[:limit]:
        nid = str(n.get("id"))
        title = clean(n.get("title")) or ("%s.%s" % (machine.get("id"), nid))
        details = "; ".join(clean(x) for x in (n.get("details") or [])[:3] if clean(x))
        exits = []
        seen = set()
        for e in machine.get("edges") or []:
            if str(e.get("from")) == nid:
                to = str(e.get("to"))
                lab = edge_label(e, node_map)
                key = (to, lab)
                if key in seen:
                    continue
                seen.add(key)
                exits.append("%s→%s %s" % (nid, to, lab))
        A("| %s | %s | %s |" % (cell(title), cell(details or "—"), cell("; ".join(exits[:3]) or "—")))
    A("")


def build_doc(ev, graph_path, graph, dlg_counts, dlg, manual):
    no = ev["no"]
    beat = ev["beat"]
    root = root_machine(graph) if graph else None
    meta = (graph or {}).get("meta") or {}
    counts = meta.get("counts") or {}
    total = dlg_counts.get("total") or len(dlg)
    zh = dlg_counts.get("zh") or len(dlg)
    pages = video_map.pages_for(beat) if video_map else []
    vtxt = "、".join("P%d《%s》" % (p["page"], p["title"]) for p in pages) or "视频未覆盖"
    status = "人工补充" if manual else "自动草案"
    display_cn = ev["cn"] + ("（%s）" % ev["alias"] if ev.get("alias") else "")
    graph_status = "curated" if graph_path and "curated" in str(graph_path) else ("canonical" if graph_path else "无")
    L = []
    A = L.append
    A("# %03d %s · 玩法还原说明" % (no, display_cn))
    A("")
    A("> **文档状态**：%s（生成器批量稿，未逐条演出审阅；%s）  " % (
        status, "人工补充见 §9" if manual else "人工补充待补：`_manual/%03d.md`" % no))
    A("> **类型**：%s ｜ **beat**：`%s` ｜ **源码**：`%s.c`  " % (ev["type"], beat, beat))
    A("> **图**：`%s`（%s 机 / %s 节点 / %s 边）  " % (
        graph_path.name if graph_path else "—", counts.get("machines", "—"),
        counts.get("nodes", "—"), counts.get("edges", "—")))
    A("> **对白**：%s / %s 个调用点有中文 ｜ **视频**：%s" % (zh, total, vtxt))
    A("")
    A("## 0. 速览")
    A("")
    A(clean(meta.get("intro")) or "（该事件暂无人工玩法简介；见 §3 状态机与 §5 对白。）")
    A("")
    if pages:
        A("视频对照：")
        for p in pages:
            A("- [B站 P%d《%s》](%s)（%s / %s）" % (p["page"], p["title"], p["url"], p["relation"], p["confidence"]))
        A("")
    A("## 1. 触发与前置")
    A("")
    A("| 项 | 值 | 证据 |")
    A("|---|---|---|")
    for k, v, s in trigger_rows(ev, graph):
        A("| %s | %s | %s |" % (k, cell(v), cell(s)))
    A("")
    A("> RDR2 的刷点/概率/时间窗通常在 world/region 调度，不在 `beat_*.c` 里；上表 `待核` 字段不要用默认值硬填。")
    A("")
    A("## 2. 参与者与资产")
    A("")
    dossier = load_json(STORY / "beats_dossier_enhanced.json") or []
    d = next((x for x in dossier if x.get("name") == beat), {})
    A("| 类别 | 内容 |")
    A("|---|---|")
    A("| 模型（核心） | %s |" % (", ".join("`%s`" % x for x in filter_models(d.get("models_core") or [])) or "—"))
    A("| 道具（核心） | %s |" % (", ".join("`%s`" % x for x in (d.get("props_core") or [])[:10]) or "—"))
    A("| 动画场景 | %s |" % (", ".join("`%s`" % x for x in (d.get("anim_scenes") or [])[:6]) or "—"))
    A("| 目标/提示 | %s |" % (", ".join("`%s`" % x for x in (d.get("objectives_core") or [])[:8]) or "—"))
    A("| 荣誉记账 | %s |" % (", ".join("`%s`" % x for x in (d.get("honor_core") or [])[:8]) or "—"))
    A("")
    A("## 3. 玩家流程（源码阶段）")
    A("")
    if root:
        A("根机：`%s`（%s）" % (root.get("id"), root.get("var") or "—"))
        A("")
        emit_stage_table(A, root, 12)
    else:
        A("（无多状态机 JSON；按 dossier 的 state_machines 或源码补。）")
        A("")
    machines = graph.get("machines") or []
    if machines:
        A("**机器索引**（根机不一定是主事件机；节点最多的机通常才是主玩法）：")
        A("")
        A("| 机 | 变量 | 角色 | 节点 | 边 | 父机 |")
        A("|---|---|---|---:|---:|---|")
        for m in machines:
            A("| %s | `%s` | %s | %d | %d | %s |" % (
                m.get("id"), m.get("var") or "—", m.get("role") or "—",
                len(m.get("nodes") or []), len(m.get("edges") or []),
                (m.get("parent") or "—") + (("." + str(m.get("parent_state"))) if m.get("parent_state") else "")))
        A("")
        big = max(machines, key=lambda x: len(x.get("nodes") or []))
        if root and big.get("id") != root.get("id"):
            A("> 根机是 `%s`，但节点最多的是 `%s`（%s 节点）；先看 `%s` 的主事件流程，再回根机看外层阶段。"
              % (root.get("id"), big.get("id"), len(big.get("nodes") or []), big.get("id")))
            A("")
            A("主事件机 `%s` 的阶段：" % big.get("id"))
            A("")
            emit_stage_table(A, big, 12)
            A("")
    forks = meta.get("forks") or []
    if forks:
        A("**关键分支（人工 overlay）**：")
        A("")
        A("| 从 | 到 | 条件/玩家动作 | 源码行 |")
        A("|---|---|---|---|")
        for f in forks[:12]:
            A("| %s | %s | %s | `%s` |" % (cell(f.get("at")), cell(f.get("to")), cell(f.get("label")), cell(f.get("line"))))
        A("")
    A("## 4. 选择与结果")
    A("")
    A("| 项 | 内容 |")
    A("|---|---|")
    A("| 选择 | %s |" % (cell("；".join(f.get("label", "") for f in forks[:6])) or "待核"))
    A("| 荣誉 | %s |" % (cell(", ".join((d.get("honor_core") or [])[:8])) or "待核"))
    A("| 目标 | %s |" % (cell(", ".join((d.get("objectives_core") or [])[:8])) or "待核"))
    A("")
    A("> 结果按源码独立分支列；不要编 `DEAD > LOOTED > LEFT` 这类优先级。")
    A("")
    A("## 5. 对白")
    A("")
    if dlg:
        sc = Counter()
        for x in dlg:
            s = x["src"]
            if "逐条" in s or "分类表" in s:
                sc["逐条实证"] += 1
            elif "映射" in s:
                sc["映射直出"] += 1
            elif "ASR" in s:
                sc["ASR 补匹配"] += 1
            else:
                sc["其他"] += 1
        A("> **对白可信度**：逐条实证 %d ｜ 映射直出 %d ｜ ASR 补匹配 %d ｜ 其他 %d。`ASR 补匹配` 的中文/英文可能匹配错，条件和文本要再用视频/AWC 复核；本表不把 ASR 行当定稿。"
          % (sc["逐条实证"], sc["映射直出"], sc["ASR 补匹配"], sc["其他"]))
        A("")
        A("| 行 | 触发（节点/分支） | 说话人 | speech name | 中文 | 英文 | 来源 |")
        A("|---:|---|---|---|---|---|---|")
        for x in dlg[:30]:
            nodes = x.get("nodes") or []
            if nodes:
                n0 = nodes[0]
                ntitle = re.sub(r"^\d+\s+", "", clean(n0.get("title")))
                trig = "%s.%s %s" % (n0.get("m"), n0.get("n"), ntitle)
                if len(nodes) > 1:
                    trig += " +%d" % (len(nodes) - 1)
            else:
                trig = x.get("branch") or x.get("ctx") or "待核"
            if x.get("branch") and not str(x.get("branch")).startswith("case "):
                trig += "（" + x["branch"][:40] + "）"
            src = x["src"] + ((" / " + x["score"]) if x.get("score") else "")
            A("| %s | %s | %s | `%s` | %s | %s | %s |" % (
                x["line"], cell(trig[:70]), cell(x["who"]), cell(x["name"]),
                cell(x["zh"]), cell(x["en"]), cell(src)))
        A("")
        if len(dlg) > 30:
            A("> 仅列前 30 条；完整 %d 条见 `export/story/speech_by_beat.json` 的 `%s`。" % (len(dlg), beat))
            A("")
    else:
        A("该事件在 `speech_by_beat.json` 里没有中文台词；通用 bark 可能在 ped 语音库，见 §7。")
        A("")
    A("## 6. 给其他引擎的实现底稿")
    A("")
    A("### 6.1 事件定义 JSON（草案）")
    A("")
    A("```json")
    A(json.dumps(event_json(ev, graph or {}, root, dlg), ensure_ascii=False, indent=2))
    A("```")
    A("")
    A("### 6.2 实现顺序")
    A("")
    A("1. **触发器**：按 §1 的已知条件建区域/刷点；未知字段先留空，不要硬编码概率。")
    A("2. **角色/道具**：按 §2 的模型、道具、动画场景准备资产；缺资源用占位并在 §7 记录。")
    A("3. **状态机**：按 §3 的阶段建 `EventInstance.state`；每个阶段写“在等什么/出口/超时”。")
    A("4. **交互**：有选项时用 lock-on prompt（POS/NEG），物品条件与动作分开；按键后交给状态机。")
    A("5. **演出/音频**：anim scene 可替换，但保留进入/退出/打断窗口；语音/字幕用自己的 line_id，保留中英文。")
    A("6. **结果/清理**：荣誉/奖励/关系/通缉按 §4 独立记账；清理 prompt/blip/actor/控制权，写冷却。")
    A("")
    A("### 6.3 验收")
    A("")
    A("- [ ] 正常路径完整：触发 → 看到 → 交互 → 结果 → 清理")
    A("- [ ] 每个分支/失败/超时都走一遍")
    A("- [ ] 读档不重复刷、不卡状态")
    A("- [ ] 缺语音/缺动画的降级路径")
    A("- [ ] 清理后无残留 prompt/blip/actor")
    A("")
    A("## 7. 未决项")
    A("")
    A("- 触发器：多数字段 `待核`；需要 world/region 调度数据或视频/实测确认。")
    A("- 对白：%s / %s 个调用点有中文；通用 bark 可能不在 `speech_by_beat`。" % (zh, total))
    A("- 图：%s；`自动草案` 的节点/边需按源码/视频复核。" % graph_status)
    A("- 演出：anim scene 的具体时长/打断点未在本稿逐条测量。")
    A("")
    A("## 8. 证据与链接")
    A("")
    A("- 源码：`大镖客2随机事件分析/01_原材料/01_游戏脚本/%s.c`" % beat)
    if graph_path:
        try:
            gref = graph_path.relative_to(ROOT).as_posix()
        except ValueError:
            gref = graph_path.name
    else:
        gref = "—"
    A("- 状态机：`%s`" % gref)
    A("- 台词：`export/story/speech_by_beat.json` → `%s`" % beat)
    A("- 工作标准：`docs/随机事件文档_工作标准.md`；通用架构：`README.md`")
    A("")
    if manual:
        A("## 9. 人工补充")
        A("")
        A(manual.strip())
        A("")
    return "\n".join(L) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="", help="只生成一个编号，如 002")
    args = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    MANUAL.mkdir(parents=True, exist_ok=True)
    rows = []
    for ev in names.EVENTS:
        if args.only and ("%03d" % ev["no"]) != args.only:
            continue
        graph_path, graph = load_graph(ev["no"], ev["beat"])
        dlg_counts, dlg, _ = dialogue_rows(ev["beat"])
        manual_path = MANUAL / ("%03d.md" % ev["no"])
        manual = manual_path.read_text(encoding="utf-8") if manual_path.exists() else ""
        text = build_doc(ev, graph_path, graph or {}, dlg_counts, dlg, manual)
        out = OUT / ("%03d_%s.md" % (ev["no"], ev["cn"]))
        out.write_text(text, encoding="utf-8")
        pages = video_map.pages_for(ev["beat"]) if video_map else []
        rows.append({
            "no": "%03d" % ev["no"],
            "cn": ev["cn"],
            "alias": ev.get("alias", ""),
            "en": ev["en"],
            "type": ev["type"],
            "beat": ev["beat"],
            "doc": out.name,
            "graph": graph_path.name if graph_path else "",
            "graph_status": "curated" if graph_path and "curated" in str(graph_path) else ("canonical" if graph_path else "无"),
            "dialogue_zh": dlg_counts.get("zh", 0),
            "dialogue_total": dlg_counts.get("total", 0),
            "video": "/".join("P%d" % p["page"] for p in pages),
            "status": "人工补充" if manual else "自动草案",
        })
        print("[doc] %03d %s" % (ev["no"], ev["cn"]), flush=True)
    if not args.only:
        with open(OUT / "索引.csv", "w", encoding="utf-8-sig", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)
    print("done", len(rows), "docs ->", OUT, flush=True)


if __name__ == "__main__":
    main()