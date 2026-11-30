#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""把 050 的 AWC 转写文本匹配到**全量 yldb 字幕库**（不只 reir_rider），
找出医生/玩家/骑手各自说的到底是哪条字幕。

输出：export/story/beat_injured_rider_bark_global.csv
"""
import argparse
import csv
import glob
import os
import re
import sys
from collections import defaultdict
from difflib import SequenceMatcher

ROOT = r'D:\BrainMaker\大镖客2解包分析'
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import rdr2_speech_link as L  # noqa: E402

LANG = os.path.join(ROOT, 'raw', 'story', 'lang', 'american')
STOP = set('a an the and or but if to of in on at for with you your i me my we he she it is are was were be been being this that these those do does did not no so just'.split())


def norm(s):
    s = re.sub(r'~[a-z]+:?[^~]*~', ' ', s or '')
    s = s.lower()
    s = re.sub(r"[^a-z0-9' ]+", ' ', s)
    return re.sub(r'\s+', ' ', s).strip()


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--map', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--prefer', default='')
    args = ap.parse_args(argv)
    subs = []
    for p in glob.glob(os.path.join(LANG, '*.yldb')):
        bank = os.path.basename(p)
        try:
            m = L.parse_yldb(open(p, 'rb').read())
        except Exception:
            continue
        for k, v in m.items():
            n = norm(v)
            if len(n) < 3:
                continue
            subs.append({'bank': bank, 'key': k, 'raw': v, 'norm': n})
    print('subtitles', len(subs))
    post = defaultdict(set)
    for i, s in enumerate(subs):
        for w in set(s['norm'].split()):
            if w not in STOP:
                post[w].add(i)

    rows = list(csv.DictReader(open(args.map, encoding='utf-8-sig')))
    out = []
    for r in rows:
        a = norm(r['asr'])
        toks = [w for w in set(a.split()) if w not in STOP]
        cand = set()
        for w in toks:
            cand |= post.get(w, set())
        if not cand:
            cand = set(range(min(5000, len(subs))))
        if len(cand) > 8000:
            # 取包含最多 token 的候选
            cnt = defaultdict(int)
            for w in toks:
                for i in post.get(w, ()):
                    cnt[i] += 1
            cand = set(sorted(cnt, key=lambda i: -cnt[i])[:8000])
        best = None
        best_reir = None
        for i in cand:
            s = subs[i]
            ratio = SequenceMatcher(None, a, s['norm']).ratio()
            ta, tb = set(a.split()), set(s['norm'].split())
            jac = len(ta & tb) / max(1, len(ta | tb))
            sc = 0.55 * ratio + 0.45 * jac
            if best is None or sc > best[0]:
                best = (sc, s)
            if args.prefer and s['bank'] == args.prefer and (best_reir is None or sc > best_reir[0]):
                best_reir = (sc, s)
        if best:
            sc, s = best
            if best_reir and best_reir[0] >= sc - 0.05:
                sc, s = best_reir
            out.append({**r, 'g_bank': s['bank'], 'g_key': '%08X' % s['key'],
                        'g_text': s['raw'], 'g_score': round(sc, 3),
                        'reir_score': round(best_reir[0], 3) if best_reir else 0})
    out.sort(key=lambda x: -x['g_score'])
    with open(args.out, 'w', encoding='utf-8-sig', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(out[0].keys()))
        w.writeheader()
        w.writerows(out)
    print('rows', len(out), '>=0.6', sum(1 for r in out if r['g_score'] >= 0.6))
    for r in out[:20]:
        print('%-10s s%-3s %-40s | %-60s | %.2f %s'
              % (r['bank'], r['stream'], r['line_name'], r['asr'][:60],
                 r['g_score'], r['g_text'][:50]))


if __name__ == '__main__':
    main()
