#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""事件语音 bank 的 yldb 台词 ↔ ASR 转写匹配，补“非调用点”台词的精确音频。

输出：export/story/dialogue_audio_asr.csv
"""
import csv
import os
import re
import sys
from difflib import SequenceMatcher

ROOT = r'D:\BrainMaker\大镖客2解包分析'
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import rdr2_speech_link as SL  # noqa: E402
STORY = os.path.join(ROOT, 'export', 'story')
OUT = os.path.join(STORY, 'dialogue_audio_asr.csv')

# 事件专属 bank → (beat, 标题, ASR 文件)
BANKS = {
    'reir_rider.yldb': ('beat_injured_rider', '050 截肢男', 'beat_injured_rider_bark_map.csv'),
    'redj_woman1.yldb': ('beat_dead_john', '025 死去的约翰', 'beat_dead_john_bark_raw.csv'),
}


def norm(s):
    s = re.sub(r'~[a-z]+:?[^~]*~', ' ', s or '').lower()
    s = re.sub(r"[^a-z0-9' ]+", ' ', s)
    return re.sub(r'\s+', ' ', s).strip()


def main():
    rows = []
    for bank, (beat, title, asr_file) in BANKS.items():
        p = os.path.join(ROOT, 'raw', 'story', 'lang', 'american', bank)
        if not os.path.exists(p):
            print('missing yldb', p)
            continue
        subs = SL.parse_yldb(open(p, 'rb').read())
        asr = []
        for r in csv.DictReader(open(os.path.join(STORY, asr_file), encoding='utf-8-sig')):
            n = norm(r.get('asr'))
            if n:
                asr.append((r, n))
        print(bank, 'lines', len(subs), 'asr', len(asr))
        for k, v in subs.items():
            a = norm(v)
            if len(a) < 4:
                continue
            best = None
            for r, n in asr:
                ratio = SequenceMatcher(None, a, n).ratio()
                ta, tb = a.split(), n.split()
                suf = 0
                for j in range(1, min(4, len(ta), len(tb)) + 1):
                    if ta[-j:] == tb[-j:]:
                        suf = j
                if ratio >= 0.72 or suf >= 3:
                    score = max(ratio, 0.55 * ratio + 0.45 * (suf / 4))
                    if best is None or score > best[0]:
                        best = (score, ratio, suf, r)
            if best:
                sc, ratio, suf, r = best
                rows.append({
                    'key': '%08X' % k, 'beat': beat, 'title': title,
                    'bank': r.get('bank', ''), 'stream': r.get('stream', ''),
                    'line_name': r.get('line_name', ''), 'asr': r.get('asr', ''),
                    'score': round(sc, 3), 'ratio': round(ratio, 3), 'suffix': suf,
                    'zh': '', 'en': v,
                })
    rows.sort(key=lambda x: -x['score'])
    with open(OUT, 'w', encoding='utf-8-sig', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    print('matches', len(rows), '->', OUT)
    for r in rows[:8]:
        print('%.2f %s | %s | %s/%s' % (r['score'], r['key'], r['en'][:50], r['bank'], r['stream']))


if __name__ == '__main__':
    main()