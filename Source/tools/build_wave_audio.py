#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""任务台词 wave 名 → AWC stream 精确音频。

`dialogue_audio.json` 只有 wave/包元数据；这里用 wave 名的 joaat（full/29bit）
在全量 AWC stream ID 里反查，生成 key -> (awc, stream) 的可播映射。
"""
import glob
import json
import os
import struct

ROOT = r'D:\BrainMaker\大镖客2解包分析'
SPEECH = os.path.join(ROOT, 'raw', 'story', 'speech')
STORY = os.path.join(ROOT, 'export', 'story')
OUT = os.path.join(STORY, 'wave_audio.json')
ROOTS = ['PEDS', 'S_RE', 'SCRIPT', 'S_MISC', 'STREAMS', 'CUTSCENE', 'SS_NZ', 'SS_AM',
         'RESIDENT', 'RDR3.Resident', 'WALLA']


def joaat(s):
    h = 0
    for ch in s.lower():
        h = (h + ord(ch)) & 0xFFFFFFFF
        h = (h + (h << 10)) & 0xFFFFFFFF
        h ^= h >> 6
    h = (h + (h << 3)) & 0xFFFFFFFF
    h ^= h >> 11
    h = (h + (h << 15)) & 0xFFFFFFFF
    return h


def streams(path):
    d = open(path, 'rb').read()
    if d[:4] != b'ADAT':
        return []
    flags, entries, _ = struct.unpack_from('<III', d, 4)
    off = 0x10
    if flags & 0x10000:
        off += 2 * entries
    return [struct.unpack_from('<I', d, off + i * 4)[0] for i in range(entries)]


def main():
    full = {}
    masked = {}
    banks = 0
    for root in ROOTS:
        for p in glob.glob(os.path.join(SPEECH, root, '**', '*'), recursive=True):
            if not os.path.isfile(p):
                continue
            try:
                ids = streams(p)
            except Exception:
                continue
            if not ids:
                continue
            banks += 1
            rel = os.path.relpath(p, ROOT).replace('\\', '/')
            for i, sid in enumerate(ids):
                full.setdefault(sid, []).append([rel, i + 1])
                masked.setdefault(sid & 0x1FFFFFFF, []).append([rel, i + 1])
    print('banks', banks, 'full', len(full), 'masked', len(masked))

    audio = json.load(open(os.path.join(STORY, 'dialogue_audio.json'), encoding='utf-8'))
    out = {}
    for key, a in audio.items():
        for w in (a.get('wave') or '').split(';'):
            w = w.strip()
            if not w:
                continue
            h = joaat(w)
            hit = full.get(h) or masked.get(h & 0x1FFFFFFF)
            if hit:
                out[key] = {'awc': hit[0][0], 'stream': hit[0][1], 'wave': w,
                            'line_name': w, 'source': 'wave_hash'}
                break
    json.dump(out, open(OUT, 'w', encoding='utf-8'), ensure_ascii=False)
    print('wave matched', len(out), '/', len(audio), '->', OUT)
    for k in ('53C3FF1B', 'AF3552EC', 'A3CD7ACD'):
        print(k, out.get(k))


if __name__ == '__main__':
    main()