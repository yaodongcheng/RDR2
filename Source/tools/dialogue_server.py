#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""本地交互查询：中文台词 -> yldb 文件 / 偏移 / 任务 / 脚本 / OCR。

启动：
    python -X utf8 tools/dialogue_server.py
然后打开：
    http://127.0.0.1:8790/

只监听 127.0.0.1，不对外网开放。
"""
from __future__ import annotations

import argparse
import json
import os
import struct
import sys
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, unquote, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent))
from find_dialogue import LANG, ROOT, load_bank_tasks, load_ocr, load_rows, norm  # noqa: E402

WEB = ROOT / "export" / "dialogue_search"
# 页面真身 = git 仓库里的 tools/dialogue_search_shell.html（2026-11-28 移入）；
# D 盘 export/dialogue_search/index.html 只是副本，服务优先用 tools 那份。
SHELL = Path(__file__).resolve().parent / "dialogue_search_shell.html"
FALLBACK = WEB / "index.html"
INDEX = SHELL if SHELL.exists() else FALLBACK

# ---- 音频定位（2026-11-28）：台词 → wave 名 / 语音包 .awc / 包内条目哈希 ----
AUDIO_JSON = ROOT / "export" / "story" / "dialogue_audio.json"
AUDIO_EXACT_JSON = ROOT / "export" / "story" / "dialogue_audio_exact.json"
ATTR_JSON = ROOT / "export" / "story" / "dialogue_attribution.json"
AUDIO_DIRS = [WEB / "audio", ROOT / "export" / "story" / "audio", ROOT / "export" / "story" / "audio_banks"]
VGM = ROOT / "_scratch" / "speech" / "vgmstream" / "vgmstream-cli.exe"
_AUDIO: dict | None = None
_EXACT: dict | None = None
_ATTR: dict | None = None
_BANK_ASR: dict[str, dict] = {}
_WAVE: dict | None = None


def wave_audio() -> dict:
    global _WAVE
    if _WAVE is None:
        try:
            _WAVE = json.loads((ROOT / "export" / "story" / "wave_audio.json").read_text(encoding="utf-8"))
        except Exception:
            _WAVE = {}
    return _WAVE


def bank_asr(bank: str) -> dict:
    b = bank[:-5] if (bank or "").lower().endswith(".yldb") else (bank or "")
    if b in _BANK_ASR:
        return _BANK_ASR[b]
    p = ROOT / "export" / "story" / "bank_audio_asr" / (b + ".json")
    try:
        _BANK_ASR[b] = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    except Exception:
        _BANK_ASR[b] = {}
    return _BANK_ASR[b]


def attribution() -> dict:
    global _ATTR
    if _ATTR is None:
        try:
            _ATTR = json.loads(ATTR_JSON.read_text(encoding="utf-8"))
        except Exception:
            _ATTR = {}
    return _ATTR


def exact_audio() -> dict:
    global _EXACT
    if _EXACT is None:
        try:
            _EXACT = json.loads(AUDIO_EXACT_JSON.read_text(encoding="utf-8"))
        except Exception:
            _EXACT = {}
    return _EXACT


def _decode_exact(k: str, ex: dict) -> Path | None:
    """把 AWC 里指定 stream 解成 export/dialogue_search/audio/<key>.wav。"""
    out = WEB / "audio" / (k + ".wav")
    if out.exists() and out.stat().st_size > 1000:
        return out
    if not VGM.exists():
        return None
    awc = ROOT / ex.get("awc", "")
    if not awc.exists():
        return None
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".awc")
    try:
        if not tmp.exists() or tmp.stat().st_size != awc.stat().st_size:
            tmp.write_bytes(awc.read_bytes())
        import subprocess
        r = subprocess.run([str(VGM), "-s", str(ex["stream"]), "-o", str(out), str(tmp)],
                           capture_output=True, timeout=60)
        if r.returncode != 0 or not out.exists():
            return None
        return out
    except Exception:
        return None
    finally:
        try:
            tmp.unlink()
        except Exception:
            pass


def audio_index() -> dict:
    global _AUDIO
    if _AUDIO is None:
        try:
            _AUDIO = json.loads(AUDIO_JSON.read_text(encoding="utf-8"))
        except Exception:
            _AUDIO = {}
    return _AUDIO


def audio_for(key: str, bank: str = "") -> dict | None:
    """给一个 yldb key 补音频：精确 stream → 该 bank 的 ASR 缓存 → 旧 wave/包定位。"""
    k = (key or "").upper().replace("0X", "").strip()
    if not k:
        return None
    ex = exact_audio().get(k)
    if not ex and bank:
        ba = bank_asr(bank).get(k)
        if ba:
            ex = dict(ba)
            ex.setdefault("source", "bank_asr")
            ex.setdefault("context", "BANK_ASR")
            ex.setdefault("line_name", "BANK_ASR")
    if not ex:
        w = wave_audio().get(k)
        if w:
            ex = dict(w)
            ex.setdefault("source", "wave_hash")
            ex.setdefault("context", "WAVE_HASH")
            ex.setdefault("line_name", w.get("wave", "WAVE_HASH"))
    if ex:
        out = dict(ex)
        p = _decode_exact(k, ex)
        if p:
            out["src"] = "/audio/" + p.name
            out["bytes"] = p.stat().st_size
        return out
    a = audio_index().get(k)
    if not a:
        return None
    out = dict(a)
    for w in (a.get("wave") or "").split(";"):
        w = w.strip()
        if not w:
            continue
        for ext in (".ogg", ".wav", ".mp3", ".opus"):
            for d in AUDIO_DIRS:
                p = d / (w + ext)
                if p.exists():
                    out["src"] = "/audio/" + p.name
                    out["bytes"] = p.stat().st_size
                    break
            if out.get("src"):
                break
        if out.get("src"):
            break
    return out



def build_data():
    print("loading yldb dialogue ...", flush=True)
    rows = []
    for bank, off, text in load_rows():
        n = norm(text)
        if n:
            rows.append({"bank": bank, "offset": off, "text": text, "n": n})
    tasks = {k: v for k, v in load_bank_tasks().items()}
    ocr = []
    for r in load_ocr():
        n = norm(r["text"])
        if n:
            r = dict(r)
            r["n"] = n
            ocr.append(r)
    print(f"loaded {len(rows):,} yldb rows / {len(ocr):,} OCR rows", flush=True)
    return rows, tasks, ocr


ROWS: list[dict] = []
TASKS: dict = {}
OCR: list[dict] = []
KEYMAPS: dict[str, dict[int, int]] = {}
EN_CACHE: dict[str, bytes] = {}
EN_DIRS = [
    ROOT / "raw" / "story" / "lang_en" / "yldb",
    ROOT / "raw" / "story" / "lang" / "american",
    ROOT / "raw" / "story" / "lang_en_rel" / "out",
]


def _u32(data, off):
    return struct.unpack_from("<I", data, off)[0]


def _read_hash(data, h):
    packed = struct.pack("<I", h)
    off = data.find(packed)
    if off < 0:
        return ""
    try:
        node = _u32(data, off + 8)
        n = node - 0x50000000
        if n + 0x30 > len(data):
            return ""
        sp = _u32(data, n + 0x20)
        ln = _u32(data, n + 0x28)
        s = sp - 0x50000000 + 0x10
        raw = data[s:s + max(ln, 1)].lstrip(b"\x00").rstrip(b"\x00")
        return raw.decode("utf-8", "replace")
    except Exception:
        return ""


def _keymap(bank: str):
    if bank in KEYMAPS:
        return KEYMAPS[bank]
    p = LANG / bank
    if not p.exists():
        KEYMAPS[bank] = {}
        return KEYMAPS[bank]
    data = p.read_bytes()
    m = {}
    # yldb hash table: +0 hash, +8 node_ptr; node +0x20 str_ptr, +0x28 len
    for off in range(0, max(0, len(data) - 16)):
        try:
            node = _u32(data, off + 8)
        except Exception:
            break
        if not (0x50000000 <= node < 0x50000000 + len(data)):
            continue
        n = node - 0x50000000
        if n + 0x30 > len(data):
            continue
        try:
            sp = _u32(data, n + 0x20)
            ln = _u32(data, n + 0x28)
        except Exception:
            continue
        if not (0x50000000 <= sp < 0x50000000 + len(data)) or ln <= 0:
            continue
        s = sp - 0x50000000 + 0x10
        if s < len(data):
            m[s] = _u32(data, off)
    KEYMAPS[bank] = m
    return m


def _en_data(bank: str):
    if bank in EN_CACHE:
        return EN_CACHE[bank]
    for d in EN_DIRS:
        p = d / bank
        if p.exists():
            EN_CACHE[bank] = p.read_bytes()
            return EN_CACHE[bank]
    EN_CACHE[bank] = b""
    return b""


def line_info(bank: str, text: str, dump_offset: str):
    """给一条中文行补 key hash / 英文行。失败就返回空，不猜。"""
    try:
        data = (LANG / bank).read_bytes()
    except Exception:
        return {}
    # dump 的 offset 是去掉 16 字节 RSC8 头之后的偏移；优先用 offset+16 精确定位，
    # 避免 data.find(text) 命中更长的兄弟字符串（短标签/重复文本会串 key）。
    keymap = _keymap(bank)
    h = None
    pos = None
    try:
        pos = int(str(dump_offset), 16) + 16
    except Exception:
        pos = None
    if pos is not None and pos in keymap:
        h = keymap[pos]
    if h is None:
        # 回退：按文本首次出现定位
        pos = data.find(text.encode("utf-8"))
        if pos < 0:
            pos = data.find(text.replace("~z~", "").encode("utf-8"))
        if pos < 0:
            return {}
        for cand in (pos, max(0, pos - 3)):
            if cand in keymap:
                h = keymap[cand]
                break
    if h is None:
        return {}
    en = _read_hash(_en_data(bank), h) if _en_data(bank) else ""
    return {"key": f"0x{h:08X}", "en": en}


def voice_label(bank: str) -> str:
    """把 ped/事件 bank 名翻成可读语音库说明（不是任务，只是说话人库）。"""
    b = (bank or '').replace('.yldb', '')
    if not b:
        return ''
    if b.startswith('0x'):
        return '事件/任务语音库 ' + b
    low = b.lower()
    actor = ''
    for token, label in (
        ('a_f_m', '成年女性'), ('a_m_m', '成年男性'), ('g_f_m', '帮派女性'),
        ('g_m_m', '帮派男性'), ('u_f_m', '独特女性'), ('u_m_m', '独特男性'),
        ('s_f_m', '场景女性'), ('s_m_m', '场景男性'), ('a_f_y', '年轻女性'),
        ('a_m_y', '年轻男性'), ('cs_', '过场角色'),
    ):
        if token in low:
            actor = label
            break
    desc = []
    for token, label in (
        ('civ', '平民'), ('poor', '贫民'), ('rich', '富人'), ('white', '白人'),
        ('black', '黑人'), ('avoid', '避让'), ('aggressive', '好斗'),
        ('timid', '胆小'), ('rancher', '农夫'), ('doctor', '医生'),
        ('skpguard', '守卫'), ('law', '执法'), ('prostitute', '妓女'),
        ('laborer', '劳工'), ('townfolk', '镇民'),
    ):
        if token in low:
            desc.append(label)
    if 'rider' in low:
        actor = actor or '骑手'
    if 'john_player' in low:
        actor = '约翰（玩家）'
    if 'arthur' in low:
        actor = '亚瑟（玩家）'
    extra = '·'.join(dict.fromkeys(desc))
    parts = [x for x in (actor, extra) if x]
    txt = ' '.join(parts) if parts else '语音库'
    return '%s（%s）' % (txt, b)


def search(q: str, limit: int = 60, bank: str = "", exact: bool = False, source: str = "all"):
    qn = norm(q)
    if not qn:
        return {"query": q, "yldb": [], "ocr": [], "total": 0, "truncated": False}

    out = []
    if source in ("all", "yldb"):
        for r in ROWS:
            if bank and r["bank"] != bank:
                continue
            if exact:
                if r["n"] != qn:
                    continue
            elif qn not in r["n"]:
                continue
            # 同文优先，其次前缀，再按文本长度
            score = 0 if r["n"] == qn else (1 if r["n"].startswith(qn) else 2)
            out.append((score, len(r["text"]), r))
        out.sort(key=lambda x: (x[0], x[1], x[2]["bank"], x[2]["offset"]))
        total = len(out)
        out = out[:limit]
        yldb = []
        for _, _, r in out:
            info = line_info(r["bank"], r["text"], r["offset"])
            kk = (info.get("key", "") or "").upper().replace("0X", "").strip()
            attr = attribution().get(kk, {})
            yldb.append({
                "bank": r["bank"],
                "offset": r["offset"],
                "text": r["text"],
                "path": str(LANG / r["bank"]),
                "tasks": TASKS.get(r["bank"], []),
                "key": info.get("key", ""),
                "en": info.get("en", ""),
                "audio": audio_for(info.get("key", ""), r["bank"]),
                "events": attr.get("events", []),
                "missions": attr.get("missions", []),
                "conversation": attr.get("conversation", ""),
                "voice": voice_label(r["bank"]),
            })
    else:
        total = 0
        yldb = []

    ocr_out = []
    if source in ("all", "ocr"):
        for r in OCR:
            if exact:
                if r["n"] != qn:
                    continue
            elif qn not in r["n"]:
                continue
            ocr_out.append(r)
        ocr_total = len(ocr_out)
        ocr_out = ocr_out[:limit]
    else:
        ocr_total = 0

    return {
        "query": q,
        "yldb": yldb,
        "ocr": ocr_out,
        "total": total,
        "ocr_total": ocr_total,
        "truncated": total > len(yldb),
    }


class Handler(BaseHTTPRequestHandler):
    server_version = "RDR2DialogueSearch/1.0"

    def log_message(self, fmt, *args):
        print("%s - %s" % (self.address_string(), fmt % args), flush=True)

    def send_json(self, obj, code=200):
        raw = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        u = urlparse(self.path)
        if u.path == "/api/stats":
            self.send_json({
                "yldb_rows": len(ROWS),
                "ocr_rows": len(OCR),
                "banks": len({r["bank"] for r in ROWS}),
                "task_banks": len(TASKS),
                "audio_lines": len(audio_index()),
                "root": str(ROOT),
            })
            return
        if u.path == "/api/audio":
            qs = parse_qs(u.query)
            k = (qs.get("key") or [""])[0]
            bank = (qs.get("bank") or [""])[0]
            self.send_json(audio_for(k, bank) or {})
            return
        if u.path == "/api/search":
            qs = parse_qs(u.query)
            q = (qs.get("q") or [""])[0]
            bank = (qs.get("bank") or [""])[0]
            exact = (qs.get("exact") or ["0"])[0] in ("1", "true", "yes")
            source = (qs.get("source") or ["all"])[0]
            try:
                limit = max(1, min(200, int((qs.get("limit") or ["60"])[0])))
            except ValueError:
                limit = 60
            try:
                self.send_json(search(q, limit=limit, bank=bank, exact=exact, source=source))
            except Exception as e:
                self.send_json({"error": str(e)}, 500)
            return

        # static
        if u.path in ("/", "/index.html"):
            p = INDEX
        else:
            rel = unquote(u.path).lstrip("/")
            p = (WEB / rel).resolve()
            if not str(p).startswith(str(WEB.resolve())):
                self.send_error(403)
                return
        if not p.exists() or not p.is_file():
            self.send_error(404)
            return
        ctype = {
            ".html": "text/html; charset=utf-8",
            ".css": "text/css; charset=utf-8",
            ".js": "application/javascript; charset=utf-8",
            ".png": "image/png",
            ".svg": "image/svg+xml",
            ".wav": "audio/wav",
            ".ogg": "audio/ogg",
            ".mp3": "audio/mpeg",
        }.get(p.suffix.lower(), "application/octet-stream")
        raw = p.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)


def main():
    global ROWS, TASKS, OCR
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8790)
    ap.add_argument("--open", action="store_true", help="启动后打开浏览器")
    args = ap.parse_args()

    if not INDEX.exists():
        sys.exit(f"缺少页面：{SHELL}（回退路径也缺：{FALLBACK}）")
    print(f"page: {INDEX}", flush=True)
    if INDEX != SHELL:
        print(f"WARN 页面真身缺失，回退到 D 盘副本：{FALLBACK}", flush=True)
    elif FALLBACK.exists() and FALLBACK.read_bytes() != SHELL.read_bytes():
        print("WARN D 盘副本 export/dialogue_search/index.html 与 tools 真身不一致（服务用的是 tools 那份）", flush=True)
    ROWS, TASKS, OCR = build_data()

    srv = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    url = f"http://127.0.0.1:{args.port}/"
    print(f"READY {url}", flush=True)
    print(f"stats: {len(ROWS):,} yldb / {len(OCR):,} OCR / {len({r['bank'] for r in ROWS}):,} banks", flush=True)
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