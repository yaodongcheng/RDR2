#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""用 PEDS 通用 bark 的 ASR 结果，补 023/025 里没对上的通用 context。"""
import argparse
import csv
import os

ROOT = r'D:\BrainMaker\大镖客2解包分析'
GEN = os.path.join(ROOT, 'export', 'story', 'generic_bark_text.csv')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--beat', required=True)
    ap.add_argument('--src', required=True)
    ap.add_argument('--out', required=True)
    args = ap.parse_args()

    gen = list(csv.DictReader(open(GEN, encoding='utf-8-sig')))
    by_ctx = {}
    for r in gen:
        base = r['context']
        base = base[:-3] if base[-2:].isdigit() and base[-3] == '_' else base
        s = float(r['score'])
        if base not in by_ctx or s > by_ctx[base]['score']:
            by_ctx[base] = {**r, 'score': s, 'base': base}

    rows = list(csv.DictReader(open(args.src, encoding='utf-8-sig')))
    filled = 0
    for r in rows:
        if r.get('sub_text'):
            r['source'] = 'asr'
            continue
        c = r.get('context', '')
        m = by_ctx.get(c)
        if not m:
            # 前缀匹配
            for k, v in by_ctx.items():
                if c.startswith(k) or k.startswith(c):
                    if not m or v['score'] > m['score']:
                        m = v
        if m:
            r['bark_bank'] = os.path.basename(GEN)
            r['bark_stream'] = m['stream']
            r['line_name'] = m['context']
            r['asr'] = m['asr']
            r['sub_bank'] = m['sub_bank']
            r['sub_key'] = m['sub_key']
            r['sub_text'] = m['sub_text']
            r['score'] = m['score']
            r['source'] = 'generic_peds'
            filled += 1
        else:
            r['source'] = 'missing'
    with open(args.out, 'w', encoding='utf-8-sig', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    have = sum(1 for r in rows if r.get('sub_text'))
    print(args.beat, 'filled', filled, 'coverage', have, '/', len(rows))
    for r in rows:
        if not r.get('sub_text'):
            print('  missing', r.get('context'), r.get('line'))


if __name__ == '__main__':
    main()
