#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""通用：一个 yldb 语音 bank 的所有 AWC 子包（含 _HOSR/_TWO 等）→ ASR → 逐句音频。

用法：
  python tools/build_bank_asr_audio_all.py --bank 0867_a_f_m_civ_poor_white_avoid_05
"""
import argparse
import glob
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import wave
from concurrent.futures import ThreadPoolExecutor
from difflib import SequenceMatcher

import numpy as np
from faster_whisper import WhisperModel

ROOT = r'D:\BrainMaker\大镖客2解包分析'
SPEECH = os.path.join(ROOT, 'raw', 'story', 'speech')
STORY = os.path.join(ROOT, 'export', 'story')
OUTDIR = os.path.join(STORY, 'bank_audio_asr')
TMP = os.path.join(ROOT, '_scratch', 'speech', 'bank_asr_all')
CLI = os.path.join(ROOT, '_scratch', 'speech', 'vgmstream', 'vgmstream-cli.exe')
NAMES = os.path.join(ROOT, 'tools', 'rdr2rpf', 'src', 'names.txt')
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


def norm(s):
    s = re.sub(r'~[a-z]+:?[^~]*~', ' ', s or '').lower()
    s = re.sub(r"[^a-z0-9' ]+", ' ', s)
    return re.sub(r'\s+', ' ', s).strip()


def locate(h):
    for fmt in ('0x%08X', '0x%X'):
        fn = fmt % h
        for root in ROOTS:
            for p in glob.glob(os.path.join(SPEECH, root, '**', fn), recursive=True):
                if os.path.isfile(p):
                    return p
    return None


def streams(path):
    d = open(path, 'rb').read()
    if d[:4] != b'ADAT':
        return []
    flags, entries, _ = struct.unpack_from('<III', d, 4)
    off = 0x10
    if flags & 0x10000:
        off += 2 * entries
    return [struct.unpack_from('<I', d, off + i * 4)[0] for i in range(entries)]


def load_wav(p):
    with wave.open(p, 'rb') as w:
        sr, n, ch = w.getframerate(), w.getnframes(), w.getnchannels()
        a = np.frombuffer(w.readframes(n), dtype='<i2').astype(np.float32) / 32768.0
    if ch > 1:
        a = a.reshape(-1, ch).mean(axis=1)
    if sr != 16000:
        idx = (np.arange(int(len(a) * 16000 / sr)) * sr / 16000).astype(int)
        a = a[idx]
    return a


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--bank', required=True)
    ap.add_argument('--model', default='openai/whisper-base')
    ap.add_argument('--main-only', action='store_true')
    ap.add_argument('--max-streams', type=int, default=0)
    a = ap.parse_args()
    bank = a.bank[:-5] if a.bank.lower().endswith('.yldb') else a.bank
    sys.path.insert(0, os.path.join(ROOT, 'tools'))
    import rdr2_speech_link as SL
    yp = os.path.join(ROOT, 'raw', 'story', 'lang', 'american', bank + '.yldb')
    subs = SL.parse_yldb(open(yp, 'rb').read())
    lines = [(k, v, norm(v)) for k, v in subs.items() if len(norm(v)) >= 3]
    prefix = re.match(r'^(\d{4})_', bank)
    prefix = prefix.group(1) if prefix else bank.split('_')[0]
    names = {}
    for line in open(NAMES, encoding='utf-8', errors='replace'):
        n = line.strip()
        if n and n.lower().startswith(prefix + '_') and n.lower().endswith('.awc'):
            names[n] = joaat(n)
    # 主包 + 子包
    names[bank + '.awc'] = joaat(bank + '.awc')
    awcs = []
    seen_h = set()
    for n, h in names.items():
        if h in seen_h:
            continue
        p = locate(h)
        if p:
            seen_h.add(h)
            awcs.append((n, p, h))
    if a.main_only:
        main = bank.lower() + '.awc'
        awcs = [x for x in awcs if x[0].lower() == main]
    print('bank', bank, 'lines', len(lines), 'awc candidates', len(names), 'found', len(awcs))
    for n, p, h in awcs:
        print('  ', n, '%08X' % h, p)

    mname = a.model.split('/')[-1].replace('whisper-', '')
    model = WhisperModel(mname, device='cuda', compute_type='float16')
    out = {}
    for n, p, h in awcs:
        ids = streams(p)
        if a.max_streams:
            ids = ids[:a.max_streams]
        work = os.path.join(TMP, bank, '%08X' % h)
        os.makedirs(work, exist_ok=True)
        src = os.path.join(work, 'bank.awc')
        if not os.path.exists(src) or os.path.getsize(src) != os.path.getsize(p):
            shutil.copyfile(p, src)
        print('==', n, 'streams', len(ids))

        def ensure_decoded(i):
            wav = os.path.join(work, 's%03d.wav' % (i + 1))
            if not os.path.exists(wav):
                subprocess.run([CLI, '-s', str(i + 1), '-o', wav, src],
                               stdin=subprocess.DEVNULL, capture_output=True, timeout=60)
            return i

        with ThreadPoolExecutor(max_workers=8) as ex:
            list(ex.map(ensure_decoded, range(len(ids))))
        for i in range(len(ids)):
            wav = os.path.join(work, 's%03d.wav' % (i + 1))
            if not os.path.exists(wav):
                subprocess.run([CLI, '-s', str(i + 1), '-o', wav, src],
                               stdin=subprocess.DEVNULL, capture_output=True, timeout=60)
            if not os.path.exists(wav):
                continue
            audio = load_wav(wav)
            if len(audio) < 1600 or len(audio) > 16000 * 8:
                continue
            if float(np.sqrt(np.mean(audio * audio))) < 0.003:
                continue
            segments, info = model.transcribe(wav, language='en', beam_size=1,
                                              vad_filter=False,
                                              without_timestamps=True,
                                              temperature=0.0,
                                              compression_ratio_threshold=None,
                                              log_prob_threshold=None,
                                              no_speech_threshold=None,
                                              condition_on_previous_text=False)
            text = ' '.join(s.text.strip() for s in segments).strip()
            nt = norm(text)
            if len(nt) < 3:
                continue
            best = None
            for k, v, nl in lines:
                if abs(len(nl) - len(nt)) > max(20, len(nt)):
                    continue
                r = SequenceMatcher(None, nt, nl).ratio()
                ta, tb = set(nt.split()), set(nl.split())
                j = len(ta & tb) / max(1, len(ta | tb))
                sc = 0.55 * r + 0.45 * j
                if best is None or sc > best[0]:
                    best = (sc, k, v)
            if best and best[0] >= 0.7:
                sc, k, v = best
                key = '%08X' % k
                if key not in out or sc > out[key]['score']:
                    out[key] = {'awc': os.path.relpath(p, ROOT).replace('\\', '/'),
                                'stream': i + 1, 'asr': text, 'score': round(sc, 3),
                                'en': v, 'stream_id': '%08X' % ids[i]}
        print('  matched so far', len(out), flush=True)
    os.makedirs(OUTDIR, exist_ok=True)
    op = os.path.join(OUTDIR, bank + '.json')
    json.dump(out, open(op, 'w', encoding='utf-8'), ensure_ascii=False)
    print('matched', len(out), '->', op)
    print('target 14593E5D', out.get('14593E5D'))


if __name__ == '__main__':
    main()