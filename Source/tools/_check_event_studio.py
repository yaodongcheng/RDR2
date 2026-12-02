#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""统一工作台静态体检（可选连正在跑的服务做接口验收）。

⚠️ 已过期（2026-12-02）：PNG 静态图与单机 JSON 模式已下线，
   116 个事件统一走多状态机（curated 114 + 025/050 canonical），
   本脚本第 6 项及 PNG / graph_json / graph_multism 相关断言**未同步**，
   现在跑会报一堆 FAIL。需要体检请以
   `tools/_check_state_graph_quality.py` + `rdr2_state_graph_multism.validate` 为准，
   或按新口径重写本脚本后再用。

    python -X utf8 tools/_check_event_studio.py
    python -X utf8 tools/_check_event_studio.py --url http://127.0.0.1:8792

检查项：
  1. 外壳存在，四个 tab / 四个 pane / 台词 API / 台词一览 API / iframe / 状态机 select 都在；
  2. 脚本阅读器 shell 与 export/script_viewer/index.html 同哈希（改 shell 必须重建）；
  3. embed 模式隐藏自己的标题/事件选择器，并有 parent.postMessage 同步；
  4. manifest.js 仍是 119 条（116 事件 + 3 工具）；
  5. 状态机 JSON 校验 PASS，export/story 耐久副本存在且同哈希（若源还在）；
  6. 116 张 sm_NNN.png 齐全；  ← 已下线（PNG 归档在 _scratch/archive/）
  7. tools/README.md 已登记两个新工具；
  8. 给了 --url 时：health / events / graph / speech / dialogue / static / 404 / 403 全部实测。

退出码 1 = 有硬错误。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

ROOT = Path(os.environ.get("RDR2_ROOT") or r"D:/BrainMaker/大镖客2解包分析")
TOOLS = Path(__file__).resolve().parent
SHELL = TOOLS / "rdr2_event_studio_shell.html"
SCRIPT_SHELL = TOOLS / "rdr2_script_viewer_shell.html"
SCRIPT_INDEX = ROOT / "export" / "script_viewer" / "index.html"
MANIFEST = ROOT / "export" / "script_viewer" / "manifest.js"
GRAPH_JSON = ROOT / "_scratch" / "state_graphs_20261127" / "state_graph.json"
STABLE_JSON = ROOT / "export" / "story" / "state_graph_050.json"
PNG_DIR = ROOT / "大镖客2随机事件分析" / "03_成品" / "状态图"
TOOLS_README = TOOLS / "README.md"

FAILS: list[str] = []
PASSES: list[str] = []


def ok(label: str, cond: bool, detail: str = "") -> None:
    (PASSES if cond else FAILS).append(label + (f" :: {detail}" if detail and not cond else ""))
    print(("PASS " if cond else "FAIL ") + label + (f"  [{detail}]" if detail else ""), flush=True)


