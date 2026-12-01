#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""对 ASR 空库跑全部 AWC 子包（不再 main-only），尽量补出音频。"""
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
    model = sys.argv[1] if len(sys.argv) > 1 else 'tiny.en'
    dirs = os.path.join(STORY, 'bank_audio_asr')
    todo = []
    for p in os.listdir(dirs):
        if not p.endswith('.json'):
            continue
        path = os.path.join(dirs, p)
        try:
            d = json.load(open(path, encoding='utf-8'))
        except Exception:
            continue
        if not d:
            todo.append(p[:-5])
    todo.sort()
    print('empty banks', len(todo), flush=True)
    for i, b in enumerate(todo, 1):
        t0 = time.time()
        log = os.path.join(ROOT, '_logs', 'ped_empty_' + b + '.log')
        f = open(log, 'w', encoding='utf-8', errors='replace')
        cmd = [PY, '-u', '-X', 'utf8', TOOL, '--bank', b, '--model', model,
               '--max-streams', '0']
        try:
            p = subprocess.run(cmd, stdin=subprocess.DEVNULL, stdout=f,
                               stderr=subprocess.STDOUT, timeout=180)
            rc = p.returncode
        except subprocess.TimeoutExpired:
            rc = 'TIMEOUT'
        f.close()
        print('[%d/%d] %s rc=%s %.1fs' % (i, len(todo), b, rc, time.time() - t0), flush=True)


if __name__ == '__main__':
    main()