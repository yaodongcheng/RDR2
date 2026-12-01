#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""第二遍：对 ASR 覆盖率低于阈值的 ped 库跑完整主 AWC（不再截 200 stream）。"""
import csv
import json
import os
import re
import subprocess
import sys
import time

ROOT = r'D:\BrainMaker\大镖客2解包分析'
STORY = os.path.join(ROOT, 'export', 'story')
PY = sys.executable
TOOL = os.path.join(ROOT, 'tools', 'build_bank_asr_audio_all.py')


def main():
    limit = float(sys.argv[1]) if len(sys.argv) > 1 else 0.5
    y = {}
    for r in csv.DictReader(open(os.path.join(STORY, 'yldb_index.csv'), encoding='utf-8-sig')):
        b = (r.get('bank') or '').strip()
        if b.endswith('.yldb') and re.match(r'^\d{4}_[a-z]_[fm]_', b):
            y[b] = y.get(b, 0) + 1
    todo = []
    for b, n in y.items():
        p = os.path.join(STORY, 'bank_audio_asr', b[:-5] + '.json')
        k = 0
        if os.path.exists(p):
            try:
                k = len(json.load(open(p, encoding='utf-8')))
            except Exception:
                pass
        if n and k / max(1, n) < limit:
            todo.append(b)
    todo.sort()
    print('threshold', limit, 'todo', len(todo), flush=True)
    for i, b in enumerate(todo, 1):
        t0 = time.time()
        log = os.path.join(ROOT, '_logs', 'ped2_' + b + '.log')
        f = open(log, 'w', encoding='utf-8', errors='replace')
        cmd = [PY, '-u', '-X', 'utf8', TOOL, '--bank', b[:-5], '--model', 'tiny.en',
               '--main-only']
        try:
            p = subprocess.run(cmd, stdin=subprocess.DEVNULL, stdout=f,
                               stderr=subprocess.STDOUT, timeout=120)
            rc = p.returncode
        except subprocess.TimeoutExpired:
            rc = 'TIMEOUT'
        f.close()
        print('[%d/%d] %s rc=%s %.1fs' % (i, len(todo), b, rc, time.time() - t0), flush=True)


if __name__ == '__main__':
    main()