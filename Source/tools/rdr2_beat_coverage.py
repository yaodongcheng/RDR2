#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""解说覆盖率看板：每个 beat 多少行有注释、其中多少是人工校订、函数摘要能覆盖多少。

用法：
    python -X utf8 tools/rdr2_beat_coverage.py            # 打印前 20 + 汇总
    python -X utf8 tools/rdr2_beat_coverage.py --md out.md
"""
import argparse
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, 'export', 'script_viewer', 'data')
BEATS = os.path.join(ROOT, '大镖客2随机事件分析', '01_原材料', '01_游戏脚本')
sys.path.insert(0, os.path.join(ROOT, 'tools'))
from rdr2_beat_curated import CURATED  # noqa: E402
from rdr2_beat_funcs import build as build_funcs  # noqa: E402


def load(beat):
    p = os.path.join(DATA, beat + '.js')
    if not os.path.exists(p):
        return None
    t = open(p, encoding='utf-8').read()
    return json.loads(t[t.index('=') + 1:].rstrip().rstrip(';'))


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--md')
    ap.add_argument('--top', type=int, default=20)
    a = ap.parse_args(argv)
    beats = sorted(x[:-3] for x in os.listdir(DATA) if x.endswith('.js'))
    rows = []
    for b in beats:
        d = load(b)
        if not d:
            continue
        n = d['notes']
        man = len([k for k in n if int(k) in CURATED.get(b, {})])
        rows.append({'beat': b, 'lines': len(d['rows']), 'notes': len(n), 'manual': man})
    rows.sort(key=lambda r: -r['lines'])
    tot_l = sum(r['lines'] for r in rows)
    tot_n = sum(r['notes'] for r in rows)
    tot_m = sum(r['manual'] for r in rows)
    lines = ['# beat 解说覆盖率看板', '',
             '| beat | 行数 | 有注释 | 覆盖率 | 人工校订 | 人工占比 |',
             '|---|---:|---:|---:|---:|---:|']
    for r in rows[:a.top]:
        lines.append('| %s | %d | %d | %.1f%% | %d | %.1f%% |' % (
            r['beat'], r['lines'], r['notes'], 100.0 * r['notes'] / max(1, r['lines']),
            r['manual'], 100.0 * r['manual'] / max(1, r['notes'])))
    lines += ['', '合计：%d 个 beat / %d 行 / %d 行有注释（%.1f%%）/ 其中人工 %d 行（%.1f%%）'
              % (len(rows), tot_l, tot_n, 100.0 * tot_n / max(1, tot_l), tot_m,
                 100.0 * tot_m / max(1, tot_n))]
    text = '\n'.join(lines)
    if a.md:
        open(a.md, 'w', encoding='utf-8', newline='\n').write(text + '\n')
        print('written', a.md)
    else:
        print(text)
    return 0


if __name__ == '__main__':
    sys.exit(main())
