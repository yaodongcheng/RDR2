#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""全量 AWC stream 索引 + 任务台词逐句音频匹配。

思路：任务台词的音频名通常是 `<line_id>_01` / `<speech_name>_01`，
AWC stream ID = joaat(name) & 0x1FFFFFFF。扫所有已解包 AWC bank 建反向索引。

输出：
  export/story/awc_stream_index.json       {sid29: [[bank, stream], ...]}
  export/story/dialogue_audio_mission.csv  key,line_id,speech_name,bank,stream,score...
"""
import csv
import glob
import json
import os
import struct

ROOT = r'D:\BrainMaker\大镖客2解包分析'
SPEECH = os.path.join(ROOT, 'raw', 'story', 'speech')
STORY = os.path.join(ROOT, 'export', 'story')
OUT_IDX = os.path.join(STORY, 'awc_stream_index.json')
OUT_CSV = os.path.join(STORY, 'dialogue_audio_mission.csv')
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
    if flags & 0x00010000:
        off += 2 * entries
    out = []
    p = off
    for _ in range(entries):
        out.append(struct.unpack_from('<I', d, p)[0])
        p += 4
    return out


def main():
    idx = {}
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
                idx.setdefault(sid & 0x1FFFFFFF, []).append([rel, i + 1, sid])
    print('banks', banks, 'stream keys', len(idx))
    json.dump(idx, open(OUT_IDX, 'w', encoding='utf-8'), ensure_ascii=False)

    lines = list(csv.DictReader(open(os.path.join(STORY, 'conversation_lines.csv'), encoding='utf-8-sig')))
    rows = []
    for r in lines:
        key = (r.get('key') or '').upper().replace('0X', '').strip()
        if not key:
            continue
        cands = []
        for base in (r.get('line_id'), r.get('speech_name')):
            if not base:
                continue
            for suf in ('_01', '_02', '_1', ''):
                cands.append((base + suf, joaat(base + suf) & 0x1FFFFFFF))
        hit = None
        for name, h in cands:
            hits = idx.get(h)
            if hits:
                hit = (name, h, hits)
                break
        if hit:
            name, h, hits = hit
            # 取第一个；多命中时保留候选数
            bank, stream, sid = hits[0]
            rows.append({
                'key': key, 'line_id': r.get('line_id', ''),
                'speech_name': r.get('speech_name', ''), 'match_name': name,
                'bank': bank, 'stream': stream, 'sid': '%08X' % sid,
                'hits': len(hits), 'en': r.get('en', ''), 'zh': r.get('zh', ''),
            })
    with open(OUT_CSV, 'w', encoding='utf-8-sig', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    print('matched lines', len(rows), '/', len(lines), '->', OUT_CSV)
    for r in rows[:10]:
        print(r['key'], r['match_name'], r['bank'], r['stream'], r['hits'], r['en'][:50])


if __name__ == '__main__':
    main()