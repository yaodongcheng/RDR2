#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""对 PEDS 语音 bank 里的通用 bark（VICTIMIZED_REACT / GENERIC_* / GET_AWAY_FROM_ME 等）
做 ASR，并匹配到全量 yldb 字幕。

输出：export/story/generic_bark_text.csv
"""
import csv
import glob
import os
import re
import struct
import subprocess
import wave
from collections import defaultdict
from difflib import SequenceMatcher

import numpy as np

ROOT = r'D:\BrainMaker\大镖客2解包分析'
BANK = os.path.join(ROOT, 'raw', 'story', 'speech', 'PEDS', 'PEDS_00', '0xC0AFD79D')
LANG = os.path.join(ROOT, 'raw', 'story', 'lang', 'american')
OUT = os.path.join(ROOT, 'export', 'story', 'generic_bark_text.csv')
CLI = os.path.join(ROOT, '_scratch', 'speech', 'vgmstream', 'vgmstream-cli.exe')
TMP = os.path.join(ROOT, '_scratch', 'speech', 'generic', '0xC0AFD79D')
WANT = ['HELPED_RECENTLY', 'RESPONSE_B', 'VICTIMIZED_REACT', 'GENERIC_CURSE_MED',
        'RELIEVED_REACT', 'RESPONSE_IDLING', 'GENERIC_ANGRY_SHOUT',
        'GET_AWAY_FROM_ME', 'LAW_INTERACT_APPROACH']
STOP = set('a an the and or but if to of in on at for with you your i me my we he she it is are was were be been being this that these those do does did not no so just'.split())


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


def norm(s):
    s = re.sub(r'~[a-z]+:?[^~]*~', ' ', s or '')
    s = s.lower()
    s = re.sub(r"[^a-z0-9' ]+", ' ', s)
    return re.sub(r'\s+', ' ', s).strip()


def streams(path):
    d = open(path, 'rb').read()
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
        sr, n, ch = w.getframerate(), w.getnframes(), w.getnchannels()
        raw = w.readframes(n)
    a = np.frombuffer(raw, dtype='<i2').astype(np.float32) / 32768.0
    if ch > 1:
        a = a.reshape(-1, ch).mean(axis=1)
    if sr != 16000:
        idx = (np.arange(int(len(a) * 16000 / sr)) * sr / 16000).astype(int)
        a = a[idx]
    return a


def main():
    m = {}
    for w in WANT:
        for suf in ('_01', '_02', '_03', '_M', '_F', '_M_01', '_F_01', ''):
            m.setdefault(joaat(w + suf) & 0x1FFFFFFF, w + suf)
    ids = streams(BANK)
    matched = [(i, m[s]) for i, s in enumerate(ids) if s in m]
    print('bank streams', len(ids), 'matched', len(matched))
    for i, n in matched:
        print('  %3d %s' % (i, n))

    # 全量字幕
    subs = []
    for p in glob.glob(os.path.join(LANG, '*.yldb')):
        import sys
        sys.path.insert(0, os.path.join(ROOT, 'tools'))
        import rdr2_speech_link as L
        try:
            mm = L.parse_yldb(open(p, 'rb').read())
        except Exception:
            continue
        for k, v in mm.items():
            n = norm(v)
            if len(n) >= 3:
                subs.append({'bank': os.path.basename(p), 'key': k, 'raw': v, 'norm': n})
    print('subtitles', len(subs))

    os.makedirs(TMP, exist_ok=True)
    awc = os.path.join(TMP, 'bank.awc')
    if not os.path.exists(awc):
        open(awc, 'wb').write(open(BANK, 'rb').read())

    from transformers import WhisperForConditionalGeneration, WhisperProcessor
    proc = WhisperProcessor.from_pretrained('openai/whisper-base')
    model = WhisperForConditionalGeneration.from_pretrained('openai/whisper-base').to('cuda')
    model.eval()
    import torch

    rows = []
    for si, name in matched:
        wav = os.path.join(TMP, 's%03d.wav' % (si + 1))
        if not os.path.exists(wav):
            log = open(os.path.join(TMP, 'vgm.log'), 'w', encoding='utf-8')
            subprocess.run([CLI, '-s', str(si + 1), '-o', wav, awc],
                           stdout=log, stderr=subprocess.STDOUT)
            log.close()
        a = load_wav(wav)
        feats = proc(a, sampling_rate=16000, return_tensors='pt').input_features.to('cuda')
        with torch.no_grad():
            out = model.generate(feats, language='en', max_new_tokens=60)
        text = proc.batch_decode(out, skip_special_tokens=True)[0].strip()
        na = norm(text)
        best = None
        for s in subs:
            r = SequenceMatcher(None, na, s['norm']).ratio()
            ta, tb = set(na.split()), set(s['norm'].split())
            j = len(ta & tb) / max(1, len(ta | tb))
            sc = 0.55 * r + 0.45 * j
            # 通用 bark 来自 ped 语音库：优先 \d{4}_xxx.yldb，惩罚任务/杂项 0x...yldb
            if re.match(r'^\d{4}_', s['bank']):
                sc += 0.05
            elif s['bank'].startswith('0x'):
                sc -= 0.05
            if best is None or sc > best[0]:
                best = (sc, s)
        sc, s = best
        rows.append({'context': name, 'stream': si + 1, 'asr': text,
                     'sub_bank': s['bank'], 'sub_key': '%08X' % s['key'],
                     'sub_text': s['raw'], 'score': round(sc, 3)})
        print('%-24s | %-60s | %.2f %s' % (name, text[:60], sc, s['raw'][:50]), flush=True)

    with open(OUT, 'w', encoding='utf-8-sig', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    print('rows', len(rows), '->', OUT)


if __name__ == '__main__':
    main()
