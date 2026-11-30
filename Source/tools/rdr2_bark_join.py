#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""通用：把某个 beat 的 call site 接到 ASR→字幕 结果上。"""
import argparse
import csv
import os
import re
from difflib import get_close_matches

ROOT = r'D:\BrainMaker\大镖客2解包分析'


def ctx_of(name):
    if not name:
        return ''
    s = name
    if s.startswith('RE_'):
        parts = s.split('_')
        s = '_'.join(parts[2:]) if len(parts) > 2 else s
    s = re.sub(r'^(BLW|NBX|VAL|LWL|FTH|MTN|PLN|STD|UNI|RHD|STR|BIV|SCM|TWC|WC|LSF|OR)_', '', s)
    s = re.sub(r'^(V1|V2|V3|V4|V5|V6|ALL)_', '', s)
    s = re.sub(r'_(M|F)$', '', s)
    s = re.sub(r'_\d{2}$', '', s)
    return s


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--beat', required=True)
    ap.add_argument('--global', dest='gpath', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--calls', default=os.path.join(ROOT, 'export', 'story', 'beat_speech_callsites.csv'))
    args = ap.parse_args()

    calls = [r for r in csv.DictReader(open(args.calls, encoding='utf-8-sig'))
             if r['beat'] == args.beat]
    barks = list(csv.DictReader(open(args.gpath, encoding='utf-8-sig')))
    by_ctx = {}
    for r in barks:
        for c in {ctx_of(r['line_name']), r['line_name'], ctx_of(r['asr'])}:
            if not c:
                continue
            s = float(r['g_score'])
            if c not in by_ctx or s > by_ctx[c]['g_score']:
                by_ctx[c] = {**r, 'ctx': c, 'g_score': s}
    keys = sorted(by_ctx)
    print(args.beat, 'contexts with bark', len(keys), 'calls', len(calls))

    def lookup(c):
        if c in by_ctx:
            return by_ctx[c]
        n = ctx_of(c)
        if n in by_ctx:
            return by_ctx[n]
        n = n.replace('_RES_', '_RESP_')
        if n in by_ctx:
            return by_ctx[n]
        m = get_close_matches(n, keys, n=1, cutoff=0.82)
        return by_ctx[m[0]] if m else None

    rows = []
    for r in calls:
        c = r['context']
        if not c:
            c = ctx_of((r['names'] or '').split('|')[0])
        m = lookup(c)
        rows.append({
            'line': r['line'], 'function': r['function'], 'branch': r['branch'],
            'context': c, 'params': r['params'], 'speaker': r['speaker'],
            'names': r['names'],
            'bark_bank': m['bank'] if m else '',
            'bark_stream': m['stream'] if m else '',
            'line_name': m['line_name'] if m else '',
            'asr': m['asr'] if m else '',
            'sub_bank': m['g_bank'] if m else '',
            'sub_key': m['g_key'] if m else '',
            'sub_text': m['g_text'] if m else '',
            'score': m['g_score'] if m else '',
        })
    with open(args.out, 'w', encoding='utf-8-sig', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    cov = sum(1 for r in rows if r['sub_text'] and float(r['score']) >= 0.5)
    print('calls with text >=0.5', cov, '/', len(rows))
    print('missing', [r['context'] for r in rows if not r['sub_text']])
    for r in rows[:10]:
        print(r['line'], r['context'], '|', r['sub_text'][:60], r['score'])


if __name__ == '__main__':
    main()
