#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""RDR2 中文台词反查器（Tkinter 桌面版，不需要浏览器/服务）。

启动：
    python -X utf8 tools/dialogue_gui.py

只读本地 yldb / OCR / 任务映射，不联网。
"""
from __future__ import annotations

import argparse
import sys
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import ttk

sys.path.insert(0, str(Path(__file__).resolve().parent))

from find_dialogue import LANG, ROOT, load_bank_tasks, load_ocr, load_rows, norm  # noqa: E402
from dialogue_server import line_info  # noqa: E402

BG = "#0f1216"
PANEL = "#171b21"
PANEL2 = "#1c222a"
LINE = "#2c343e"
INK = "#e8ebef"
DIM = "#8f99a5"
GOLD = "#d9a441"
GREEN = "#63a878"
RED = "#c46a5a"
BLUE = "#7da7cc"
MONO = ("Cascadia Code", 10)


def do_search(rows, ocr, tasks, q, source="all", exact=False, bank="", limit=100):
    qn = norm(q)
    if not qn:
        return [], [], 0.0
    t0 = time.perf_counter()
    out = []
    if source in ("all", "yldb"):
        for r in rows:
            if bank and r["bank"] != bank:
                continue
            if exact:
                if r["n"] != qn:
                    continue
            elif qn not in r["n"]:
                continue
            score = 0 if r["n"] == qn else (1 if r["n"].startswith(qn) else 2)
            out.append((score, len(r["text"]), r))
        out.sort(key=lambda x: (x[0], x[1], x[2]["bank"], x[2]["offset"]))
        out = [r for _, _, r in out[:limit]]
    ocr_out = []
    if source in ("all", "ocr"):
        for r in ocr:
            if exact:
                if r["n"] != qn:
                    continue
            elif qn not in r["n"]:
                continue
            ocr_out.append(r)
        ocr_out = ocr_out[:limit]
    return out, ocr_out, (time.perf_counter() - t0) * 1000


class App:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.rows = []
        self.ocr = []
        self.tasks = {}
        self.cache = {}
        self.current = None
        self.loading = True

        root.title("RDR2 中文台词反查器")
        root.geometry("1680x900")
        root.minsize(1100, 680)
        root.configure(bg=BG)
        try:
            root.tk.call("tk", "scaling", 1.15)
        except Exception:
            pass

        self._style()
        self._build()
        threading.Thread(target=self._load, daemon=True).start()

    def _style(self):
        st = ttk.Style(self.root)
        try:
            st.theme_use("clam")
        except Exception:
            pass
        st.configure(".", background=BG, foreground=INK, fieldbackground=PANEL2,
                     font=("Microsoft YaHei", 10))
        st.configure("TFrame", background=BG)
        st.configure("Panel.TFrame", background=PANEL)
        st.configure("TLabel", background=BG, foreground=INK)
        st.configure("Dim.TLabel", background=BG, foreground=DIM, font=("Microsoft YaHei", 9))
        st.configure("Title.TLabel", background=BG, foreground=GOLD,
                     font=("Microsoft YaHei", 18, "bold"))
        st.configure("TButton", background=PANEL2, foreground=INK, borderwidth=0, padding=(10, 6))
        st.map("TButton", background=[("active", "#28323d")])
        st.configure("Go.TButton", background=GOLD, foreground="#17130b",
                     font=("Microsoft YaHei", 10, "bold"), padding=(18, 8))
        st.map("Go.TButton", background=[("active", "#e7b75c")])
        st.configure("TEntry", fieldbackground="#0b0d10", foreground=INK,
                     insertcolor=GOLD, bordercolor=LINE, padding=7)
        st.configure("TCombobox", fieldbackground="#0b0d10", background=PANEL2,
                     foreground=INK, arrowcolor=GOLD, padding=5)
        st.map("TCombobox", fieldbackground=[("readonly", "#0b0d10")],
               foreground=[("readonly", INK)])
        st.configure("Treeview", background=PANEL, fieldbackground=PANEL,
                     foreground=INK, rowheight=27, borderwidth=0)
        st.configure("Treeview.Heading", background="#222a33", foreground=GOLD,
                     font=("Microsoft YaHei", 9, "bold"), relief="flat")
        st.map("Treeview", background=[("selected", "#2b3a30")],
               foreground=[("selected", "#ffffff")])
        st.configure("TPanedwindow", background=BG)
        st.configure("Sash", background=LINE)
        st.configure("TCheckbutton", background=BG, foreground=DIM)
        st.map("TCheckbutton", background=[("active", BG)])

    def _build(self):
        top = ttk.Frame(self.root, padding=(18, 14, 18, 8))
        top.pack(fill="x")
        ttk.Label(top, text="RDR2 中文台词反查器", style="Title.TLabel").pack(side="left")
        self.stats = ttk.Label(top, text="正在加载本地索引…", style="Dim.TLabel")
        self.stats.pack(side="right")

        bar = ttk.Frame(self.root, padding=(18, 4, 18, 4))
        bar.pack(fill="x")
        self.q = tk.StringVar(value="求你帮我")
        self.entry = ttk.Entry(bar, textvariable=self.q, font=("Microsoft YaHei", 14))
        self.entry.pack(side="left", fill="x", expand=True)
        self.entry.bind("<Return>", lambda e: self.search())
        ttk.Button(bar, text="查询", style="Go.TButton", command=self.search).pack(side="left", padx=(10, 0))

        ex = ttk.Frame(self.root, padding=(18, 0, 18, 6))
        ex.pack(fill="x")
        for text in ("求你帮我", "我......得看医生", "你还好吧，伙计", "我发誓，事情不是你想的这样", "别抛下我"):
            b = ttk.Button(ex, text=text, command=lambda t=text: self.example(t))
            b.pack(side="left", padx=(0, 6))

        filt = ttk.Frame(self.root, padding=(18, 2, 18, 8))
        filt.pack(fill="x")
        ttk.Label(filt, text="范围", style="Dim.TLabel").pack(side="left")
        self.source = ttk.Combobox(filt, values=["全部", "仅字幕库", "仅 OCR"], state="readonly", width=9)
        self.source.current(0)
        self.source.pack(side="left", padx=(6, 14))
        self.exact = tk.BooleanVar(value=False)
        ttk.Checkbutton(filt, text="只显示同文", variable=self.exact).pack(side="left", padx=(0, 14))
        ttk.Label(filt, text="bank", style="Dim.TLabel").pack(side="left")
        self.bank = tk.StringVar()
        ttk.Entry(filt, textvariable=self.bank, width=26).pack(side="left", padx=(6, 14))
        ttk.Label(filt, text="上限", style="Dim.TLabel").pack(side="left")
        self.limit = ttk.Combobox(filt, values=["50", "100", "200"], state="readonly", width=6)
        self.limit.current(1)
        self.limit.pack(side="left", padx=(6, 14))
        ttk.Label(filt, text="输入中文关键词；Enter 查询；结果选中后看右侧",
                  style="Dim.TLabel").pack(side="left")

        paned = ttk.Panedwindow(self.root, orient="horizontal")
        paned.pack(fill="both", expand=True, padx=18, pady=(4, 10))

        left = ttk.Frame(paned, style="Panel.TFrame")
        right = ttk.Frame(paned, style="Panel.TFrame")
        paned.add(left, weight=4)
        paned.add(right, weight=2)

        self.tree = ttk.Treeview(left, columns=("type", "text", "en", "bank", "offset", "key", "script"),
                                 show="headings", selectmode="browse")
        heads = [
            ("type", "类型", 50), ("text", "中文原文", 300), ("en", "英文原文", 360),
            ("bank", "bank", 155), ("offset", "yldb偏移 / 视频P", 110), ("key", "本地化 key", 95),
            ("script", "任务/脚本", 130),
        ]
        for k, t, w in heads:
            self.tree.heading(k, text=t)
            self.tree.column(k, width=w, minwidth=50, anchor="w", stretch=(k == "text"))
        ys = ttk.Scrollbar(left, orient="vertical", command=self.tree.yview)
        xs = ttk.Scrollbar(left, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=ys.set, xscrollcommand=xs.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        ys.grid(row=0, column=1, sticky="ns")
        xs.grid(row=1, column=0, sticky="ew")
        left.rowconfigure(0, weight=1)
        left.columnconfigure(0, weight=1)
        self.tree.bind("<<TreeviewSelect>>", self.on_select)

        self.detail = tk.Text(right, bg=PANEL, fg=INK, bd=0, wrap="word",
                              font=("Microsoft YaHei", 10), padx=16, pady=12,
                              insertbackground=GOLD)
        self.detail.pack(fill="both", expand=True)
        self.detail.tag_configure("h", foreground=GOLD, font=("Microsoft YaHei", 10, "bold"))
        self.detail.tag_configure("big", foreground="#f4f0e7", font=("Microsoft YaHei", 14))
        self.detail.tag_configure("en", foreground=BLUE, font=("Cascadia Code", 10))
        self.detail.tag_configure("dim", foreground=DIM, font=("Microsoft YaHei", 9))
        self.detail.tag_configure("key", foreground=GREEN, font=("Cascadia Code", 10))
        self.detail.configure(state="disabled")

        btns = ttk.Frame(right, style="Panel.TFrame")
        btns.pack(fill="x", padx=10, pady=(0, 8))
        ttk.Button(btns, text="复制中文", command=lambda: self.copy("text")).pack(side="left", padx=(0, 6))
        ttk.Button(btns, text="复制英文", command=lambda: self.copy("en")).pack(side="left", padx=(0, 6))
        ttk.Button(btns, text="复制文件路径", command=lambda: self.copy("path")).pack(side="left", padx=(0, 6))
        ttk.Button(btns, text="复制 key", command=lambda: self.copy("key")).pack(side="left")

        self.status = ttk.Label(self.root, text="准备中…", style="Dim.TLabel", padding=(18, 0, 18, 8))
        self.status.pack(fill="x")

    def _load(self):
        try:
            raw = load_rows()
            rows = [{"bank": b, "offset": o, "text": t, "n": norm(t)} for b, o, t in raw if norm(t)]
            tasks = {k: v for k, v in load_bank_tasks().items()}
            ocr = []
            for r in load_ocr():
                n = norm(r["text"])
                if n:
                    r = dict(r)
                    r["n"] = n
                    ocr.append(r)
            self.rows, self.tasks, self.ocr = rows, tasks, ocr
            self.root.after(0, self._loaded)
        except Exception as e:
            self.root.after(0, lambda: self.status.configure(text=f"加载失败：{e}"))

    def _loaded(self):
        self.loading = False
        self.stats.configure(text=f"{len(self.rows):,} 条 yldb · {len(self.ocr):,} 条 OCR · {len(self.tasks)} 个任务 bank")
        self.status.configure(text=f"索引就绪：{len(self.rows):,} 条 yldb / {len(self.ocr):,} 条 OCR")
        self.search()

    def example(self, text):
        self.q.set(text)
        self.search()

    def search(self):
        if self.loading:
            return
        q = self.q.get().strip()
        if not q:
            self.status.configure(text="请输入关键词")
            return
        src = {"全部": "all", "仅字幕库": "yldb", "仅 OCR": "ocr"}.get(self.source.get(), "all")
        try:
            limit = int(self.limit.get())
        except ValueError:
            limit = 100
        y, o, ms = do_search(self.rows, self.ocr, self.tasks,
                             q, source=src, exact=self.exact.get(),
                             bank=self.bank.get().strip(), limit=limit)
        self.tree.delete(*self.tree.get_children())
        self.status.configure(text="正在补英文和 key…")
        self.root.update_idletasks()
        for i, r in enumerate(y):
            script = " / ".join(
                f"{t.get('id','')} {t.get('title','')} → {t.get('script','')}".strip()
                for t in self.tasks.get(r["bank"], [])[:2]
            )
            cache_key = (r["bank"], r["offset"])
            info = self.cache.get(cache_key)
            if info is None:
                try:
                    info = line_info(r["bank"], r["text"], r["offset"])
                except Exception:
                    info = {}
                self.cache[cache_key] = info
            self.tree.insert("", "end", values=(
                "字幕库", r["text"], info.get("en", "") or "—", r["bank"], r["offset"],
                info.get("key", "") or "", script or "—",
            ), tags=("yldb",))
            if i % 10 == 0:
                self.root.update_idletasks()
        for r in o:
            self.tree.insert("", "end", values=(
                "OCR", r["text"], "—", "—", f"P{r['page']} {r['time']}s", "",
                r.get("script", "") or "—",
            ), tags=("ocr",))
        self.tree.tag_configure("ocr", foreground="#a9c3d8")
        n = len(y) + len(o)
        self.status.configure(text=f"{n} 条结果 · {ms:.0f} ms · 字幕库 {len(y)} / OCR {len(o)}")
        first = self.tree.get_children()
        if first:
            self.tree.selection_set(first[0])
            self.tree.focus(first[0])
            self.on_select()
        else:
            self._empty_detail("没有命中。试试去掉标点，或只输入关键词。")

    def on_select(self, event=None):
        sel = self.tree.selection()
        if not sel:
            return
        vals = self.tree.item(sel[0], "values")
        kind, text, en0, bank, off, key0, script = vals
        if kind == "OCR":
            self.current = {"kind": "ocr", "text": text, "bank": bank, "offset": off, "script": script}
            self._show_ocr(text, off, script)
            return

        # 懒加载 key / 英文（列表里通常已有，缺失时再补）
        cache_key = (bank, off)
        info = self.cache.get(cache_key)
        if info is None:
            try:
                info = line_info(bank, text, off)
            except Exception:
                info = {}
            self.cache[cache_key] = info
        if info.get("key") and not key0:
            try:
                self.tree.set(sel[0], "key", info["key"])
            except Exception:
                pass
        if info.get("en") and en0 in ("", "—"):
            try:
                self.tree.set(sel[0], "en", info["en"])
            except Exception:
                pass
        self.current = {"kind": "yldb", "text": text, "bank": bank, "offset": off,
                        "key": info.get("key", "") or key0, "en": info.get("en", "") or en0,
                        "path": str(LANG / bank), "script": script}
        self._show_yldb(text, bank, off, self.current["key"], self.current["en"], script)

    def _clear_detail(self):
        self.detail.configure(state="normal")
        self.detail.delete("1.0", "end")

    def _show_yldb(self, text, bank, off, key, en, script):
        self._clear_detail()
        self.detail.insert("end", text + "\n", "big")
        if en:
            self.detail.insert("end", "\nEN  ", "h")
            self.detail.insert("end", en + "\n", "en")
        self.detail.insert("end", "\n本地化 key  ", "h")
        self.detail.insert("end", (key or "—") + "\n", "key")
        self.detail.insert("end", "\nbank  ", "h")
        self.detail.insert("end", bank + "\n")
        self.detail.insert("end", "offset  ", "h")
        self.detail.insert("end", off + "  （yldb 文件内偏移，不是内存地址）\n")
        self.detail.insert("end", "文件  ", "h")
        self.detail.insert("end", str(LANG / bank) + "\n", "dim")
        self.detail.insert("end", "\n任务/脚本\n", "h")
        self.detail.insert("end", (script or "—（无任务映射；人物/事件 bank 可能没有 .c 直连）") + "\n")
        self._show_audio(key or "")
        # OCR 候选
        qn = norm(self.q.get())
        hits = [r for r in self.ocr if qn and qn in r["n"]][:3]
        if hits:
            self.detail.insert("end", "\nOCR 命中\n", "h")
            for r in hits:
                self.detail.insert("end", f"P{r['page']} {r['page_title']} {r['time']}s → {r.get('script','—')}\n", "dim")
                self.detail.insert("end", r["text"] + "\n", "dim")
        self.detail.configure(state="disabled")

    def _show_audio(self, key):
        """音频定位块（2026-11-28）：wave 名 / 语音包 / 条目哈希 / 可播文件。"""
        try:
            from dialogue_server import audio_for
            au = audio_for(key)
        except Exception:
            au = None
        if not au:
            return
        self.detail.insert("end", "\n音频\n", "h")
        if au.get("wave"):
            self.detail.insert("end", "wave  ", "dim")
            self.detail.insert("end", au["wave"] + "\n")
        if au.get("actor"):
            self.detail.insert("end", "说话人  ", "dim")
            self.detail.insert("end", au["actor"] + "\n")
        if au.get("bank"):
            self.detail.insert("end", "语音包  ", "dim")
            self.detail.insert("end", "%s   包 %s   条目 %s\n" % (
                au.get("bank", "?"), au.get("pack", "?"), au.get("entry", "?")))
        cmd = self._audio_cmd(au)
        if au.get("src"):
            self.detail.insert("end", "可播  ", "dim")
            self.detail.insert("end", au["src"] + "\n")
            self.detail.insert("end", "（把文件放到 export\\dialogue_search\\audio\\ 下即可在这里播放）\n", "dim")
        else:
            self.detail.insert("end", "波形未导出：语音包已定位，但 .awc 内 stream↔文本的映射还没解出\n", "dim")
            self.detail.insert("end", "提取整包命令（复制到命令行）：\n", "dim")
            self.detail.insert("end", cmd + "\n", "key")

    def _audio_cmd(self, au):
        pack = (au.get("pack") or "S_RE").split(";")[0]
        entry = (au.get("entry") or "").split(";")[0]
        return ('tools\\rdr2rpf\\bin\\Release\\net9.0\\rdr2rpf.exe extract '
                '"H:\\EPICGAMES\\RedDeadRedemption2\\x64\\audio\\sfx\\%s.rpf" '
                '"export\\story\\audio_banks" "%s"' % (pack, entry))

    def _show_ocr(self, text, off, script):
        self._clear_detail()
        self.detail.insert("end", text + "\n", "big")
        self.detail.insert("end", "\n来源  ", "h")
        self.detail.insert("end", "B 站视频 OCR\n")
        self.detail.insert("end", "位置  ", "h")
        self.detail.insert("end", off + "  （B站分P / 视频时间）\n")
        self.detail.insert("end", "脚本  ", "h")
        self.detail.insert("end", (script or "—") + "\n")
        self.detail.insert("end", "\n注意：OCR 只代表画面字幕，不等于 yldb 的 key 映射。\n", "dim")
        self.detail.configure(state="disabled")

    def _empty_detail(self, msg):
        self._clear_detail()
        self.detail.insert("end", msg + "\n", "dim")
        self.detail.configure(state="disabled")

    def copy(self, field):
        if not self.current:
            return
        val = self.current.get(field, "")
        if not val:
            return
        self.root.clipboard_clear()
        self.root.clipboard_append(val)
        self.status.configure(text="已复制")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--smoke", action="store_true", help="只加载数据并查一次，不开窗口")
    args = ap.parse_args()
    if args.smoke:
        rows = [{"bank": b, "offset": o, "text": t, "n": norm(t)} for b, o, t in load_rows() if norm(t)]
        ocr = []
        for r in load_ocr():
            n = norm(r["text"])
            if n:
                r = dict(r); r["n"] = n; ocr.append(r)
        tasks = load_bank_tasks()
        y, o, ms = do_search(rows, ocr, tasks, "求你帮我")
        print("rows", len(rows), "ocr", len(ocr), "tasks", len(tasks), "hits", len(y), len(o), "ms", round(ms, 1))
        for r in y[:3]:
            info = line_info(r["bank"], r["text"], r["offset"])
            print(r["bank"], r["offset"], info.get("key"), info.get("en"), r["text"])
        return
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()