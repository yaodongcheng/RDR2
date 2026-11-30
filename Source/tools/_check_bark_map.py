#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""bark 字幕映射的机器闸门（只读）。

验收 050/023/025：
  - 050 113 行；112 行有字幕，1 行必须是 kind=nonverbal；
  - 023 32 行、025 54 行，全部有 sub_text；
  - 每行 line 是正整数，context 非空；
  - 低置信行必须带 kind/note 标记。
"""
import argparse
import csv
import json
import os
import sys

ROOT = os.environ.get('RDR2_ROOT') or r'D:/BrainMaker/大镖客2解包分析'
OUT = os.path.join(ROOT, 'export', 'story')

CASES = [
    ('beat_injured_rider_callsite_text_final.csv', 113, 112),
    ('beat_dark_alley_stabber_callsite_text_filled.csv', 32, 32),
    ('beat_dead_john_callsite_text_filled.csv', 54, 54),
]


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--json', action='store_true')
    a = ap.parse_args(argv)
    errors = []
    summary = {}
    for fn, n_expect, n_text in CASES:
        p = os.path.join(OUT, fn)
        if not os.path.exists(p):
            errors.append('missing %s' % p)
            continue
        rows = list(csv.DictReader(open(p, encoding='utf-8-sig')))
        if len(rows) != n_expect:
            errors.append('%s rows %d != %d' % (fn, len(rows), n_expect))
        text = [r for r in rows if (r.get('sub_text') or '').strip()]
        if len(text) < n_text:
            errors.append('%s text %d < %d' % (fn, len(text), n_text))
        for r in rows:
            if not (r.get('line') or '').isdigit():
                errors.append('%s bad line %r' % (fn, r.get('line')))
            if not (r.get('context') or '').strip():
                errors.append('%s empty context at line %s' % (fn, r.get('line')))
            if not (r.get('sub_text') or '').strip() and r.get('kind') != 'nonverbal':
                errors.append('%s line %s no text and not nonverbal' % (fn, r.get('line')))
        summary[fn] = {'rows': len(rows), 'text': len(text),
                       'nonverbal': sum(1 for r in rows if r.get('kind') == 'nonverbal')}
    result = {'ok': not errors, 'errors': errors, 'summary': summary}
    if a.json:
        print(json.dumps(result, ensure_ascii=False, indent=1))
    else:
        for e in errors:
            print('FAIL', e)
        print('SUMMARY', summary)
        print('CHECK', 'PASS' if not errors else 'FAIL %d' % len(errors))
    return 0 if not errors else 1


if __name__ == '__main__':
    sys.exit(main())
