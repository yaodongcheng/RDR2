#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""批量索引 PEDS/ped 语音库：对每个 yldb bank 调 build_bank_asr_audio_all.py。

后台跑；已存在 bank_audio_asr/<bank>.json 的跳过。
"""
import argparse
import csv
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
    ap = argparse.ArgumentParser()
    ap.add_argument('--limit', type=int, default=0)
    ap.add_argument('--pattern', default=r'^\d{4}_[a-z]_[fm]_')
    ap.add_argument('--shard', type=int, default=0)
    ap.add_argument('--of', type=int, default=1)
    ap.add_argument('--model', default='tiny.en')
    ap.add_argument('--main-only', action='store_true')
    ap.add_argument('--max-streams', type=int, default=200)
    a = ap.parse_args()
    banks = []
    for r in csv.DictReader(open(os.path.join(STORY, 'yldb_index.csv'), encoding='utf-8-sig')):
        b = (r.get('bank') or '').strip()
        if b.endswith('.yldb') and re.match(a.pattern, b):
            if b not in banks:
                banks.append(b)
    banks.sort()
    todo = [b for b in banks if not os.path.exists(os.path.join(STORY, 'bank_audio_asr', b[:-5] + '.json'))]
    todo = [b for i, b in enumerate(todo) if i % a.of == a.shard]
    if a.limit:
        todo = todo[:a.limit]
    print('banks', len(banks), 'todo', len(todo), 'shard', a.shard, '/', a.of, flush=True)
    for i, b in enumerate(todo, 1):
        t0 = time.time()
        log = os.path.join(ROOT, '_logs', 'ped_asr_' + b + '.log')
        f = open(log, 'w', encoding='utf-8', errors='replace')
        cmd = [PY, '-u', '-X', 'utf8', TOOL, '--bank', b[:-5], '--model', a.model,
               '--max-streams', str(a.max_streams)]
        if a.main_only:
            cmd.append('--main-only')
        try:
            p = subprocess.run(cmd, stdin=subprocess.DEVNULL, stdout=f, stderr=subprocess.STDOUT,
                               timeout=30)
            rc = p.returncode
        except subprocess.TimeoutExpired:
            rc = 'TIMEOUT'
            with open(os.path.join(STORY, 'bank_audio_asr', '_timeouts.txt'), 'a', encoding='utf-8') as tf:
                tf.write(b + '\n')
        f.close()
        print('[%d/%d] %s rc=%s %.1fs' % (i, len(todo), b, rc, time.time() - t0), flush=True)


if __name__ == '__main__':
    main()