def sha16(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()[:16] if path.exists() else ""


def http(url: str, timeout=30):
    req = urllib.request.Request(url, headers={"Cache-Control": "no-cache"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.headers.get("Content-Type", ""), r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.headers.get("Content-Type", ""), e.read()


def check_static() -> None:
    ok("外壳存在", SHELL.exists(), str(SHELL))
    if not SHELL.exists():
        return
    shell = SHELL.read_text(encoding="utf-8")
    for marker in (
        'data-tab="dialogue"', 'data-tab="script"', 'data-tab="graph"', 'data-tab="speech"',
        'id="pane-dialogue"', 'id="pane-script"', 'id="pane-graph"', 'id="pane-speech"',
        "/api/dialogue/search", "/script/index.html?embed=1", "/api/speech",
        "renderSpeech", "speech_by_beat.json",
        'g[data-node]', "state.graphMode", "renderGraphJSON", "renderGraphPNG",
        'id="gr-render"', "switchGraphMode", 'data-mode="multism"',
    ):
        ok(f"外壳含 {marker}", marker in shell)

    ok("脚本阅读器 shell 存在", SCRIPT_SHELL.exists(), str(SCRIPT_SHELL))
    ok("脚本阅读器 index 存在", SCRIPT_INDEX.exists(), str(SCRIPT_INDEX))
    if SCRIPT_SHELL.exists() and SCRIPT_INDEX.exists():
        same = sha16(SCRIPT_SHELL) == sha16(SCRIPT_INDEX)
        ok("阅读器 shell == index（改 shell 后已重建）", same,
           f"{sha16(SCRIPT_SHELL)} vs {sha16(SCRIPT_INDEX)}")
        ssh = SCRIPT_SHELL.read_text(encoding="utf-8")
        ok("embed 模式隐藏标题", "html.embed #title{display:none}" in ssh)
        ok("embed 模式隐藏重复事件选择器", "html.embed #pickwrap,html.embed #prev,html.embed #next{display:none}" in ssh)
        ok("iframe 同步当前事件", "rdr2-studio:beat" in ssh and "parent.postMessage" in ssh)

    ok("manifest.js 存在", MANIFEST.exists(), str(MANIFEST))
    if MANIFEST.exists():
        text = MANIFEST.read_text(encoding="utf-8", errors="replace")
        try:
            rows = json.loads(text.split("=", 1)[1].strip().rstrip(";"))
        except Exception as exc:
            rows = []
            ok("manifest.js 可解析", False, str(exc))
        if rows:
            events = [r for r in rows if r.get("no")]
            tools = [r for r in rows if not r.get("no")]
            ok("manifest 116 事件", len(events) == 116, f"{len(events)}")
            ok("manifest 3 工具", len(tools) == 3, f"{len(tools)}")

    import rdr2_state_graph as graph_tool
    ok("状态机 JSON 存在", GRAPH_JSON.exists(), str(GRAPH_JSON))
    if GRAPH_JSON.exists():
        data = json.loads(GRAPH_JSON.read_text(encoding="utf-8"))
        errs = graph_tool.validate(data)
        ok("状态机 JSON 校验", not errs, "；".join(errs))
        counts = (data.get("meta") or {}).get("counts") or {}
        ok("状态机计数 17/25/3",
           counts.get("states") == 17 and counts.get("state_edges") == 25 and counts.get("monitors") == 3,
           str(counts))
        ok("状态机耐久副本存在", STABLE_JSON.exists(), str(STABLE_JSON))
        if STABLE_JSON.exists():
            ok("状态机耐久副本同哈希", sha16(STABLE_JSON) == sha16(GRAPH_JSON),
               f"{sha16(STABLE_JSON)} vs {sha16(GRAPH_JSON)}")

    pngs = [PNG_DIR / f"sm_{i:03d}.png" for i in range(1, 117)]
    missing = [p.name for p in pngs if not p.exists()]
    ok("116 张静态图齐全", not missing, "缺：" + ",".join(missing[:8]))
    if not missing:
        small = [p.name for p in pngs if p.stat().st_size < 20_000]
        ok("静态图大小正常（>20KB）", not small, "过小：" + ",".join(small[:8]))

    if TOOLS_README.exists():
        text = TOOLS_README.read_text(encoding="utf-8", errors="replace")
        ok("tools/README 登记 rdr2_event_studio.py", "rdr2_event_studio.py" in text)
        ok("tools/README 登记 rdr2_state_graph.py", "rdr2_state_graph.py" in text)
        ok("tools/README 登记 rdr2_state_diagram_023.py", "rdr2_state_diagram_023.py" in text)
        ok("tools/README 登记 rdr2_state_graph_023.py", "rdr2_state_graph_023.py" in text)
    ok("工作台说明文档存在",
       (ROOT / "docs" / "任务与剧情" / "RDR2_随机事件工作台.md").exists())

    # 023：JSON 状态机（正规路径）+ 静态 PNG 仅作兜底
    json023 = ROOT / "export" / "story" / "state_graph_023.json"
    ok("023 JSON 存在", json023.exists(), str(json023))
    if json023.exists():
        data = json.loads(json023.read_text(encoding="utf-8"))
        errs = graph_tool.validate(data)
        ok("023 JSON 校验", not errs, "；".join(errs))
        counts = (data.get("meta") or {}).get("counts") or {}
        ok("023 JSON 12 状态 / 13 边 / 0 监视器",
           counts.get("states") == 12 and counts.get("state_edges") == 13 and counts.get("monitors") == 0,
           str(counts))
        ok("023 JSON 14 节点（含 EXT/DEFAULT）", len(data.get("nodes") or []) == 14,
           str(len(data.get("nodes") or [])))
        ok("023 JSON 13 边", len(data.get("edges") or []) == 13,
           str(len(data.get("edges") or [])))
        ok("023 JSON 有渲染布局",
           (data.get("meta") or {}).get("event") in graph_tool.LAYOUTS,
           str((data.get("meta") or {}).get("event")))
        bad_names = [n.get("title", "") for n in data.get("nodes") or []
                     if any(x in n.get("title", "") for x in ("赋值目标", "写入", "目标状态", "分支入口"))
                     and "待核" not in n.get("title", "")]
        bad_names += [e.get("label", "") for e in data.get("edges") or []
                      if e.get("label", "").startswith("选 ") or "×" in e.get("label", "")
                      or "外部写" in e.get("label", "")]
        ok("023 节点/边名玩法化", not bad_names, "；".join(bad_names[:5]))
        notes_text = "\n".join((data.get("meta") or {}).get("notes") or [])
        ok("023 标注分析标签/非源码", any(x in notes_text for x in ("人工解读", "非源码", "分析标签")),
           notes_text[:80])
        e414 = next((e for e in data.get("edges") or []
                     if e.get("from") == "4" and e.get("to") == "14"), None)
        ok("023 4→14 是逃跑/行凶完成路径",
           bool(e414) and ("逃跑" in (e414.get("label") or "") or "变体" in (e414.get("label") or ""))
           and "L2387" in (e414.get("source") or "") and "L2399" in (e414.get("source") or ""),
           str(e414 and {k: e414.get(k) for k in ("label", "source")}))
        out_8_13 = [(e.get("from"), e.get("to")) for e in data.get("edges") or []
                    if e.get("from") in ("8", "9", "10", "11", "12", "13")]
        ok("023 8–13 无直接出边（本变量终点）", not out_8_13, str(out_8_13))

    # 050 多状态机 JSON（2026-11-30 源码账本）：10 机 / 79 节点 / 78 机内边 / 19 跨机记录
    json050m = ROOT / "export" / "story" / "state_graph_050_multism.json"
    ok("050 多状态机 JSON 存在", json050m.exists(), str(json050m))
    if json050m.exists():
        data = json.loads(json050m.read_text(encoding="utf-8"))
        counts = (data.get("meta") or {}).get("counts") or {}
        ok("050 多状态机 10 机 / 79 节点 / 78 边 / 19 跨机边",
           counts.get("machines") == 10 and counts.get("nodes") == 79
           and counts.get("edges") == 78 and counts.get("cross_edges") == 19,
           str(counts))
        m4 = next((m for m in data.get("machines") or [] if m.get("id") == "M4"), None)
        ok("050 多状态机 M4 parent=M1 / parent_state=4",
           bool(m4) and m4.get("parent") == "M1" and str(m4.get("parent_state")) == "4",
           str(m4 and {k: m4.get(k) for k in ("parent", "parent_state")}))

    # 023 源数据：主 switch 19 + 外部 5 = 24；行号回源
    import rdr2_state_diagram_023 as fix023
    try:
        trans = fix023.load_transitions()
        main_writes, external, _sw = fix023.load_source_writes()
        mapped = fix023.pair_lines(trans, main_writes)
        pairs = {(int(t["from"]), int(t["to"])) for t in mapped}
        ok("023 主 switch 19 次写入", len(main_writes) == 19, str(len(main_writes)))
        ok("023 外部写入 5 次", len(external) == 5, str(len(external)))
        ok("023 主 switch 10 条不同边", len(pairs) == 10, str(len(pairs)))
        ext = {int(w["to"]) for w in external}
        ok("023 外部目标 {7,12,14}", ext == {7, 12, 14}, str(sorted(ext)))
        for t in mapped:
            line = fix023.SOURCE.read_text(encoding="utf-8", errors="replace").splitlines()[t["line"] - 1]
            if f"iLocal_647 = {t['to']}" not in line:
                ok(f"023 行号回源 L{t['line']}", False, line.strip())
                break
        else:
            ok("023 19 个行号逐行回源码", True)
    except Exception as exc:
        ok("023 源数据可读", False, str(exc))
    png023 = PNG_DIR / "sm_023.png"
    ok("023 成品图已替换", png023.exists() and png023.stat().st_size > 100_000,
       f"{png023.stat().st_size if png023.exists() else 0} bytes")
    for index in (ROOT / "export" / "book_all" / "状态图索引.csv",
                  ROOT / "大镖客2随机事件分析" / "02_解析过程" / "中间产物" / "状态图索引.csv"):
        if index.exists():
            import csv as _csv
            with index.open(encoding="utf-8-sig", newline="") as fh:
                row = next((r for r in _csv.DictReader(fh) if r.get("no") == "23"), None)
            ok(f"023 索引行 12 状态 / 13 边（{index.parent}）",
               bool(row) and row.get("states") == "12" and row.get("edges") == "13",
               str(row and {k: row.get(k) for k in ("states", "edges")}))


def check_live(url: str) -> None:
    base = url.rstrip("/")
    st, ct, raw = http(base + "/api/health")
    ok("GET /api/health 200 JSON", st == 200 and "json" in ct, f"{st} {ct}")
    if st == 200:
        h = json.loads(raw)
        ok("health events=116", h.get("events") == 116, str(h.get("events")))
        ok("health yldb=317323", h.get("yldb_rows") == 317323, str(h.get("yldb_rows")))
        ok("health OCR=2734", h.get("ocr_rows") == 2734, str(h.get("ocr_rows")))
        ok("health graph_json=2", h.get("graph_json") == 2, str(h.get("graph_json")))
        ok("health graph_multism=2", h.get("graph_multism") == 2, str(h.get("graph_multism")))
        ok("health graph_png=116", h.get("graph_png") == 116, str(h.get("graph_png")))
        ok("health shell 哈希一致", h.get("shell_sha16") == sha16(SHELL),
           f"{h.get('shell_sha16')} vs {sha16(SHELL)}")
        ok("health script index 哈希一致", h.get("script_index_sha16") == sha16(SCRIPT_INDEX),
           f"{h.get('script_index_sha16')} vs {sha16(SCRIPT_INDEX)}")

    st, ct, raw = http(base + "/api/events")
    ok("GET /api/events 200", st == 200, str(st))
    if st == 200:
        data = json.loads(raw)
        ok("events=116", len(data.get("events") or []) == 116, str(len(data.get("events") or [])))
        ok("tools=3", len(data.get("tools") or []) == 3, str(len(data.get("tools") or [])))
        first = (data.get("events") or [{}])[0]
        ok("事件 001 中文名", first.get("cn") == "野兽袭击", str(first.get("cn")))
        ev023 = next((e for e in data.get("events") or [] if e.get("beat") == "beat_dark_alley_stabber"), None)
        ok("023 event_list 标 JSON", bool(ev023) and ev023.get("has_json") is True
           and ev023.get("mode") == "json",
           str(ev023 and {k: ev023.get(k) for k in ("has_json", "mode")}))
        ok("023 event_list 标多状态机", bool(ev023) and ev023.get("has_multism") is True,
           str(ev023 and ev023.get("has_multism")))

    st, ct, raw = http(base + "/api/graph?beat=beat_injured_rider")
    ok("GET /api/graph 050 200", st == 200, str(st))
    if st == 200:
        g = json.loads(raw)
        ok("050 是 JSON 模式", g.get("mode") == "json", str(g.get("mode")))
        ok("050 计数 17/25/3",
           g.get("counts") == {"states": 17, "edges": 25, "monitors": 3}, str(g.get("counts")))
        ok("050 SVG 非空", len(g.get("svg") or "") > 20_000, str(len(g.get("svg") or "")))
        ok("050 SVG 有 23 个节点", (g.get("svg") or "").count('data-node="') == 23,
           str((g.get("svg") or "").count('data-node="')))
        ok("050 SVG 有 26 条渲染边", (g.get("svg") or "").count('data-edge="') == 26,
           str((g.get("svg") or "").count('data-edge="')))

    st, ct, raw = http(base + "/api/graph?beat=beat_wilderness_hanging")
    ok("GET /api/graph 116 200", st == 200, str(st))
    if st == 200:
        g = json.loads(raw)
        ok("116 是 PNG 模式", g.get("mode") == "png", str(g.get("mode")))
        ok("116 PNG 路径正确", g.get("png") == "/graph/png/sm_116.png", str(g.get("png")))

    st, ct, raw = http(base + "/api/graph?beat=beat_animal_attack")
    if st == 200:
        g = json.loads(raw)
        ok("001 是 PNG 模式", g.get("mode") == "png" and g.get("png") == "/graph/png/sm_001.png",
           f"{g.get('mode')} {g.get('png')}")
        ok("001 有完整性警告", "旧批静态图只画了" in (g.get("note") or ""), str(g.get("note"))[:80])
        src = g.get("source") or {}
        ok("001 源码 16 条赋值", src.get("base_edge_count") == 16, str(src.get("base_edge_count")))

    st, ct, raw = http(base + "/api/graph?beat=beat_dark_alley_stabber")
    if st == 200:
        g = json.loads(raw)
        ok("023 是 JSON 模式", g.get("mode") == "json", str(g.get("mode")))
        ok("023 计数 12/13/0", g.get("counts") == {"states": 12, "edges": 13, "monitors": 0},
           str(g.get("counts")))
        ok("023 data 14 节点", len((g.get("data") or {}).get("nodes") or []) == 14,
           str(len((g.get("data") or {}).get("nodes") or [])))
        ok("023 data 13 边", len((g.get("data") or {}).get("edges") or []) == 13,
           str(len((g.get("data") or {}).get("edges") or [])))
        ok("023 SVG 14 节点", (g.get("svg") or "").count('data-node="') == 14,
           str((g.get("svg") or "").count('data-node="')))
        ok("023 SVG 13 边", (g.get("svg") or "").count('data-edge="') == 13,
           str((g.get("svg") or "").count('data-edge="')))
        ok("023 JSON 路径正确", str(g.get("json_path", "")).endswith("state_graph_023.json"),
           str(g.get("json_path")))
        ok("023 默认适应窗口", g.get("default_fit") is True, str(g.get("default_fit")))
        ok("023 备注提到 24 次", "24 次" in (g.get("note") or ""), str(g.get("note"))[:80])

    st, ct, raw = http(base + "/api/graph?beat=beat_dark_alley_stabber&mode=multism")
    if st == 200:
        g = json.loads(raw)
        ok("023 mode=multism", g.get("mode") == "multism", str(g.get("mode")))
        ok("023 多状态机 7/35/28/7",
           g.get("counts") == {"machines": 7, "nodes": 35, "edges": 28, "cross_edges": 7, "monitors": 0},
           str(g.get("counts")))
        ok("023 多状态机 M1.4 可进入", 'data-open="M4"' in (g.get("svg") or ""),
           "svg data-open")

    # 渲染切换：JSON / 静态 PNG
    st, ct, raw = http(base + "/api/graph?beat=beat_dark_alley_stabber&mode=png")
    if st == 200:
        g = json.loads(raw)
        ok("023 mode=png 可切静态图", g.get("mode") == "png" and g.get("has_json") is True,
           f"{g.get('mode')} {g.get('has_json')}")
        ok("023 静态图是已修正图", g.get("corrected") is True, str(g.get("corrected")))
    st, ct, raw = http(base + "/api/graph?beat=beat_injured_rider&mode=png")
    if st == 200:
        g = json.loads(raw)
        ok("050 mode=png 可切静态图", g.get("mode") == "png" and g.get("has_json") is True,
           f"{g.get('mode')} {g.get('has_json')}")
    st, ct, raw = http(base + "/api/graph?beat=beat_animal_attack&mode=json")
    if st == 200:
        g = json.loads(raw)
        ok("001 mode=json 正确拒绝", g.get("ok") is False and "没有 JSON" in (g.get("error") or ""),
           str(g.get("error")))

    st, ct, raw = http(base + "/api/speech?beat=beat_injured_rider")
    ok("GET /api/speech 050 200", st == 200 and "json" in ct, f"{st} {ct}")
    if st == 200:
        d = json.loads(raw)
        ok("050 台词一览 ok", d.get("ok") is True and d.get("cn") == "截肢男", str(d.get("error")))
        c = d.get("counts") or {}
        ok("050 调用 122 / 可定名 121 / 中文 113",
           c.get("total") == 122 and c.get("named") == 121 and c.get("zh") == 113, str(c))
        ok("050 逐调用点 122 条", len(d.get("calls") or []) == 122,
           str(len(d.get("calls") or [])))
        chk = next((x for x in d.get("calls") or [] if x.get("line") == 541), None)
        ok("050 L541 有一句中文字幕", bool(chk) and chk.get("zh") == "怎么回事？",
           str(chk and chk.get("zh")))
        ok("050 L541 有语音流", bool(chk) and chk.get("stream") == 11,
           str(chk and chk.get("stream")))
        ok("050 L541 角色=伤者（骑手）", bool(chk) and chk.get("who") == "伤者（骑手）",
           str(chk and chk.get("who")))
        roles = {x.get("who") for x in d.get("calls") or [] if x.get("who")}
        ok("050 角色三档 伤者/医生/玩家", {"伤者（骑手）", "医生", "玩家（亚瑟）"} <= roles, str(sorted(roles)))

    st, ct, raw = http(base + "/api/speech/audio?beat=beat_injured_rider&i=0")
    ok("GET /api/speech/audio 200", st == 200 and "json" in ct, f"{st} {ct}")
    if st == 200:
        a = json.loads(raw)
        ok("L541 音频可解码", a.get("ok") is True and str(a.get("src", "")).startswith("/audio/"),
           str(a.get("error") or a.get("src")))
        if a.get("src"):
            st2, ct2, _raw2 = http(base + a["src"])
            ok("L541 音频文件 200 audio/wav", st2 == 200 and "audio/wav" in ct2, f"{st2} {ct2}")

    st, ct, raw = http(base + "/api/speech?beat=beat_trapped_woman")
    if st == 200:
        d = json.loads(raw)
        c = d.get("counts") or {}
        ok("受困女子 195 调用 / 3 可定名", c.get("total") == 195 and c.get("named") == 3, str(c))
        ok("受困女子其余为运行期定名", c.get("unnamed") == 192, str(c.get("unnamed")))

    st, ct, raw = http(base + "/api/speech?beat=beat_dead_john")
    if st == 200:
        d = json.loads(raw)
        roles = {x.get("who") for x in d.get("calls") or [] if x.get("who")}
        ok("025 角色含 女子/警长/玩家",
           {"瓦伦丁女子（凶手）", "瓦伦丁警长", "玩家"} <= roles, str(sorted(roles)))

    st, ct, raw = http(base + "/api/speech?beat=beat_wagon_threat")
    if st == 200:
        d = json.loads(raw)
        calls = d.get("calls") or []
        roles = {x.get("who") for x in calls if x.get("who")}
        ok("111 角色含 牧场帮/平民/玩家",
           {"牧场帮", "平民", "玩家"} <= roles, str(sorted(roles)))
        ok("111 每个调用点都有角色标签", all(x.get("who") for x in calls),
           str(sum(1 for x in calls if not x.get("who"))))
        with_node = sum(1 for x in calls if x.get("nodes"))
        ok("111 状态机节点覆盖 >=95%", with_node / max(1, len(calls)) >= 0.95,
           f"{with_node}/{len(calls)}")
        c2533 = next((x for x in calls if x.get("line") == 2533), None)
        nset = {(n.get("m") + "." + n.get("n")) for n in (c2533 or {}).get("nodes") or []}
        ok("111 L2533 节点含 M7.1/M8.1", {"M7.1", "M8.1"} <= nset, str(sorted(nset)))

    st, ct, raw = http(base + "/api/graph?beat=beat_injured_rider&mode=json")
    if st == 200:
        g = json.loads(raw)
        ok("050 单机 JSON 对上多状态机 M4", g.get("machine") == "M4", str(g.get("machine")))

    st, ct, raw = http(base + "/api/graph/node?beat=beat_injured_rider&m=M4&n=1")
    if st == 200:
        d = json.loads(raw)
        ok("050 M4.1 节点面板有台词/动作",
           len(d.get("dialogue") or []) > 0 and len(d.get("actions") or []) > 0,
           f"{len(d.get('dialogue') or [])}/{len(d.get('actions') or [])}")
        look = next((a for a in d.get("actions") or [] if a.get("api", "").endswith("TASK_LOOK_AT_ENTITY")), None)
        ok("050 M4.1 动作有中文释义", bool(look) and look.get("zh") == "看向目标"
           and "注视" in (look.get("desc") or ""), str(look and {k: look.get(k) for k in ("zh", "desc")}))
        act7268 = next((a for a in d.get("actions") or [] if a.get("line") == 7268), None)
        ok("050 L7268 用逐行注释当主文案",
           bool(act7268) and "转头" in (act7268.get("meaning") or ""), str(act7268 and act7268.get("meaning")))
        ok("050 L7268 参数已换角色名",
           bool(act7268) and "伤者" in (act7268.get("args_pretty") or "")
           and "uLocal_" not in (act7268.get("args_pretty") or ""),
           str(act7268 and act7268.get("args_pretty")))

    st, ct, raw = http(base + "/api/graph/node?beat=beat_wagon_threat&m=M8&n=2")
    ok("GET /api/graph/node 200", st == 200 and "json" in ct, f"{st} {ct}")
    if st == 200:
        d = json.loads(raw)
        ok("111 M8.2 节点可读", d.get("ok") is True and (d.get("node") or {}).get("id") == "2",
           str(d.get("error")))
        ok("111 M8.2 有台词", len(d.get("dialogue") or []) > 0, str(len(d.get("dialogue") or [])))
        acts = d.get("actions") or []
        ok("111 M8.2 有表演动作", len(acts) > 0, str(len(acts)))
        who = {x.get("who") for x in acts}
        ok("111 M8.2 动作归属含 牧场帮/平民/玩家", {"牧场帮", "平民", "玩家"} <= who, str(sorted(who)))

    st, ct, raw = http(base + "/api/graph/node?beat=beat_injured_rider&m=M1&n=4")
    if st == 200:
        d = json.loads(raw)
        act = next((a for a in d.get("actions") or [] if a.get("line") == 2343), None)
        ok("050 L2343 解析出动画名", bool(act) and (act.get("anim_text") or "").endswith("idle_02"),
           str(act and act.get("anim_text")))
        ok("050 L2343 用逐行注释", bool(act) and "另一套倒地姿势" in (act.get("meaning") or ""),
           str(act and act.get("meaning")))

    st, ct, raw = http(base + "/api/dialogue/search?q=%E6%B1%82%E4%BD%A0%E5%B8%AE%E6%88%91&limit=3")
    ok("台词搜索 200", st == 200, str(st))
    if st == 200:
        d = json.loads(raw)
        ok("台词命中 >=3", (d.get("total") or 0) >= 3, str(d.get("total")))
        keys = [row.get("key") for row in d.get("yldb") or []]
        banks = [row.get("bank") for row in d.get("yldb") or []]
        ok("台词命中 reir_rider.yldb", "reir_rider.yldb" in banks, str(banks))
        ok("台词命中 0xCF147719", "0xCF147719" in keys, str(keys))

    st, ct, raw = http(base + "/api/dialogue/search?q=zzzzzz")
    if st == 200:
        d = json.loads(raw)
        ok("台词 0 命中", (d.get("total") or 0) == 0 and (d.get("ocr_total") or 0) == 0,
           f"{d.get('total')}/{d.get('ocr_total')}")

    st, ct, raw = http(base + "/api/dialogue/search?q=%E6%B1%82%E4%BD%A0%E5%B8%AE%E6%88%91&bank=reir_rider.yldb&limit=50")
    if st == 200:
        d = json.loads(raw)
        banks = {row.get("bank") for row in d.get("yldb") or []}
        ok("bank 筛选只留 reir_rider.yldb", banks == {"reir_rider.yldb"}, str(banks))
    st, ct, raw = http(base + "/api/dialogue/search?q=%E6%B1%82%E4%BD%A0%E5%B8%AE%E6%88%91&source=ocr&limit=50")
    if st == 200:
        d = json.loads(raw)
        ok("source=ocr 只出 OCR", (d.get("total") or 0) == 0 and (d.get("ocr_total") or 0) > 0,
           f"{d.get('total')}/{d.get('ocr_total')}")
    st, ct, raw = http(base + "/api/dialogue/search?q=%E6%B1%82%E4%BD%A0%E5%B8%AE%E6%88%91&limit=1")
    if st == 200:
        d = json.loads(raw)
        ok("limit=1 生效", len(d.get("yldb") or []) == 1 and (d.get("total") or 0) >= 3,
           f"{len(d.get('yldb') or [])}/{d.get('total')}")

    for path, needle in (
        ("/script/index.html", "RDR2 随机事件脚本阅读器"),
        ("/script/manifest.js", "__MANIFEST__"),
        ("/script/data/beat_injured_rider.js", "__SCRIPT__"),
        ("/graph/png/sm_001.png", None),
    ):
        st, ct, raw = http(base + path)
        good = st == 200 and (needle is None or needle.encode() in raw)
        ok(f"静态 {path} 200", good, f"{st} {ct}")

    st, ct, raw = http(base + "/api/graph?beat=beat_layout_editor")
    if st == 200:
        g = json.loads(raw)
        ok("工具脚本 graph=none", g.get("mode") == "none", str(g.get("mode")))

    bad_png = [i for i in range(1, 117) if http(f"{base}/graph/png/sm_{i:03d}.png")[0] != 200]
    ok("116 张静态图 HTTP 全 200", not bad_png, "坏：" + ",".join(map(str, bad_png[:8])))

    st, _, _ = http(base + "/graph/png/sm_999.png")
    ok("静态 sm_999.png 404", st == 404, str(st))
    st, _, _ = http(base + "/script/%2e%2e/%2e%2e/docs/AGENTS.md")
    ok("路径穿越 403/404", st in (403, 404), str(st))
    st, _, _ = http(base + "/graph/state_graph.json")
    ok("/graph/ 不再暴露 scratch 目录", st == 404, str(st))

    try:
        req = urllib.request.Request(base + "/", headers={"Cache-Control": "no-cache"})
        with urllib.request.urlopen(req, timeout=10) as r:
            cc = r.headers.get("Cache-Control", "")
        ok("HTML Cache-Control no-store", "no-store" in cc, cc)
    except Exception as exc:
        ok("HTML Cache-Control no-store", False, str(exc))


def main(argv=None):
    ap = argparse.ArgumentParser(description="统一工作台静态体检")
    ap.add_argument("--url", default="", help="正在跑的工作台地址，例如 http://127.0.0.1:8792")
    args = ap.parse_args(argv)
    print("=== 状态机 JSON 校验 ===", flush=True)
    check_static()
    if args.url:
        print("\n=== 运行中服务接口 ===", flush=True)
        check_live(args.url)
    print(f"\n=== EVENT STUDIO CHECK: {'PASS' if not FAILS else 'FAIL'} ===")
    print(f"pass={len(PASSES)} fail={len(FAILS)}")
    if FAILS:
        for f in FAILS:
            print("  FAIL", f)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

