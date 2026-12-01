#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""把一个 beat 的全部说话调用归成可核对的一行一份：kind / 说话人 / bank / 字幕。

分母 = `export/story/beat_speech_calls.csv` 里该 beat 的每一行（050=123 / 025=219），
不去重、不抽样；每个调用点的运行时名字按 `rdr2_speech_trace.py` 的候选集保留，
字幕只认 yldb 键或已 ASR 核过的填充表，没有就写"发行版无字幕"并给检索范围。

用法：
    python -X utf8 tools/build_speech_classification.py --beat beat_dead_john
    python -X utf8 tools/build_speech_classification.py --beat beat_injured_rider

输出：export/story/speech_classification_<beat>.csv
列：beat,line,function,branch,speaker,params,expr,candidates,n_candidates,kind,
    audio_bank,sub_bank,sub_key,sub_en,sub_zh,sub_source,proof
"""
from __future__ import annotations

import argparse
import csv
import os
import re
import sys
from collections import Counter

ROOT = os.environ.get('RDR2_ROOT') or r'D:/BrainMaker/大镖客2解包分析'
OUT = os.path.join(ROOT, 'export', 'story')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rdr2_speech_trace import joaat  # noqa: E402

FILLED = {
    'beat_dead_john': 'beat_dead_john_callsite_text_filled.csv',
    'beat_injured_rider': 'beat_injured_rider_callsite_text_final.csv',
}
NAME = {'beat_dead_john': '025 瓦伦丁女杀手', 'beat_injured_rider': '050 截肢男'}


def read_csv(path):
    if not os.path.exists(path):
        return []
    with open(path, encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--beat', required=True)
    a = ap.parse_args(argv)
    beat = a.beat
    calls = [r for r in read_csv(os.path.join(OUT, 'beat_speech_calls.csv')) if r['beat'] == beat]
    sites = {r['line']: r for r in read_csv(os.path.join(OUT, 'beat_speech_callsites_%s.csv' % beat))}
    filled = {r.get('line'): r for r in read_csv(os.path.join(OUT, FILLED[beat]))} if beat in FILLED else {}
    yldb = {}
    for r in read_csv(os.path.join(OUT, 'yldb_index.csv')):
        yldb[r['key'].upper()] = r
    print('denominator=%d sites=%d filled=%d yldb=%d' % (len(calls), len(sites), len(filled), len(yldb)))

    rows = []
    kinds = Counter()
    with_sub = 0
    with_audio = 0
    for c in calls:
        ln = c['line']
        site = sites.get(ln, {})
        cands = [x for x in (site.get('names') or '').split('|') if x]
        src_line = ''
        # 分母行在源码里可能不是调用（例如把 joaat 放在 if 比较里）
        try:
            src = open(os.path.join(ROOT, '大镖客2随机事件分析', '01_原材料', '01_游戏脚本', beat + '.c'),
                       encoding='utf-8-sig').read().splitlines()
            src_line = src[int(ln) - 1].strip()
        except (OSError, IndexError):
            src_line = ''
        is_call = ('(' in src_line) and not re.match(r'^(?:else\s+)?if\s*\(', src_line)
        sub_bank = sub_key = sub_en = sub_zh = ''
        sub_source = ''
        f = filled.get(ln)
        if f and (f.get('sub_key') or '').strip():
            sub_key = f['sub_key'].strip()
            sub_bank = (f.get('sub_bank') or '').strip()
            sub_en = (f.get('sub_text') or '').strip()
            sub_zh = ''
            hit = yldb.get(sub_key.upper().replace('0X', ''))
            if hit:
                sub_bank = sub_bank or hit['bank']
                sub_en = sub_en or hit['en']
                sub_zh = hit['zh']
            sub_source = 'filled:' + (f.get('source') or '')
        if not sub_key:
            for n in cands:
                k = '%08X' % joaat(n)
                hit = yldb.get(k)
                if hit:
                    sub_bank, sub_key, sub_en, sub_zh = hit['bank'], k, hit['en'], hit['zh']
                    sub_source = 'yldb:候选名直查'
                    break
        if cands and all(x.startswith('RE_') for x in cands):
            kind = '事件台词（候选集）'
        elif cands:
            kind = '通用 bark'
        elif not is_call:
            kind = '非说话调用'
        else:
            kind = '未解析（名字是运行时变量）'
        if sub_key:
            proof = '%s 命中 yldb' % (sub_source or 'yldb')
            with_sub += 1
        else:
            proof = '候选名 %d 个均已用 joaat 反查 yldb_index.csv 无键；AWC 侧见 audio_bank' % len(cands)
        audio = (site.get('audio_banks') or '').replace('|', ';')
        if not audio and f:
            bb = (f.get('bark_bank') or '').strip()
            bs = (f.get('bark_stream') or '').strip()
            if bb:
                audio = 'bark:%s#%s' % (bb, bs or '?')
        if audio:
            with_audio += 1
        kinds[kind] += 1
        rows.append({
            'beat': beat, 'line': ln, 'function': site.get('function') or c.get('enclosing', ''),
            'branch': site.get('branch', ''), 'speaker': site.get('speaker') or c.get('speaker', ''),
            'params': site.get('params') or c.get('params', ''), 'expr': site.get('expr', ''),
            'candidates': '|'.join(cands), 'n_candidates': len(cands), 'kind': kind,
            'audio_bank': audio, 'sub_bank': sub_bank, 'sub_key': sub_key,
            'sub_en': sub_en, 'sub_zh': sub_zh, 'sub_source': sub_source, 'proof': proof,
        })

    out = os.path.join(OUT, 'speech_classification_%s.csv' % beat)
    cols = ['beat', 'line', 'function', 'branch', 'speaker', 'params', 'expr', 'candidates',
            'n_candidates', 'kind', 'audio_bank', 'sub_bank', 'sub_key', 'sub_en', 'sub_zh',
            'sub_source', 'proof']
    with open(out, 'w', encoding='utf-8-sig', newline='') as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)
    print('NAME', NAME.get(beat, beat))
    print('rows=%d  kinds=%s' % (len(rows), dict(kinds)))
    print('with_subtitle=%d / %d  with_audio=%d / %d' % (with_sub, len(rows), with_audio, len(rows)))
    print('→', out)
    return 0


if __name__ == '__main__':
    sys.exit(main())