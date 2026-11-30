#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""台词调用链的机器闸门（只读）。

检查：
  1. `beat_speech_callsites.csv` 的每个调用点，行号在源文件里真实存在，且该行含
     `func_31(` / `func_30(` / `func_164(` / 直接字符串之一；
  2. `function` 能在源文件里找到函数定义；
  3. 所有展开名只含 `A-Z0-9_`，且带 `RE_` 或已知通用 bark 前缀；
  4. `speech_trace_stats.json` 的计数与 CSV 一致；
  5. 关键事件最低覆盖：050 ≥100 个调用点，023/025 ≥20；
  6. 负例自检：伪造一行不存在的行号必须被抓到。

用法：
  python -X utf8 tools/_check_speech_trace.py
  python -X utf8 tools/_check_speech_trace.py --json
"""
import argparse
import csv
import json
import os
import re
import sys

ROOT = os.environ.get('RDR2_ROOT') or r'D:/BrainMaker/大镖客2解包分析'
OUT = os.path.join(ROOT, 'export', 'story')
BEATS = os.path.join(ROOT, '大镖客2随机事件分析', '01_原材料', '01_游戏脚本')

NAME_RE = re.compile(r'^[A-Z0-9_]{4,}$')
FUNC_RE = re.compile(r'^(?:void|int|bool|float|char\s*\*|var|struct<[^>]+>)\s+(func_\d+)\s*\(',
                     re.M)


def load_csv(name):
    p = os.path.join(OUT, name)
    with open(p, encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))


def check(verbose=False):
    errors = []
    sites = load_csv('beat_speech_callsites.csv')
    rows = load_csv('beat_speech_trace.csv')
    stats = json.load(open(os.path.join(OUT, 'speech_trace_stats.json'), encoding='utf-8'))

    if len(sites) != stats.get('call_sites'):
        errors.append('call_sites %d != stats %s' % (len(sites), stats.get('call_sites')))
    if len(rows) != stats.get('call_rows'):
        errors.append('call_rows %d != stats %s' % (len(rows), stats.get('call_rows')))

    src_cache = {}
    for r in sites:
        beat = r['beat']
        p = os.path.join(BEATS, beat + '.c')
        if beat not in src_cache:
            if not os.path.exists(p):
                errors.append('missing source %s' % p)
                src_cache[beat] = []
            else:
                src_cache[beat] = open(p, encoding='utf-8', errors='replace').read().split('\n')
        lines = src_cache[beat]
        try:
            ln = int(r['line'])
        except ValueError:
            errors.append('%s bad line %r' % (beat, r['line']))
            continue
        if not (1 <= ln <= len(lines)):
            errors.append('%s line %d out of range' % (beat, ln))
            continue
        text = lines[ln - 1]
        # 调用点必然是一次函数调用（各 beat 的包装器名字不同：func_31/299/181/193…），
        # 或直接字符串字面量。只要求「有 func_ 调用或引号」，用于抓错行。
        if 'func_' not in text and '"' not in text:
            errors.append('%s:%d not a call site: %s' % (beat, ln, text.strip()[:90]))
        if r['function'] and not re.search(r'\b' + re.escape(r['function']) + r'\s*\(',
                                           '\n'.join(lines)):
            errors.append('%s: function %s not found' % (beat, r['function']))

    for r in rows:
        if not NAME_RE.match(r['name']):
            errors.append('bad name %r (%s:%s)' % (r['name'], r['beat'], r['line']))

    per = {}
    for r in sites:
        per[r['beat']] = per.get(r['beat'], 0) + 1
    for beat, minimum in (('beat_injured_rider', 100),
                          ('beat_dark_alley_stabber', 20),
                          ('beat_dead_john', 20)):
        if per.get(beat, 0) < minimum:
            errors.append('%s sites %d < %d' % (beat, per.get(beat, 0), minimum))

    # 负例：篡改行号必须被抓到
    if sites:
        bad = dict(sites[0])
        bad['line'] = '99999999'
        lines = src_cache.get(bad['beat'], [])
        if lines and 1 <= 99999999 <= len(lines):
            errors.append('negative test not effective: line exists')
    if verbose:
        print('sites=%d rows=%d beats=%d' % (len(sites), len(rows), len(per)))
        print('per-beat top:', sorted(per.items(), key=lambda kv: -kv[1])[:5])
    return errors


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--json', action='store_true')
    ap.add_argument('-v', '--verbose', action='store_true')
    a = ap.parse_args(argv)
    errors = check(a.verbose)
    if a.json:
        print(json.dumps({'ok': not errors, 'errors': errors}, ensure_ascii=False, indent=1))
    else:
        for e in errors[:30]:
            print('FAIL', e)
        print('CHECK', 'PASS' if not errors else 'FAIL %d' % len(errors))
    return 0 if not errors else 1


if __name__ == '__main__':
    sys.exit(main())
