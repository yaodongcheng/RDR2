#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""通用：某个 beat 的 AWC 语音行 → Whisper 转写。

用法：
  python asr_bark_event.py --beat beat_dark_alley_stabber
  python asr_bark_event.py --beat beat_dead_john --limit 20

输出：export/story/<beat>_bark_raw.csv
"""
import argparse
import csv
import glob
import os
import struct
import subprocess
import wave

import numpy as np

ROOT = r'D:\BrainMaker\大镖客2解包分析'
SRE = os.path.join(ROOT, 'raw', 'story', 'speech', 'S_RE')
TRACE = os.path.join(ROOT, 'export', 'story', 'beat_speech_trace.csv')
OUT = os.path.join(ROOT, 'export', 'story')
CLI = os.path.join(ROOT, '_scratch', 'speech', 'vgmstream', 'vgmstream-cli.exe')
TMP = os.path.join(ROOT, '_scratch', 'speech', 'asr')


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


def awc_streams(path):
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
        v = struct.unpack_from('<I', d, p)[0]
        p += 4
        out.append(v & 0x1FFFFFFF)
    return out


def load_wav(path):
    with wave.open(path, 'rb') as w:
        sr = w.getframerate()
        n = w.getnframes()
        ch = w.getnchannels()
        raw = w.readframes(n)
    a = np.frombuffer(raw, dtype='<i2').astype(np.float32) / 32768.0
    if ch > 1:
        a = a.reshape(-1, ch).mean(axis=1)
    if sr != 16000:
        idx = (np.arange(int(len(a) * 16000 / sr)) * sr / 16000).astype(int)
        a = a[idx]
    return a


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--beat', required=True)
    ap.add_argument('--limit', type=int, default=0)
    ap.add_argument('--model', default='openai/whisper-base')
    args = ap.parse_args()

    names = set()
    for r in csv.DictReader(open(TRACE, encoding='utf-8-sig')):
        if r['beat'] != args.beat:
            continue
        n = r['name']
        if not n:
            continue
        names.add(n)
        for suf in ('_M_01', '_F_01', '_01', '_M', '_F'):
            names.add(n + suf)
    n29 = {}
    for n in names:
        n29.setdefault(joaat(n) & 0x1FFFFFFF, n)
    print(args.beat, 'names', len(n29))

    banks = []
    for p in glob.glob(os.path.join(SRE, '*')):
        ids = awc_streams(p)
        m = [(i, n29[s]) for i, s in enumerate(ids) if s in n29]
        if len(m) >= 2:
            banks.append((p, ids, m))
    banks.sort(key=lambda x: -len(x[2]))
    print('banks', [(os.path.basename(p), len(m)) for p, _i, m in banks])

    from transformers import WhisperForConditionalGeneration, WhisperProcessor
    proc = WhisperProcessor.from_pretrained(args.model)
    model = WhisperForConditionalGeneration.from_pretrained(args.model).to('cuda')
    model.eval()

    base = os.path.join(TMP, args.beat)
    os.makedirs(base, exist_ok=True)
    rows = []
    for p, ids, matched in banks:
        bn = os.path.basename(p)
        adir = os.path.join(base, bn)
        os.makedirs(adir, exist_ok=True)
        awc = os.path.join(adir, 'bank.awc')
        if not os.path.exists(awc):
            open(awc, 'wb').write(open(p, 'rb').read())
        n = len(ids)
        if args.limit:
            n = min(n, args.limit)
        for si in range(n):
            wav = os.path.join(adir, 's%03d.wav' % (si + 1))
            if not os.path.exists(wav):
                log = open(os.path.join(adir, 'vgm.log'), 'w', encoding='utf-8')
                subprocess.run([CLI, '-s', str(si + 1), '-o', wav, awc],
                               stdout=log, stderr=subprocess.STDOUT)
                log.close()
            if not os.path.exists(wav):
                continue
            a = load_wav(wav)
            if len(a) < 1600:
                continue
            feats = proc(a, sampling_rate=16000, return_tensors='pt').input_features.to('cuda')
            import torch
            with torch.no_grad():
                out = model.generate(feats, language='en', max_new_tokens=80)
            text = proc.batch_decode(out, skip_special_tokens=True)[0].strip()
            rows.append({
                'beat': args.beat, 'bank': bn, 'stream': si + 1,
                'stream_id': '%08X' % ids[si],
                'line_name': n29.get(ids[si], ''), 'asr': text,
            })
            print('%-10s s%-3d %-42s | %s' % (bn, si + 1, rows[-1]['line_name'], text[:70]),
                  flush=True)

    out = os.path.join(OUT, args.beat + '_bark_raw.csv')
    with open(out, 'w', encoding='utf-8-sig', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    print('rows', len(rows), '->', out)


if __name__ == '__main__':
    main()
