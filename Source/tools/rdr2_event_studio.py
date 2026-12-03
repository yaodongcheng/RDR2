#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""RDR2 随机事件工作台（统一入口）：一个本地服务，四个 tab。

    tab 1  台词检索   ← dialogue_server 的 yldb / OCR / 任务索引
    tab 2  脚本解读   ← export/script_viewer（116 事件阅读器，iframe 嵌入）
    tab 3  台词一览   ← export/story/speech_by_beat.json（逐调用点：台词名 / 语音流 / 中文字幕）
    tab 4  状态机     ← _scratch/state_graphs_20261127 的 JSON + 暗色 SVG；
                        其余事件回退到 03_成品/状态图/sm_NNN.png

启动：
    python -X utf8 tools/rdr2_event_studio.py --open
    python -X utf8 tools/rdr2_event_studio.py --port 8792

只监听 127.0.0.1，不对外网开放。页面真身 = tools/rdr2_event_studio_shell.html。
"""
from __future__ import annotations

import argparse
import collections
import hashlib
import json
import mimetypes
import os
import re
import shutil
import subprocess
import sys
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent))

ROOT = Path(os.environ.get("RDR2_ROOT") or r"D:/BrainMaker/大镖客2解包分析")
TOOLS = Path(__file__).resolve().parent
SHELL = TOOLS / "rdr2_event_studio_shell.html"
SCRIPT_DIR = ROOT / "export" / "script_viewer"
GRAPH_DIR = ROOT / "_scratch" / "state_graphs_20261127"
GRAPH_JSON = GRAPH_DIR / "state_graph.json"
GRAPH_SVG = GRAPH_DIR / "fig_6_10_rules_dark.svg"
# 耐久副本：_scratch 可能被清理，运行时至少还有这一份；启动时自动同步。
STABLE_DIR = ROOT / "export" / "story"
STABLE_JSON = STABLE_DIR / "state_graph_050.json"
STABLE_SVG = STABLE_DIR / "state_graph_050_dark.svg"
PNG_DIR = ROOT / "大镖客2随机事件分析" / "03_成品" / "状态图"
# SVG 磁盘缓存：render() 对 40+ 机的图要 5–15 秒，缓存后首次打开也是毫秒级。
# 以 JSON 的 mtime 作版本号；JSON 一改，缓存自动失效。
SVG_CACHE = STABLE_DIR / ".svg_cache"
DOSSIER = ROOT / "export" / "story" / "beats_dossier_enhanced.json"
# 台词一览（2026-12-02）：每事件逐调用点的语音/中文字幕现状。
# 生成器：_scratch/speech_coverage/export_web.py（数据源 coverage2.json）。
SPEECH_JSON = ROOT / "export" / "story" / "speech_by_beat.json"
_SPEECH_CACHE: dict = {"mtime": None, "data": None}
# 旧批静态图的已知修正：023 已按源文件 iLocal_647 的 24 次写入重绘。
CORRECTED_STATIC = {
    "beat_dark_alley_stabber": {
        "states": 12, "edges": 13, "assignments": 24,
        "external_targets": [8, 9, 10, 11, 12, 13, 14],
        "external_writes": [7, 14, 12, 14, 7],
        "note": "已按源文件 iLocal_647 重绘：12 状态 / 13 条不同边"
                "（24 次写入：主 switch 19 + 外部 5，含状态 12）。",
    },
}

import dialogue_server as ds  # noqa: E402
import rdr2_event_names as names  # noqa: E402
import rdr2_speech_trace as speech_trace  # noqa: E402
import rdr2_state_graph as graph_tool  # noqa: E402
import rdr2_state_graph_multism as multism_tool  # noqa: E402
import rdr2_video_map as video_map  # noqa: E402

EVENTS = names.EVENTS
BY_BEAT = names.BY_BEAT
TOOLS_LIST = names.NON_EVENTS
_PNG_RE = re.compile(r"^sm_(\d{3})\.png$")
_GRAPH_CACHE: dict[str, dict] = {}
_GRAPH_INDEX: dict[str, Path] | None = None
_MULTISM_INDEX: dict[str, Path] | None = None
_DOSSIER_CACHE: dict[str, dict] | None = None


def graph_index() -> dict[str, Path]:
    """扫描 export/story/state_graph_*.json + 050 的 _scratch 编辑稿，按 meta.event 建索引。"""
    global _GRAPH_INDEX
    if _GRAPH_INDEX is None:
        _GRAPH_INDEX = {}
        for path in sorted(STABLE_DIR.glob("state_graph_*.json")):
            if path.name.endswith("_multism.json"):
                continue
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                beat = (data.get("meta") or {}).get("event")
                if beat:
                    _GRAPH_INDEX[beat] = path
            except Exception as exc:
                print(f"WARN 状态机 JSON 读取失败 {path}: {exc}", flush=True)
        if GRAPH_JSON.exists():
            try:
                data = json.loads(GRAPH_JSON.read_text(encoding="utf-8"))
                beat = (data.get("meta") or {}).get("event")
                if beat:
                    _GRAPH_INDEX[beat] = GRAPH_JSON
            except Exception as exc:
                print(f"WARN 050 编辑稿读取失败 {GRAPH_JSON}: {exc}", flush=True)
    return _GRAPH_INDEX



def multism_index() -> dict[str, Path]:
    """按优先级建索引：curated（人工文案补丁版）> export/story（手写版）> auto（自动草案）。"""
    global _MULTISM_INDEX
    if _MULTISM_INDEX is None:
        _MULTISM_INDEX = {}
        for sub in ("curated", None, "auto"):
            sub_dir = STABLE_DIR if sub is None else STABLE_DIR / sub
            if not sub_dir.is_dir():
                continue
            for path in sorted(sub_dir.glob("state_graph_*_multism.json")):
                try:
                    data = json.loads(path.read_text(encoding="utf-8"))
                    beat = (data.get("meta") or {}).get("event")
                    if beat and beat not in _MULTISM_INDEX:
                        _MULTISM_INDEX[beat] = path
                except Exception as exc:
                    print(f"WARN {sub or 'story'} 多状态机读取失败 {path}: {exc}", flush=True)
    return _MULTISM_INDEX

def dossier_stats(beat: str) -> dict | None:
    """静态图的数据完整性：源码主状态机多少条赋值，旧批只画了多少条。"""
    global _DOSSIER_CACHE
    if _DOSSIER_CACHE is None:
        _DOSSIER_CACHE = {}
        try:
            rows = json.loads(DOSSIER.read_text(encoding="utf-8"))
            for row in rows:
                script = row.get("script") or ""
                if not script.endswith(".c"):
                    continue
                var = row.get("inner_var")
                machine = next((m for m in row.get("state_machines") or []
                                if m.get("var") == var), None) or {}
                transitions = [t for t in machine.get("transitions") or []
                               if t.get("from") is not None and t.get("to") is not None]
                cases = set(machine.get("sorted_cases") or machine.get("cases") or [])
                targets = {t["to"] for t in transitions}
                _DOSSIER_CACHE[script[:-2]] = {
                    "state_count": row.get("state_count", 0),
                    "edge_count": row.get("edge_count", 0),
                    "base_edge_count": row.get("base_edge_count", 0),
                    "inner_var": var,
                    "main_transitions": len(transitions),
                    "external_targets": sorted(targets - cases),
                }
        except Exception as exc:
            print(f"WARN dossier 读取失败：{exc}", flush=True)
    return _DOSSIER_CACHE.get(beat)


def _manifest() -> dict:
    """把 export/script_viewer/manifest.js 读成 id → 行数/人工条数。"""
    path = SCRIPT_DIR / "manifest.js"
    if not path.exists():
        return {}
    text = path.read_text(encoding="utf-8", errors="replace")
    try:
        payload = text.split("=", 1)[1].strip().rstrip(";")
        rows = json.loads(payload)
    except Exception:
        return {}
    return {row["id"]: row for row in rows}


MANIFEST = {}


def event_list() -> list[dict]:
    out = []
    graph_beats = graph_index()
    multism_beats = multism_index()
    for e in EVENTS:
        m = MANIFEST.get(e["beat"], {})
        no = e["no"]
        has_json = e["beat"] in graph_beats
        has_multism = e["beat"] in multism_beats
        png = PNG_DIR / f"sm_{no:03d}.png"
        vpages = video_map.pages_for(e["beat"])
        out.append({
            **e,
            "lines": m.get("lines", 0),
            "notes": m.get("notes", 0),
            "cur": m.get("cur", 0),
            "has_json": has_json,
            "has_multism": has_multism,
            "has_png": png.exists(),
            "png": f"/graph/png/sm_{no:03d}.png" if png.exists() else "",
            "mode": "json" if has_json else ("png" if png.exists() else "none"),
            "has_video": bool(vpages),
            "video_pages": vpages,
        })
    return out


def tool_list() -> list[dict]:
    out = []
    for beat, cn in TOOLS_LIST.items():
        m = MANIFEST.get(beat, {})
        out.append({
            "beat": beat, "no": 0, "type": "工具", "cn": cn, "en": "",
            "alias": "", "src": "", "lines": m.get("lines", 0),
            "notes": m.get("notes", 0), "cur": 0,
            "has_json": False, "has_multism": False, "has_png": False, "png": "", "mode": "none",
            "has_video": False, "video_pages": [],
        })
    return out


def _sha16(path: Path) -> str:
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()[:16]
    except Exception:
        return ""


def graph_paths() -> tuple[Path, Path]:
    """优先 _scratch 编辑稿；它被清理时回退到 export/story 耐久副本。"""
    if GRAPH_JSON.exists():
        svg = GRAPH_SVG if GRAPH_SVG.exists() else STABLE_SVG
        return GRAPH_JSON, svg
    return STABLE_JSON, STABLE_SVG


def sync_graph() -> None:
    """把 _scratch 里的状态机 JSON/SVG 复制一份到 export/story，防临时区被清。"""
    try:
        if GRAPH_JSON.exists():
            STABLE_DIR.mkdir(parents=True, exist_ok=True)
            shutil.copy2(GRAPH_JSON, STABLE_JSON)
            if GRAPH_SVG.exists():
                shutil.copy2(GRAPH_SVG, STABLE_SVG)
            print(f"[graph] 耐久副本 → {STABLE_JSON}", flush=True)
    except Exception as exc:
        print(f"WARN 状态机耐久副本写入失败：{exc}", flush=True)


def _json_graph_payload(beat: str, event: dict, path: Path) -> dict:
    try:
        mtime = path.stat().st_mtime_ns
        cache = _GRAPH_CACHE.get(beat)
        if cache is None or cache.get("mtime") != mtime:
            data = json.loads(path.read_text(encoding="utf-8"))
            errs = graph_tool.validate(data)
            if errs:
                return {"ok": False, "error": "状态机 JSON 校验失败：" + "；".join(errs)}
            svg = graph_tool.render(data, "dark")
            cache = {"mtime": mtime, "data": data, "svg": svg}
            _GRAPH_CACHE[beat] = cache
        data = cache["data"]
        counts = {
            "states": sum(1 for n in data["nodes"] if n["kind"] in ("state", "exception", "cleanup")),
            "edges": len(data["edges"]),
            "monitors": len(data.get("monitors") or []),
        }
        machine = ""
        try:
            mpath = multism_index().get(beat)
            if mpath is not None:
                mdata = json.loads(mpath.read_text(encoding="utf-8"))
                ids = {str(n.get("id")) for n in data.get("nodes") or []}
                best = None
                for mach in mdata.get("machines") or []:
                    nids = {str(n.get("id")) for n in mach.get("nodes") or []}
                    ov = len(ids & nids) / max(1, len(ids))
                    if best is None or ov > best[0]:
                        best = (ov, mach.get("id"))
                if best and best[0] >= 0.6:
                    machine = best[1]
        except Exception as exc:
            print(f"WARN 单机 JSON 对应状态机识别失败：{exc}", flush=True)
        notes = (data.get("meta") or {}).get("notes") or []
        return {
            "ok": True,
            "mode": "json",
            "beat": beat,
            "machine": machine,
            "no": event["no"],
            "cn": event["cn"],
            "en": event["en"],
            "counts": counts,
            "meta": data.get("meta", {}),
            "data": data,
            "svg": cache["svg"],
            "json_path": str(path),
            "note": "\n".join(notes),
            "default_fit": bool(graph_tool.LAYOUTS.get((data.get("meta") or {}).get("event", ""), {}).get("default_fit")),
            "available_modes": ["json"] + (["png"] if (PNG_DIR / f"sm_{event['no']:03d}.png").exists() else []),
        }
    except Exception as exc:
        return {"ok": False, "error": f"状态机 JSON 渲染失败：{exc}"}


def _static_payload(beat: str, event: dict) -> dict:
    png = PNG_DIR / f"sm_{event['no']:03d}.png"
    stats = dossier_stats(beat) or {}
    has_json = beat in graph_index()
    fixed = CORRECTED_STATIC.get(beat)
    if fixed:
        note = fixed["note"]
        source = {**stats, **fixed, "corrected": True}
        corrected = True
    else:
        note = ("当前显示静态成品图（该事件也有 JSON 交互图，可用上方「JSON」切换）。"
                if has_json else
                "该事件还没有 JSON 状态机；显示 116 张成品状态图之一（静态 PNG）。")
        source = stats
        corrected = False
        if stats and stats.get("edge_count", 0) > 0 and stats.get("base_edge_count", 0) > stats.get("edge_count", 0):
            note += (f" 注意：旧批静态图只画了 {stats['edge_count']} 条边，"
                     f"源码主状态机有 {stats['base_edge_count']} 条赋值"
                     f"（{stats.get('main_transitions', 0)} 条 transition，"
                     f"{len(stats.get('external_targets') or [])} 个外部目标）；"
                     "完整口径以源文件 / 章节图为准。")
    return {
        "ok": True,
        "mode": "png",
        "beat": beat,
        "no": event["no"],
        "cn": event["cn"],
        "en": event["en"],
        "png": f"/graph/png/sm_{event['no']:03d}.png" if png.exists() else "",
        "note": note,
        "source": source,
        "corrected": corrected,
        "has_json": has_json,
        "available_modes": (["json"] if has_json else []) + (["png"] if png.exists() else []),
    }



def _cached_svg(beat: str, mtime: int, data: dict) -> str:
    """取 SVG：先看磁盘缓存（比 JSON 新就用），否则渲染并写回。"""
    p = SVG_CACHE / f"{beat}.svg"
    try:
        if p.exists() and p.stat().st_mtime_ns >= mtime:
            return p.read_text(encoding="utf-8")
    except Exception:
        pass
    svg = multism_tool.render(data)
    try:
        SVG_CACHE.mkdir(parents=True, exist_ok=True)
        p.write_text(svg, encoding="utf-8")
    except Exception:
        pass
    return svg


def _multism_payload(beat: str, event: dict, path: Path) -> dict:
    """多状态机 JSON：7 个 machine + cross_edges + layout，整图一次渲染。"""
    try:
        mtime = path.stat().st_mtime_ns
        key = "multism:" + beat
        cache = _GRAPH_CACHE.get(key)
        if cache is None or cache.get("mtime") != mtime:
            data = json.loads(path.read_text(encoding="utf-8"))
            errs = multism_tool.validate(data)
            if errs:
                return {"ok": False, "error": "多状态机 JSON 校验失败：" + "；".join(errs)}
            svg = _cached_svg(beat, mtime, data)
            cache = {"mtime": mtime, "data": data, "svg": svg}
            _GRAPH_CACHE[key] = cache
        data = cache["data"]
        c = (data.get("meta") or {}).get("counts") or {}
        notes = (data.get("meta") or {}).get("notes") or []
        return {
            "ok": True,
            "mode": "multism",
            "beat": beat,
            "no": event["no"],
            "cn": event["cn"],
            "en": event["en"],
            "counts": {
                "machines": c.get("machines", len(data.get("machines") or [])),
                "nodes": c.get("nodes", 0),
                "edges": c.get("edges", 0),
                "cross_edges": c.get("cross_edges", len(data.get("cross_edges") or [])),
                "monitors": c.get("monitors", 0),
            },
            "meta": data.get("meta", {}),
            "data": data,
            "svg": cache["svg"],
            "json_path": str(path),
            "auto": "/auto/" in str(path).replace("\\", "/"),
            "curated": "/curated/" in str(path).replace("\\", "/"),
            "intro": (data.get("meta") or {}).get("intro", ""),
            "forks": (data.get("meta") or {}).get("forks") or [],
            "note": "\n".join(notes),
            "default_fit": False,
            "available_modes": ["multism"] + (["json"] if beat in graph_index() else [])
            + (["png"] if (PNG_DIR / f"sm_{event['no']:03d}.png").exists() else []),
        }
    except Exception as exc:
        return {"ok": False, "error": f"多状态机 JSON 渲染失败：{exc}"}

def graph_payload(beat: str, want_mode: str = "auto") -> dict:
    if beat in TOOLS_LIST:
        return {
            "ok": True, "mode": "none", "beat": beat, "no": 0,
            "cn": TOOLS_LIST[beat], "en": "",
            "png": "",
            "note": "这是工具脚本，不是 116 个随机事件，没有状态机图。",
            "available_modes": [],
        }
    event = BY_BEAT.get(beat)
    if event is None:
        return {"ok": False, "error": f"未知事件：{beat}"}

    path = graph_index().get(beat)
    want = (want_mode or "auto").lower()
    if want == "png":
        return _static_payload(beat, event)
    if want == "multism":
        mpath = multism_index().get(beat)
        if mpath is None:
            return {"ok": False, "error": f"{event['cn']} 还没有多状态机 JSON"}
        return _multism_payload(beat, event, mpath)
    if want == "json":
        if path is None:
            return {"ok": False, "error": f"{event['cn']} 没有 JSON 状态机，只能看静态 PNG"}
        return _json_graph_payload(beat, event, path)
    # auto：优先多状态机（人工精修版或 auto 草案），其次单机 JSON，最后静态图
    mpath = multism_index().get(beat)
    if mpath is not None:
        return _multism_payload(beat, event, mpath)
    if path is not None:
        return _json_graph_payload(beat, event, path)
    return _static_payload(beat, event)


def speech_data() -> dict:
    """读 export/story/speech_by_beat.json（按 mtime 缓存）。缺失时返回空结构。"""
    try:
        mtime = SPEECH_JSON.stat().st_mtime_ns
    except OSError:
        return {"generated": "", "totals": {}, "beats": {}}
    if _SPEECH_CACHE["mtime"] != mtime:
        try:
            _SPEECH_CACHE["data"] = json.loads(SPEECH_JSON.read_text(encoding="utf-8"))
            _SPEECH_CACHE["mtime"] = mtime
        except Exception as exc:
            print(f"WARN 台词一览读取失败 {SPEECH_JSON}: {exc}", flush=True)
            return {"generated": "", "totals": {}, "beats": {}}
    return _SPEECH_CACHE["data"] or {"generated": "", "totals": {}, "beats": {}}


def speech_payload(beat: str) -> dict:
    """单事件的台词一览：计数 + 逐调用点。"""
    data = speech_data()
    if beat in TOOLS_LIST:
        return {"ok": True, "beat": beat, "cn": TOOLS_LIST[beat], "en": "",
                "counts": {}, "calls": [], "note": "工具脚本，不是 116 个随机事件。"}
    row = (data.get("beats") or {}).get(beat)
    if row is None:
        return {"ok": False, "beat": beat, "error": f"没有 {beat} 的台词数据（先跑 "
                f"_scratch/speech_coverage/export_web.py）"}
    return {
        "ok": True,
        "beat": beat,
        "no": row.get("no"),
        "cn": row.get("cn", ""),
        "en": row.get("en", ""),
        "type": row.get("type", ""),
        "counts": row.get("counts") or {},
        "roles": row.get("roles") or {},
        "calls": row.get("calls") or [],
        "generated": data.get("generated", ""),
        "totals": data.get("totals") or {},
        "video": {"bv": video_map.BV, "pages": video_map.pages_for(beat)},
    }


def speech_audio(beat: str, idx: int) -> dict:
    """按调用点索引取音频：先走 yldb key 的精确解码，再走 AWC 文件 + 流号现场解码。"""
    data = speech_data()
    row = ((data.get("beats") or {}).get(beat) or {}).get("calls") or []
    if idx < 0 or idx >= len(row):
        return {"ok": False, "error": "调用点不存在"}
    call = row[idx]
    key = (call.get("key") or "").upper()
    if key:
        try:
            a = ds.audio_for(key)
        except Exception as exc:
            a = None
            print(f"WARN 字幕音频解码失败 {key}: {exc}", flush=True)
        if a and a.get("src"):
            return {"ok": True, "src": a["src"], "kind": a.get("source") or "exact",
                    "line_name": call.get("line_name", ""), "asr": a.get("asr", "")}
    awc = call.get("awc") or ""
    stream = call.get("play_stream") or call.get("stream")
    if not awc or not stream:
        return {"ok": False, "error": "这条调用没有可解码的语音流（只有行名/字幕键，没有 AWC 路径）"}
    base = (ROOT / "raw" / "story" / "speech").resolve()
    src = (ROOT / awc).resolve()
    if not str(src).startswith(str(base)) or not src.exists():
        return {"ok": False, "error": f"AWC 文件不在允许目录或不存在：{awc}"}
    if not ds.VGM.exists():
        return {"ok": False, "error": "缺少 vgmstream-cli，无法解码"}
    out_dir = ds.WEB / "audio"
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / ("speech_%s_%s.wav" % (src.stem, stream))
    if not out.exists() or out.stat().st_size < 1000:
        tmp = out.with_suffix(".awc")
        try:
            shutil.copyfile(src, tmp)
            r = subprocess.run([str(ds.VGM), "-s", str(stream), "-o", str(out), str(tmp)],
                               capture_output=True, timeout=60)
            if r.returncode != 0 or not out.exists():
                return {"ok": False, "error": "vgmstream 解码失败（stream 可能为空）"}
        except Exception as exc:
            return {"ok": False, "error": f"解码异常：{exc}"}
        finally:
            try:
                tmp.unlink()
            except OSError:
                pass
    return {"ok": True, "src": "/audio/" + out.name, "kind": "stream",
            "line_name": call.get("line_name", "")}


# ---------------------------------------------------------------- 节点表演面板
PERF_SRC = ROOT / "大镖客2随机事件分析" / "01_原材料" / "01_游戏脚本"
_PERF_CACHE: dict = {}
_API_RE = re.compile(r"(TASK::TASK_[A-Z0-9_]+|TASK_[A-Z0-9_]+|PLAY_[A-Z0-9_]*ANIM[A-Z0-9_]*)\s*\(")
_CALL_RE = re.compile(r"(?<![A-Za-z0-9_])(func_\d+)\s*\(")

TASK_ZH = {
    "TASK_PLAY_ANIM": "播放动画", "TASK_PLAY_ANIM_ADVANCED": "播放动画（高级）",
    "TASK_PLAY_UPPER_ANIM_FACING_ENTITY": "上半身动画（面向目标）",
    "TASK_GO_TO_COORD_ANY_MEANS": "走到坐标", "TASK_GO_TO_ENTITY": "走向目标",
    "TASK_GO_STRAIGHT_TO_COORD": "直线走到坐标", "TASK_GO_TO_ENTITY_WHILE_AIMING_AT_ENTITY": "边走边瞄准",
    "TASK_GO_TO_COORD_WHILE_AIMING_AT_ENTITY": "边走边瞄准坐标",
    "TASK_FOLLOW_NAV_MESH_TO_COORD": "沿导航走", "TASK_FOLLOW_ENTITY": "跟随目标",
    "TASK_FOLLOW_TO_OFFSET_OF_ENTITY": "跟到目标偏移位", "TASK_FOLLOW_AND_CONVERSE_WITH_PED": "跟随并交谈",
    "TASK_FOLLOW_PAVEMENT_TO_COORD": "沿人行道走", "TASK_FOLLOW_WAYPOINT_RECORDING": "跟随路点",
    "TASK_LOOK_AT_ENTITY": "看向目标", "TASK_LOOK_AT_COORD": "看向坐标",
    "TASK_CLEAR_LOOK_AT": "取消注视", "TASK_TURN_PED_TO_FACE_ENTITY": "转向目标",
    "TASK_TURN_PED_TO_FACE_COORD": "转向坐标", "TASK_ACHIEVE_HEADING": "转到指定朝向",
    "TASK_MOUNT_ANIMAL": "上马", "TASK_DISMOUNT_ANIMAL": "下马",
    "TASK_ENTER_VEHICLE": "上车", "TASK_LEAVE_VEHICLE": "下车", "TASK_LEAVE_ANY_VEHICLE": "离开载具",
    "TASK_STAND_STILL": "站着不动", "TASK_PAUSE": "暂停动作", "TASK_WANDER_STANDARD": "标准闲逛",
    "TASK_WANDER_IN_AREA": "区域内闲逛", "TASK_WANDER_IN_VOLUME": "体积内闲逛",
    "TASK_VEHICLE_DRIVE_WANDER": "驾车闲逛", "TASK_SAY": "说话",
    "TASK_START_SCENARIO_IN_PLACE": "原地场景动作", "TASK_START_SCENARIO_AT_POSITION": "场景点动作",
    "TASK_START_SCENARIO_IN_PLACE_HASH": "原地场景动作（哈希）", "TASK_USE_SCENARIO_POINT": "使用场景点",
    "TASK_USE_NEAREST_SCENARIO_CHAIN_TO_COORD": "最近场景链",
    "TASK_HANDS_UP": "举手", "TASK_REACT_AND_FLEE_PED": "反应并逃跑",
    "TASK_REACT": "做出反应", "TASK_SMART_FLEE_PED": "智能逃跑（角色）",
    "TASK_SMART_FLEE_COORD": "智能逃跑（坐标）", "TASK_FLEE_PED": "逃离目标",
    "TASK_FLEE_COORD": "逃离坐标", "TASK_COMBAT_PED": "与目标战斗",
    "TASK_COMBAT_HATED_TARGETS": "攻击敌对目标", "TASK_SHOOT_AT_ENTITY": "射击目标",
    "TASK_AIM_GUN_AT_ENTITY": "举枪瞄准", "TASK_AIM_AT_ENTITY": "瞄准目标",
    "TASK_MELEE": "近战", "TASK_DUEL": "决斗", "TASK_KNOCKED_OUT": "昏迷",
    "TASK_SWAP_WEAPON": "换武器", "TASK_HORSE_ACTION": "马匹动作",
    "TASK_PERFORM_SEQUENCE": "执行任务序列", "TASK_PERFORM_SEQUENCE_2": "执行任务序列（2）",
    "TASK_SCRIPTED_ANIMATION": "脚本动画", "TASK_ENTER_ANIM_SCENE": "进入动画场景",
    "TASK_PICKUP_CARRIABLE_ENTITY": "拾起可搬运物", "TASK_PLACE_CARRIED_ENTITY_AT_COORD": "放下搬运物",
    "TASK_CARRIABLE": "可搬运状态", "TASK_CONFRONT": "对峙",
    "TASK_SET_BLOCKING_OF_NON_TEMPORARY_EVENTS": "屏蔽非临时事件",
    "TASK_SET_CROUCH_MOVEMENT": "设置蹲伏移动", "TASK_PERSISTENT_CHARACTER": "角色常驻",
    "TASK_MOVE_IN_TRAFFIC": "沿交通路线移动", "TASK_MOVE_IN_TRAFFIC_TO_DESTINATION": "沿交通路线去目的地",
    "TASK_MOVE_IN_TRAFFIC_AWAY_FROM_ENTITY": "沿交通路线远离目标",
    "TASK_EXTEND_ROUTE": "延长路线",
}

TASK_DESC = {
    "TASK_PLAY_ANIM": "播放指定动画字典里的一个片段（参数里能看到字典名与片段名）",
    "TASK_PLAY_ANIM_ADVANCED": "播放动画，可控制混合、朝向与进入/退出时间",
    "TASK_PLAY_UPPER_ANIM_FACING_ENTITY": "只播放上半身动画，并让角色转向指定目标",
    "TASK_GO_TO_COORD_ANY_MEANS": "走到一个世界坐标（会自己找路、可上马/上车）",
    "TASK_GO_TO_ENTITY": "走向另一个实体（人/马/物）",
    "TASK_GO_STRAIGHT_TO_COORD": "尽量直线走到坐标，不绕导航网格",
    "TASK_GO_TO_ENTITY_WHILE_AIMING_AT_ENTITY": "一边走位一边举枪瞄准目标",
    "TASK_GO_TO_COORD_WHILE_AIMING_AT_ENTITY": "一边走位一边瞄准另一个实体",
    "TASK_FOLLOW_NAV_MESH_TO_COORD": "沿导航网格（NavMesh）走到坐标，常用于队列/跟车",
    "TASK_FOLLOW_TO_OFFSET_OF_ENTITY": "跟住目标，保持一个固定偏移位（如并排、落后半步）",
    "TASK_FOLLOW_AND_CONVERSE_WITH_PED": "跟着目标走，同时进入交谈状态",
    "TASK_FOLLOW_PAVEMENT_TO_COORD": "沿人行道走到坐标（不横穿路面）",
    "TASK_FOLLOW_WAYPOINT_RECORDING": "按预先录制的路点轨迹移动",
    "TASK_LOOK_AT_ENTITY": "让角色转头/注视某个实体，参数里带持续时间和标志",
    "TASK_LOOK_AT_COORD": "让角色看向一个世界坐标",
    "TASK_CLEAR_LOOK_AT": "取消之前的注视任务，恢复正常视线",
    "TASK_TURN_PED_TO_FACE_ENTITY": "原地转身面向目标实体",
    "TASK_TURN_PED_TO_FACE_COORD": "原地转身面向坐标",
    "TASK_ACHIEVE_HEADING": "把角色朝向转到指定角度",
    "TASK_MOUNT_ANIMAL": "上马（目标必须是马）",
    "TASK_DISMOUNT_ANIMAL": "下马",
    "TASK_ENTER_VEHICLE": "进入载具（马车/火车等）",
    "TASK_LEAVE_VEHICLE": "从载具下来",
    "TASK_LEAVE_ANY_VEHICLE": "从当前任意载具下来",
    "TASK_STAND_STILL": "原地站着不动，持续指定时间",
    "TASK_PAUSE": "暂停当前任务队列，等待恢复",
    "TASK_WANDER_STANDARD": "在给定半径内标准闲逛（随机走走停停）",
    "TASK_WANDER_IN_AREA": "在指定区域内闲逛",
    "TASK_WANDER_IN_VOLUME": "在指定体积（多边形区域）内闲逛",
    "TASK_VEHICLE_DRIVE_WANDER": "驾驶载具在区域内漫游",
    "TASK_SAY": "让角色说一句指定语音",
    "TASK_START_SCENARIO_IN_PLACE": "原地进入一个场景动作（如靠墙、坐下）",
    "TASK_START_SCENARIO_AT_POSITION": "走到场景点并进入场景动作",
    "TASK_START_SCENARIO_IN_PLACE_HASH": "原地进入场景动作（用哈希指定场景）",
    "TASK_USE_SCENARIO_POINT": "使用一个场景点（椅子、吧台、工作台等）",
    "TASK_USE_NEAREST_SCENARIO_CHAIN_TO_COORD": "找最近的场景链并使用（连续场景动作）",
    "TASK_HANDS_UP": "举手投降/示弱",
    "TASK_REACT_AND_FLEE_PED": "先做出反应，再从目标身边逃开",
    "TASK_REACT": "对某个刺激做出反应动作（受惊、后退等）",
    "TASK_SMART_FLEE_PED": "从指定角色身边智能逃跑（会绕开障碍）",
    "TASK_SMART_FLEE_COORD": "从指定坐标方向智能逃跑",
    "TASK_FLEE_PED": "从目标角色身边逃开（基础逃跑）",
    "TASK_FLEE_COORD": "从指定坐标方向逃开",
    "TASK_COMBAT_PED": "把目标设为战斗对象，进入战斗",
    "TASK_COMBAT_HATED_TARGETS": "攻击附近被标记为敌对的目标",
    "TASK_SHOOT_AT_ENTITY": "朝目标射击",
    "TASK_AIM_GUN_AT_ENTITY": "举枪瞄准目标（不一定开火）",
    "TASK_AIM_AT_ENTITY": "瞄准目标（通用瞄准）",
    "TASK_MELEE": "近战攻击",
    "TASK_DUEL": "进入决斗流程",
    "TASK_KNOCKED_OUT": "播放昏迷/倒地状态",
    "TASK_SWAP_WEAPON": "切换手里的武器",
    "TASK_HORSE_ACTION": "让马做特定动作（嘶鸣、踢、抬腿等）",
    "TASK_PERFORM_SEQUENCE": "执行一段预先编排的任务序列（多步动作队列）",
    "TASK_PERFORM_SEQUENCE_2": "执行第二套任务序列接口（多步动作队列）",
    "TASK_SCRIPTED_ANIMATION": "执行脚本动画（按脚本参数播放）",
    "TASK_ENTER_ANIM_SCENE": "进入一段动画场景（anim scene），由场景接管角色",
    "TASK_PICKUP_CARRIABLE_ENTITY": "拾起一个可搬运实体（尸体、箱子等）",
    "TASK_PLACE_CARRIED_ENTITY_AT_COORD": "把扛着/抱着的实体放到指定坐标",
    "TASK_CARRIABLE": "把实体设为可搬运状态",
    "TASK_CONFRONT": "走到目标面前对峙/挑衅",
    "TASK_SET_BLOCKING_OF_NON_TEMPORARY_EVENTS": "屏蔽非临时事件，防止角色被其他 AI 事件打断",
    "TASK_SET_CROUCH_MOVEMENT": "切换角色的蹲伏移动状态（参数 true/false 是开/关）",
    "TASK_PERSISTENT_CHARACTER": "把角色标记为常驻（不被系统回收/保持存在）",
    "TASK_MOVE_IN_TRAFFIC": "按交通规则沿路移动",
    "TASK_MOVE_IN_TRAFFIC_TO_DESTINATION": "按交通规则沿路移动到目的地",
    "TASK_MOVE_IN_TRAFFIC_AWAY_FROM_ENTITY": "按交通规则沿路移动，并远离指定目标（常用于马/车让路）",
    "TASK_EXTEND_ROUTE": "延长当前导航路线",
}

TOKEN_ZH = {
    "PLAY": "播放", "ANIM": "动画", "ANIMATION": "动画", "GO": "前往", "TO": "到",
    "COORD": "坐标", "ENTITY": "实体", "PED": "角色", "FOLLOW": "跟随", "NAV": "导航",
    "MESH": "网格", "LOOK": "注视", "AT": "朝", "CLEAR": "取消", "TURN": "转向",
    "FACE": "面向", "MOUNT": "上马", "DISMOUNT": "下马", "ENTER": "进入", "LEAVE": "离开",
    "VEHICLE": "载具", "STAND": "站", "STILL": "不动", "WANDER": "闲逛", "IN": "在",
    "AREA": "区域", "VOLUME": "体积", "SMART": "智能", "FLEE": "逃跑", "COMBAT": "战斗",
    "SHOOT": "射击", "AIM": "瞄准", "GUN": "枪", "MELEE": "近战", "DUEL": "决斗",
    "SWAP": "切换", "WEAPON": "武器", "HORSE": "马", "ACTION": "动作", "PERFORM": "执行",
    "SEQUENCE": "序列", "SCRIPTED": "脚本", "SCENE": "场景", "PICKUP": "拾起",
    "CARRIABLE": "可搬运", "PLACE": "放置", "CARRIED": "搬运中", "CONFRONT": "对峙",
    "SET": "设置", "CROUCH": "蹲伏", "MOVEMENT": "移动", "PERSISTENT": "常驻",
    "CHARACTER": "角色", "MOVE": "移动", "TRAFFIC": "交通", "DESTINATION": "目的地",
    "AWAY": "远离", "FROM": "从", "REACT": "反应", "USE": "使用", "SCENARIO": "场景",
    "POINT": "点", "HANDS": "手", "UP": "举起", "KNOCKED": "被击倒", "OUT": "出局",
}


def _gloss(api: str) -> str:
    toks = [t for t in api.replace("TASK_", "").split("_") if t]
    return "·".join(TOKEN_ZH.get(t, t.title()) for t in toks)


def _canon(expr: str) -> str:
    e = (expr or "").strip().replace(" ", "").replace("&", "")
    while e.startswith("(") and e.endswith(")"):
        e = e[1:-1]
    return e


def _subst(expr: str, subs: dict) -> str:
    e = expr or ""
    for name, val in (subs or {}).items():
        e = re.sub(r"(?<![A-Za-z0-9_])" + re.escape(name) + r"(?![A-Za-z0-9_])",
                   "(" + str(val) + ")", e)
    return e


def _switch_end(text: str, line: int) -> int:
    starts = [0]
    for i, ch in enumerate(text):
        if ch == "\n":
            starts.append(i + 1)
    if line - 1 >= len(starts):
        return line
    i = starts[line - 1]
    j = text.find("{", i)
    if j < 0 or j - i > 400:
        return line
    depth = 0
    for k in range(j, len(text)):
        if text[k] == "{":
            depth += 1
        elif text[k] == "}":
            depth -= 1
            if depth == 0:
                return text.count("\n", 0, k) + 1
    return line


def _norm_key(k: str) -> str:
    k = re.sub(r"/\*.*?\*/", "", k or "")
    return k.replace(" ", "").replace("\t", "")


STR_ASSIGN = re.compile(
    r'^\s*([A-Za-z_]\w*(?:\[[^\]]*\])?(?:\.f_\d+)?)\s*=\s*"([^"]*)"\s*;', re.M)


def _beat_perf(beat: str) -> dict | None:
    if beat in _PERF_CACHE:
        return _PERF_CACHE[beat]
    p = PERF_SRC / (beat + ".c")
    if not p.exists():
        return None
    text = p.read_text(encoding="utf-8", errors="replace")
    funcs = speech_trace.parse_funcs(text)
    callees = collections.defaultdict(list)
    callers = collections.defaultdict(list)
    for f in funcs.values():
        for m in _CALL_RE.finditer(f.body):
            line = f.line + f.body.count("\n", 0, m.start())
            i = m.end() - 1
            depth = 0
            args = ""
            for j in range(i, len(f.body)):
                if f.body[j] == "(":
                    depth += 1
                elif f.body[j] == ")":
                    depth -= 1
                    if depth == 0:
                        args = f.body[i + 1:j]
                        break
            callees[f.name].append((m.group(1), line, speech_trace.split_top(args)))
            callers[m.group(1)].append((f.name, line))
    strmap = {}
    for m in STR_ASSIGN.finditer(text):
        strmap[_norm_key(m.group(1))] = m.group(2)
    _PERF_CACHE[beat] = {"text": text, "funcs": funcs, "callees": callees, "callers": callers,
                         "strmap": strmap}
    return _PERF_CACHE[beat]


def _api_calls(body: str, base_line: int, lo: int | None = None, hi: int | None = None) -> list:
    out = []
    for m in _API_RE.finditer(body):
        line = base_line + body.count("\n", 0, m.start())
        if lo is not None and line < lo:
            continue
        if hi is not None and line > hi:
            continue
        i = m.end() - 1
        depth = 0
        args = ""
        for j in range(i, len(body)):
            if body[j] == "(":
                depth += 1
            elif body[j] == ")":
                depth -= 1
                if depth == 0:
                    args = body[i + 1:j]
                    break
        out.append({"line": line, "api": m.group(1).strip(), "args": " ".join(args.split())[:400]})
    return out


def _is_perf(api: str) -> bool:
    if not api:
        return False
    if api.startswith("TASK_") or api.startswith("TASK::TASK_"):
        return True
    return "ANIM" in api and api.startswith("PLAY_")


def _group_zh(api: str) -> str:
    if "LOOK" in api:
        return "注视"
    if "TURN" in api:
        return "转向"
    if any(k in api for k in ("GO_TO", "MOVE", "WALK", "RUN", "FLEE", "FOLLOW", "WANDER", "NAV_MESH", "TRAFFIC")):
        return "移动"
    if "ANIM" in api:
        return "动画"
    if any(k in api for k in ("MOUNT", "DISMOUNT", "VEHICLE", "ENTER_", "LEAVE_")):
        return "上下马/载具"
    if "SAY" in api or "SPEECH" in api:
        return "说话"
    if "SCENARIO" in api:
        return "场景动作"
    if any(k in api for k in ("COMBAT", "SHOOT", "AIM", "REACT")):
        return "战斗"
    return "动作"


def _args_brief(args: str) -> str:
    lits = re.findall(r'"([^"]+)"', args)
    if lits:
        return " · ".join(lits[:2])[:90]
    return args[:90]


ANIM_ARGS = {
    "TASK_PLAY_ANIM": (1, 2),
    "TASK_PLAY_ANIM_ADVANCED": (1, 2),
    "TASK_PLAY_UPPER_ANIM_FACING_ENTITY": (1, 2),
    "TASK_DISMOUNT_ANIMAL": (3, 4),
}


def _anim_text(api: str, args: str, strmap: dict) -> tuple:
    """TASK_PLAY_ANIM / 下马这类：把 dict/clip 变量还原成源码里的字符串字面量。"""
    off = ANIM_ARGS.get(api.split("::")[-1])
    if not off or not strmap:
        return "", ""
    parts = speech_trace.split_top(args or "")
    if len(parts) <= max(off):
        return "", ""
    d = strmap.get(_norm_key(parts[off[0]]), "")
    c = strmap.get(_norm_key(parts[off[1]]), "")
    return d, c


def _pretty_args(args: str, roles: dict, aliases: dict, skip=()) -> str:
    """把参数里的实体表达式换成角色名/变量别名（能换才换，换不了保留原文）。"""
    parts = speech_trace.split_top(args or "")
    out = []
    for idx, p in enumerate(parts):
        if idx in skip:
            continue
        c = _canon(p)
        if c in roles:
            out.append(roles[c])
            continue
        base = re.sub(r"\[.*$", "", c).split(".")[0]
        if base in aliases:
            out.append(aliases[base])
            continue
        hit = next((v for v in aliases if v in p), None)
        if hit:
            out.append(aliases[hit])
            continue
        out.append(" ".join(str(p).split()))
    return ", ".join(x for x in out if x)


_VIEWER_CACHE: dict = {}


def _viewer_data(beat: str) -> dict:
    """读 export/script_viewer/data/<beat>.js：逐行中文注释 + 变量别名。"""
    if beat in _VIEWER_CACHE:
        return _VIEWER_CACHE[beat]
    data = {"notes": {}, "vars": {}}
    try:
        p = ROOT / "export" / "script_viewer" / "data" / (beat + ".js")
        if p.exists():
            text = p.read_text(encoding="utf-8", errors="replace")
            i = text.find("window.__SCRIPT__=")
            if i >= 0:
                obj = json.loads(text[i + len("window.__SCRIPT__="):].rstrip().rstrip(";"))
                data["notes"] = obj.get("notes") or {}
                data["vars"] = ((obj.get("names") or {}).get("vars")) or {}
    except Exception as exc:
        print(f"WARN 读取逐行注释失败 {beat}: {exc}", flush=True)
    _VIEWER_CACHE[beat] = data
    return data


def _node_ranges(data: dict, m: str, n: str, text: str, funcs: dict) -> list:
    out = []
    for mach in data.get("machines") or []:
        if str(mach.get("id")) != str(m):
            continue
        for site in list(mach.get("case_sites") or []) + list(mach.get("alias_case_sites") or []):
            cases = sorted(site.get("cases") or [], key=lambda c: c.get("line") or 0)
            fn = site.get("function")
            f = funcs.get(fn)
            if not f or not cases:
                continue
            sw_end = min(f.line + f.body.count("\n"), _switch_end(text, site.get("switch_line") or 0))
            for i, c in enumerate(cases):
                if str(c.get("value")) != str(n):
                    continue
                start = c.get("line") or 0
                end = (cases[i + 1].get("line") - 1) if i + 1 < len(cases) else sw_end
                out.append({"func": fn, "start": start, "end": min(end, sw_end),
                            "switch_line": site.get("switch_line") or 0})
    return out


def node_perf(beat: str, m: str, n: str) -> dict:
    path = multism_index().get(beat)
    if path is None:
        return {"ok": False, "error": f"{beat} 没有多状态机 JSON"}
    data = json.loads(path.read_text(encoding="utf-8"))
    mach = next((x for x in data.get("machines") or [] if str(x.get("id")) == str(m)), None)
    if mach is None:
        return {"ok": False, "error": f"找不到状态机 {m}"}
    node = next((x for x in mach.get("nodes") or [] if str(x.get("id")) == str(n)), None)
    if node is None:
        return {"ok": False, "error": f"找不到节点 {m}.{n}"}
    cache = _beat_perf(beat)
    text = cache["text"] if cache else ""
    funcs = cache["funcs"] if cache else {}
    ranges = _node_ranges(data, m, n, text, funcs)

    roles = ((speech_data().get("beats") or {}).get(beat) or {}).get("roles") or {}
    vd = _viewer_data(beat)
    notes = vd.get("notes") or {}
    aliases = vd.get("vars") or {}
    strmap = (cache or {}).get("strmap") or {}
    calls = ((speech_data().get("beats") or {}).get(beat) or {}).get("calls") or []
    dialogue = []
    for idx, c in enumerate(calls):
        if not any(str(x.get("m")) == str(m) and str(x.get("n")) == str(n) for x in (c.get("nodes") or [])):
            continue
        dialogue.append({
            "i": idx, "line": c.get("line"), "fn": c.get("fn"), "who": c.get("who"),
            "speaker": c.get("speaker"), "zh": c.get("zh"), "en": c.get("en"),
            "expr": c.get("expr") or "", "names": c.get("names") or [],
            "bank": c.get("bank"), "stream": c.get("stream"), "play_stream": c.get("play_stream"),
            "key": c.get("key"), "src": c.get("src"),
        })

    found = {}

    def add_action(a, subs):
        key = (a["line"], a["api"])
        if key in found:
            return
        found[key] = {"line": a["line"], "api": a["api"], "args": _subst(a["args"], subs)}

    if cache:
        for r in ranges:
            for a in _api_calls(text, 1, r["start"], r["end"]):
                add_action(a, {})
            seeds = []
            for callee, cl, args in cache["callees"].get(r["func"], []):
                if not (r["start"] <= cl <= r["end"]):
                    continue
                f = funcs.get(callee)
                subs = {}
                if f:
                    for k, (_t, pn) in enumerate(f.params):
                        if k < len(args):
                            subs[pn] = args[k]
                seeds.append((callee, 0, subs))
            seen = set()
            q = seeds
            while q:
                fn, d, subs = q.pop(0)
                if fn in seen or d > 3 or fn not in funcs:
                    continue
                seen.add(fn)
                f = funcs[fn]
                for a in _api_calls(f.body, f.line):
                    add_action(a, subs)
                for callee, _cl, args in cache["callees"].get(fn, []):
                    cf = funcs.get(callee)
                    nsubs = {}
                    if cf:
                        for k, (_t, pn) in enumerate(cf.params):
                            if k < len(args):
                                nsubs[pn] = _subst(args[k], subs)
                    q.append((callee, d + 1, nsubs))

    actions = []
    for (line, api), a in sorted(found.items()):
        if not _is_perf(api):
            continue
        args = a["args"]
        ent = speech_trace.split_top(args)[0] if args else ""
        who = roles.get(_canon(ent), "")
        if not who and ent:
            base = re.sub(r"\[.*$", "", _canon(ent)).split(".")[0]
            if base in aliases:
                who = aliases[base]
            else:
                hit = next((v for v in aliases if v in ent), None)
                if hit:
                    who = aliases[hit]
                elif "Param" in ent or "->" in ent:
                    who = "helper 参数"
                elif _canon(ent) == "Global_35":
                    who = "玩家"
        base_api = api.split("::")[-1]
        note = notes.get(str(line)) or []
        meaning = note[1] if isinstance(note, list) and len(note) > 1 else ""
        anim_dict, anim_clip = _anim_text(api, args, strmap)
        anim_text = ("%s / %s" % (anim_dict, anim_clip)) if anim_dict and anim_clip else (anim_clip or anim_dict)
        anim_off = ANIM_ARGS.get(base_api) or ()
        actions.append({
            "line": line, "api": api,
            "zh": TASK_ZH.get(base_api) or _gloss(base_api),
            "desc": TASK_DESC.get(base_api, "" if base_api in TASK_ZH else "按英文名直译，未人工释义"),
            "meaning": meaning,
            "anim_text": anim_text,
            "group": _group_zh(base_api),
            "args": _args_brief(args),
            "args_pretty": _pretty_args(args, roles, aliases, anim_off),
            "who": who, "entity": _canon(ent)[:80],
        })
        if len(actions) >= 80:
            break

    return {
        "ok": True,
        "beat": beat,
        "m": m,
        "n": n,
        "machine": {"id": mach.get("id"), "var": mach.get("var"), "name": mach.get("name") or "",
                    "entry": mach.get("entry")},
        "node": {"id": node.get("id"), "title": node.get("title") or "", "kind": node.get("kind"),
                 "source": node.get("source") or "", "details": node.get("details") or []},
        "ranges": ranges,
        "actions": actions,
        "dialogue": dialogue,
        "json": str(path),
    }


def stats_payload() -> dict:
    banks = len({row["bank"] for row in ds.ROWS}) if ds.ROWS else 0
    graphs = graph_index()
    graph_paths_text = ";".join(str(p) for p in graphs.values())
    sp = speech_data().get("totals") or {}
    return {
        "ok": True,
        "events": len(EVENTS),
        "speech_calls": sp.get("total", 0),
        "speech_named": sp.get("named", 0),
        "speech_audio": sp.get("audio_stream", 0),
        "speech_zh": sp.get("zh", 0),
        "speech_beats": len((speech_data().get("beats") or {})),
        "yldb_rows": len(ds.ROWS),
        "ocr_rows": len(ds.OCR),
        "banks": banks,
        "task_banks": len(ds.TASKS),
        "audio_lines": len(ds.audio_index()),
        "script_events": sum(1 for e in EVENTS if (SCRIPT_DIR / "data" / f"{e['beat']}.js").exists()),
        "graph_json": len(graphs),
        "graph_multism": len(multism_index()),
        "graph_png": sum(1 for e in EVENTS if (PNG_DIR / f"sm_{e['no']:03d}.png").exists()),
        "graph_json_path": graph_paths_text,
        "graph_multism_path": "; ".join(str(p) for p in multism_index().values()),
        "shell_sha16": _sha16(SHELL),
        "script_shell_sha16": _sha16(TOOLS / "rdr2_script_viewer_shell.html"),
        "script_index_sha16": _sha16(SCRIPT_DIR / "index.html"),
        "port": _PORT,
    }


_PORT = 8792


class Handler(BaseHTTPRequestHandler):
    server_version = "RDR2EventStudio/1.0"

    def log_message(self, fmt, *args):
        print("%s - %s" % (self.address_string(), fmt % args), flush=True)

    def send_bytes(self, raw: bytes, ctype: str, code: int = 200):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        try:
            self.wfile.write(raw)
        except BrokenPipeError:
            pass

    def send_json(self, obj, code: int = 200):
        raw = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_bytes(raw, "application/json; charset=utf-8", code)

    def do_GET(self):
        u = urlparse(self.path)
        path = u.path
        qs = parse_qs(u.query)

        try:
            if path in ("/", "/index.html"):
                return self.send_bytes(SHELL.read_bytes(), "text/html; charset=utf-8")
            if path == "/api/health" or path == "/api/stats":
                return self.send_json(stats_payload())
            if path == "/api/events":
                return self.send_json({
                    "ok": True,
                    "events": event_list(),
                    "tools": tool_list(),
                    "total": len(EVENTS),
                })
            if path == "/api/graph/node":
                beat = (qs.get("beat") or ["beat_injured_rider"])[0]
                m = (qs.get("m") or [""])[0]
                n = (qs.get("n") or [""])[0]
                return self.send_json(node_perf(beat, m, n))
            if path == "/api/graph":
                beat = (qs.get("beat") or ["beat_injured_rider"])[0]
                mode = (qs.get("mode") or ["auto"])[0]
                return self.send_json(graph_payload(beat, mode))
            if path in ("/api/speech", "/api/speech/beat"):
                beat = (qs.get("beat") or ["beat_injured_rider"])[0]
                return self.send_json(speech_payload(beat))
            if path == "/api/video":
                beat = (qs.get("beat") or [""])[0]
                pages = video_map.pages_for(beat) if beat else []
                return self.send_json({"ok": True, "bv": video_map.BV, "beat": beat, "pages": pages})
            if path == "/api/speech/audio":
                beat = (qs.get("beat") or [""])[0]
                try:
                    idx = int((qs.get("i") or ["-1"])[0])
                except ValueError:
                    idx = -1
                return self.send_json(speech_audio(beat, idx))
            if path in ("/api/dialogue/stats",):
                return self.send_json(stats_payload())
            if path in ("/api/dialogue/search", "/api/search"):
                q = (qs.get("q") or [""])[0]
                bank = (qs.get("bank") or [""])[0]
                exact = (qs.get("exact") or ["0"])[0] in ("1", "true", "yes")
                source = (qs.get("source") or ["all"])[0]
                try:
                    limit = max(1, min(200, int((qs.get("limit") or ["60"])[0])))
                except ValueError:
                    limit = 60
                return self.send_json(ds.search(q, limit=limit, bank=bank, exact=exact, source=source))
            if path == "/api/dialogue/audio":
                return self.send_json(ds.audio_for((qs.get("key") or [""])[0], (qs.get("bank") or [""])[0]) or {})
            if path.startswith("/audio/"):
                name = unquote(path[len("/audio/"):]).lstrip("/")
                for base in (ds.WEB / "audio", ROOT / "export" / "story" / "audio"):
                    target = (base / name).resolve()
                    if str(target).startswith(str(base.resolve())) and target.exists() and target.is_file():
                        return self.send_bytes(target.read_bytes(), "audio/wav")
                return self.send_json({"ok": False, "error": "audio not found"}, 404)
            if path.startswith("/graph/png/"):
                name = unquote(path[len("/graph/png/"):])
                m = _PNG_RE.match(name)
                if not m:
                    return self.send_json({"ok": False, "error": "只允许 sm_NNN.png"}, 403)
                target = PNG_DIR / name
                if not target.exists():
                    return self.send_json({"ok": False, "error": "图片不存在"}, 404)
                return self.send_bytes(target.read_bytes(), "image/png")
            if path.startswith("/script/"):
                return self.send_static(SCRIPT_DIR, path[len("/script/"):])
            return self.send_json({"ok": False, "error": "not found"}, 404)
        except Exception as exc:  # keep the studio alive; report the actual error
            import traceback
            traceback.print_exc()
            return self.send_json({"ok": False, "error": str(exc)}, 500)

    def send_static(self, base: Path, rel: str):
        rel = unquote(rel).lstrip("/")
        target = (base / rel).resolve()
        if not str(target).startswith(str(base.resolve())):
            return self.send_json({"ok": False, "error": "forbidden"}, 403)
        if not target.exists() or not target.is_file():
            return self.send_json({"ok": False, "error": f"missing static: {rel}"}, 404)
        ctype = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
        if target.suffix.lower() == ".js":
            ctype = "application/javascript; charset=utf-8"
        elif target.suffix.lower() == ".svg":
            ctype = "image/svg+xml"
        return self.send_bytes(target.read_bytes(), ctype)


def warm_all(verbose: bool = True) -> tuple[int, int]:
    """把所有多状态机图渲染进磁盘缓存（已是最新的跳过）。返回 (新渲染数, 总数)。"""
    idx = multism_index()
    done = 0
    for i, (beat, path) in enumerate(sorted(idx.items()), 1):
        try:
            mtime = path.stat().st_mtime_ns
            p = SVG_CACHE / f"{beat}.svg"
            if p.exists() and p.stat().st_mtime_ns >= mtime:
                continue
            data = json.loads(path.read_text(encoding="utf-8"))
            if multism_tool.validate(data):
                continue
            _cached_svg(beat, mtime, data)
            done += 1
            if verbose:
                print(f"[warm] {i}/{len(idx)} {beat}", flush=True)
        except Exception as exc:
            print(f"[warm] skip {beat}: {exc}", flush=True)
    return done, len(idx)


def main(argv=None):
    global MANIFEST
    ap = argparse.ArgumentParser(description="RDR2 随机事件工作台（三个 tab 的统一入口）")
    ap.add_argument("--port", type=int, default=8792)
    ap.add_argument("--open", action="store_true", help="启动后打开浏览器")
    ap.add_argument("--skip-dialogue-index", action="store_true", help="跳过 yldb/OCR 索引（只调 UI 时用）")
    ap.add_argument("--warm", action="store_true", help="预渲染全部 SVG 缓存后退出")
    ap.add_argument("--no-warm", action="store_true", help="启动时不在后台预热 SVG 缓存")
    args = ap.parse_args(argv)
    global _PORT
    _PORT = args.port

    if not SHELL.exists():
        sys.exit(f"缺少页面：{SHELL}")
    if not SCRIPT_DIR.exists():
        sys.exit(f"缺少阅读器数据：{SCRIPT_DIR}（先跑 tools/rdr2_script_viewer.py --manifest-only）")
    MANIFEST = _manifest()
    sync_graph()
    print(f"shell: {SHELL}", flush=True)
    print(f"script: {SCRIPT_DIR}  manifest={len(MANIFEST)}", flush=True)
    print(f"graph: {GRAPH_JSON}  png={PNG_DIR}", flush=True)

    if args.skip_dialogue_index:
        print("WARN --skip-dialogue-index：台词检索不可用", flush=True)
    else:
        print("loading yldb/OCR index ...", flush=True)
        ds.ROWS, ds.TASKS, ds.OCR = ds.build_data()
        print(f"dialogue index: {len(ds.ROWS):,} yldb / {len(ds.OCR):,} OCR", flush=True)

    if args.warm:
        n, total = warm_all()
        print(f"[warm] rendered {n} / {total} graphs -> {SVG_CACHE}", flush=True)
        return 0
    if not args.no_warm:
        threading.Thread(target=warm_all, kwargs={"verbose": False}, daemon=True).start()

    srv = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    url = f"http://127.0.0.1:{args.port}/"
    print(f"READY {url}", flush=True)
    print("tabs: #dialogue / #script?beat=beat_injured_rider / "
          "#speech?beat=beat_injured_rider / #graph?beat=beat_injured_rider", flush=True)
    if args.open:
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()


if __name__ == "__main__":
    main()
