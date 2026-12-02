#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""RDR2 随机事件工作台（统一入口）：一个本地服务，三个 tab。

    tab 1  台词检索   ← dialogue_server 的 yldb / OCR / 任务索引
    tab 2  脚本解读   ← export/script_viewer（116 事件阅读器，iframe 嵌入）
    tab 3  状态机     ← _scratch/state_graphs_20261127 的 JSON + 暗色 SVG；
                        其余事件回退到 03_成品/状态图/sm_NNN.png

启动：
    python -X utf8 tools/rdr2_event_studio.py --open
    python -X utf8 tools/rdr2_event_studio.py --port 8792

只监听 127.0.0.1，不对外网开放。页面真身 = tools/rdr2_event_studio_shell.html。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import mimetypes
import os
import re
import shutil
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
import rdr2_state_graph as graph_tool  # noqa: E402
import rdr2_state_graph_multism as multism_tool  # noqa: E402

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
        notes = (data.get("meta") or {}).get("notes") or []
        return {
            "ok": True,
            "mode": "json",
            "beat": beat,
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


def stats_payload() -> dict:
    banks = len({row["bank"] for row in ds.ROWS}) if ds.ROWS else 0
    graphs = graph_index()
    graph_paths_text = ";".join(str(p) for p in graphs.values())
    return {
        "ok": True,
        "events": len(EVENTS),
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
            if path == "/api/graph":
                beat = (qs.get("beat") or ["beat_injured_rider"])[0]
                mode = (qs.get("mode") or ["auto"])[0]
                return self.send_json(graph_payload(beat, mode))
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
          "#graph?beat=beat_injured_rider", flush=True)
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
