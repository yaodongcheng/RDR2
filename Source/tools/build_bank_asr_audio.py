#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""通用：任意 yldb 语音 bank → ASR → 逐句音频匹配。

用法：
  python tools/build_bank_asr_audio.py --bank 0867_a_f_m_civ_poor_white_avoid_05

输出：
  export/story/bank_audio_asr/<bank>.json  {key: {awc,stream,asr,score,en}}
"""
import argparse
import glob
import json
import os
import re
import shutil
import struct
import subprocess
import wave

import numpy as np
import torch
from transformers import WhisperForConditionalGeneration, WhisperProcessor

ROOT = r'D:\BrainMaker\大镖客2解包分析'
SPEECH = os.path.join(ROOT, 'raw', 'story', 'speech')
STORY = os.path.join(ROOT, 'export', 'story')
OUTDIR = os.path.join(STORY, 'bank_audio_asr')
TMP = os.path.join(ROOT, '_scratch', 'speech', 'bank_asr')
CLI = os.path.join(ROOT, '_scratch', 'speech', 'vgmstream', 'vgmstream-cli.exe')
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


def find_awc(bank):
    for name in (bank + '.awc', bank + '.AWC', bank):
        h = joaat(name)
        for fmt in ('0x%08X', '0x%X'):
            fn = fmt % h
            for root in ROOTS:
                for p in glob.glob(os.path.join(SPEECH, root, '**', fn), recursive=True):
                    if os.path.isfile(p):
                        return p, h
    return None, 0


def streams(path):
    d = open(path, 'rb').read()
    if d[:4] != b'ADAT':
        return []
    flags, entries, _ = struct.unpack_from('<III', d, 4)
    off = 0x10
    if flags & 0x00010000:
        off += 2 * entries
    out = []
    for i in range(entries):
        out.append(struct.unpack_from('<I', d, off + i * 4)[0])
    return out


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
    ap.add_argument('--limit', type=int, default=0)
    a = ap.parse_args()
    bank = a.bank
    import sys
    sys.path.insert(0, os.path.join(ROOT, 'tools'))
    import rdr2_speech_link as SL

    yp = os.path.join(ROOT, 'raw', 'story', 'lang', 'american', bank + '.yldb')
    if not os.path.exists(yp):
        raise SystemExit('missing yldb ' + yp)
    subs = SL.parse_yldb(open(yp, 'rb').read())
    lines = []
    for k, v in subs.items():
        n = norm(v)
        if len(n) >= 3:
            lines.append((k, v, n))
    awc, ah = find_awc(bank)
    print('bank', bank, 'lines', len(lines), 'awc', awc, 'hash', '%08X' % ah)
    if not awc:
        raise SystemExit('AWC not found')
    ids = streams(awc)
    print('streams', len(ids))

    work = os.path.join(TMP, bank)
    os.makedirs(work, exist_ok=True)
    src = os.path.join(work, 'bank.awc')
    if not os.path.exists(src) or os.path.getsize(src) != os.path.getsize(awc):
        shutil.copyfile(awc, src)

    proc = WhisperProcessor.from_pretrained(a.model)
    model = WhisperForConditionalGeneration.from_pretrained(a.model).to('cuda').eval()
    n = len(ids)
    if a.limit:
        n = min(n, a.limit)
    out = {}
    for i in range(n):
        wav = os.path.join(work, 's%03d.wav' % (i + 1))
        if not os.path.exists(wav):
            r = subprocess.run([CLI, '-s', str(i + 1), '-o', wav, src],
                               capture_output=True, timeout=60)
            if r.returncode != 0 or not os.path.exists(wav):
                continue
        audio = load_wav(wav)
        if len(audio) < 1600:
            continue
        f = proc(audio, sampling_rate=16000, return_tensors='pt').input_features.to('cuda')
        with torch.no_grad():
            o = model.generate(f, language='en', max_new_tokens=80)
        text = proc.batch_decode(o, skip_special_tokens=True)[0].strip()
        nt = norm(text)
        if len(nt) < 3:
            continue
        best = None
        for k, v, nl in lines:
            # 快速长度剪枝
            if abs(len(nl) - len(nt)) > max(20, len(nt)):
                continue
            from difflib import SequenceMatcher
            ratio = SequenceMatcher(None, nt, nl).ratio()
            ta, tb = set(nt.split()), set(nl.split())
            jac = len(ta & tb) / max(1, len(ta | tb))
            sc = 0.55 * ratio + 0.45 * jac
            if best is None or sc > best[0]:
                best = (sc, k, v, nl)
        if best and best[0] >= 0.45:
            sc, k, v, nl = best
            key = '%08X' % k
            if key not in out or sc > out[key]['score']:
                out[key] = {'awc': os.path.relpath(awc, ROOT).replace('\\', '/'),
                            'stream': i + 1, 'asr': text, 'score': round(sc, 3),
                            'en': v, 'stream_id': '%08X' % ids[i]}
        if (i + 1) % 20 == 0:
            print('  %d/%d matched=%d' % (i + 1, n, len(out)), flush=True)
    os.makedirs(OUTDIR, exist_ok=True)
    op = os.path.join(OUTDIR, bank + '.json')
    json.dump(out, open(op, 'w', encoding='utf-8'), ensure_ascii=False)
    print('matched', len(out), '->', op)
    for k, v in list(out.items())[:5]:
        print(k, v['stream'], v['score'], v['en'][:60], '|', v['asr'][:60])


if __name__ == '__main__':
    main()