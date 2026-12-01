#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""构建「中文台词 → 英文 + 所属事件/任务 + 精确音频」索引。

输出：
  export/story/dialogue_attribution.json   {key: {events:[...], missions:[...], conversation:""}}
  export/story/dialogue_audio_exact.json   {key: {awc, stream, line_name, beat, context}}
"""
import csv
import glob
import json
import os
import re

ROOT = r'D:\BrainMaker\大镖客2解包分析'
STORY = os.path.join(ROOT, 'export', 'story')
WORLD = os.path.join(ROOT, 'export', 'levels', 'world')
OUT_ATTR = os.path.join(STORY, 'dialogue_attribution.json')
OUT_AUDIO = os.path.join(STORY, 'dialogue_audio_exact.json')

BEATS = [
    ('beat_injured_rider', '050 截肢男', 'beat_injured_rider_callsite_text_final.csv'),
    ('beat_dark_alley_stabber', '023 暗巷捅人', 'beat_dark_alley_stabber_callsite_text_filled.csv'),
    ('beat_dead_john', '025 死去的约翰', 'beat_dead_john_callsite_text_filled.csv'),
]
# 事件专属 yldb bank：整库归到该事件（不含 john_player/arthur 等共享库）
BANK_EVENTS = {
    'reir_rider.yldb': ('beat_injured_rider', '050 截肢男'),
    'redj_woman1.yldb': ('beat_dead_john', '025 死去的约翰'),
}


def awc_event_maps():
    """AWC 子包名 -> 随机事件。例：0867_TWO.awc -> RE_TWO -> beat_trapped_woman。"""
    scripts = os.path.join(ROOT, '大镖客2随机事件分析', '01_原材料', '01_游戏脚本')
    code_beat = {}
    for p in glob.glob(os.path.join(scripts, 'beat_*.c')):
        beat = os.path.splitext(os.path.basename(p))[0]
        try:
            t = open(p, encoding='utf-8', errors='replace').read()
        except Exception:
            continue
        for code in set(re.findall(r'RE_([A-Z0-9]{2,8})_', t)):
            code_beat.setdefault(code, beat)
    title = {}
    idx = os.path.join(ROOT, 'export', 'book_all', '事件索引.csv')
    if os.path.exists(idx):
        for r in csv.DictReader(open(idx, encoding='utf-8-sig')):
            title[r.get('script', '')] = (r.get('type', ''), r.get('title', ''))
    names = {}
    np = os.path.join(ROOT, 'tools', 'rdr2rpf', 'src', 'names.txt')
    if os.path.exists(np):
        for line in open(np, encoding='utf-8', errors='replace'):
            n = line.strip()
            if n:
                h = 0
                for ch in n.lower():
                    h = (h + ord(ch)) & 0xFFFFFFFF
                    h = (h + (h << 10)) & 0xFFFFFFFF
                    h ^= h >> 6
                h = (h + (h << 3)) & 0xFFFFFFFF
                h ^= h >> 11
                h = (h + (h << 15)) & 0xFFFFFFFF
                names[h] = n
    return code_beat, title, names


def find_awc(bank):
    b = bank.lower()
    for d in (os.path.join(ROOT, 'raw', 'story', 'speech', 'S_RE'),
              os.path.join(ROOT, 'raw', 'story', 'speech', 'SCRIPT')):
        p = os.path.join(d, bank)
        if os.path.exists(p):
            return p
    for p in glob.glob(os.path.join(ROOT, 'raw', 'story', 'speech', 'PEDS', '**', bank), recursive=True):
        if os.path.isfile(p):
            return p
    return ''


def phase_of(fn, state):
    if state.startswith('M4 状态'):
        return state
    if fn in ('func_207', 'func_442'):
        return 'M4 13/14 医生/截肢'
    if fn == 'func_227':
        return 'M4 13 送医'
    if fn == 'func_237':
        return 'M4 16/19 善后'
    if fn == 'func_176':
        return 'M4 14–16 动画事件'
    if fn in ('func_180', 'func_181'):
        return 'M4 13–16 交互/动画'
    if state.startswith('M5'):
        return 'M4 13–15 玩家交互'
    return state


def main():
    attr = {}
    audio = {}

    # 050 的逐调用点状态（M4 13 等）
    state_map = {}
    sp = os.path.join(STORY, 'beat_injured_rider_lines_by_state_enriched.csv')
    if os.path.exists(sp):
        for r in csv.DictReader(open(sp, encoding='utf-8-sig')):
            state_map[(r.get('line', ''), r.get('context', ''))] = r.get('state_label', '')

    # 事件台词
    for beat, title, fn in BEATS:
        p = os.path.join(STORY, fn)
        if not os.path.exists(p):
            print('missing', p)
            continue
        for r in csv.DictReader(open(p, encoding='utf-8-sig')):
            key = (r.get('sub_key') or '').upper().replace('0X', '').strip()
            if not key:
                continue
            ev = {
                'beat': beat, 'title': title, 'line': r.get('line', ''),
                'func': r.get('function', ''),
                'context': r.get('context', ''),
                'state': phase_of(r.get('function', ''), state_map.get((r.get('line', ''), r.get('context', '')), r.get('state_label', ''))),
                'kind': r.get('kind', ''), 'score': r.get('score', ''),
            }
            lst = attr.setdefault(key, {}).setdefault('events', [])
            if not any(x['beat'] == beat and x['context'] == ev['context'] and x['line'] == ev['line'] for x in lst):
                lst.append(ev)
            bank = (r.get('bark_bank') or '').strip()
            stream = (r.get('bark_stream') or '').strip()
            if bank.startswith('0x') and stream.isdigit():
                ap = find_awc(bank)
                if ap:
                    audio.setdefault(key, {
                        'awc': os.path.relpath(ap, ROOT).replace('\\', '/'),
                        'stream': int(stream),
                        'line_name': r.get('line_name', ''),
                        'beat': beat, 'context': r.get('context', ''),
                    })

    # 事件专属 bank 的整库归属（红j_woman1 的未调用/备用行也能显示 025）
    yidx = os.path.join(ROOT, 'export', 'story', 'yldb_index.csv')
    if os.path.exists(yidx):
        for r in csv.DictReader(open(yidx, encoding='utf-8-sig')):
            be = BANK_EVENTS.get((r.get('bank') or '').strip())
            if not be:
                continue
            key = (r.get('key') or '').upper().replace('0X', '').strip()
            if not key:
                continue
            d = attr.setdefault(key, {})
            lst = d.setdefault('events', [])
            if not any(x.get('beat') == be[0] for x in lst):
                lst.append({'beat': be[0], 'title': be[1], 'line': '', 'func': '',
                            'context': 'BANK', 'state': '整库归属', 'kind': 'bank',
                            'score': ''})

    # 任务/对话
    missions = {}
    mp = os.path.join(WORLD, 'missions_story.csv')
    if os.path.exists(mp):
        for r in csv.DictReader(open(mp, encoding='utf-8-sig')):
            missions[r['id']] = {'id': r['id'], 'title': r.get('title_zh', ''),
                                 'chapter': r.get('chapter_name', '')}
    cp = os.path.join(STORY, 'conversation_lines.csv')
    if os.path.exists(cp):
        for r in csv.DictReader(open(cp, encoding='utf-8-sig')):
            key = (r.get('key') or '').upper().replace('0X', '').strip()
            if not key:
                continue
            speech = r.get('speech_name') or ''
            mid = speech.split('_')[0]
            m = missions.get(mid)
            conv = (r.get('conv') or '').replace('\\', '/')
            d = attr.setdefault(key, {})
            if m:
                lst = d.setdefault('missions', [])
                if not any(x['id'] == m['id'] for x in lst):
                    lst.append(m)
            if conv:
                d.setdefault('conversation', conv)

    # 所有有 audio_bank → mission 映射的 yldb bank（含 UNMATCHED_AUD）
    bank_meta = {}
    for fn in ('dialogue_bank_map.csv', 'mission_dialogue_index.csv'):
        p = os.path.join(WORLD, fn)
        if not os.path.exists(p):
            continue
        for r in csv.DictReader(open(p, encoding='utf-8-sig')):
            bank = (r.get('audio_bank') or '').strip()
            mid = (r.get('mission_id') or '').strip()
            if not bank or not mid:
                continue
            bank_meta.setdefault(bank, {'id': mid, 'category': r.get('category', '')})
    if bank_meta and os.path.exists(yidx):
        for r in csv.DictReader(open(yidx, encoding='utf-8-sig')):
            bank = (r.get('bank') or '').strip()
            key = (r.get('key') or '').upper().replace('0X', '').strip()
            if not key:
                continue
            # 目标/UI 库：<mission_id>.yldb，bank 名就是任务 ID
            stem = bank[:-5].upper() if bank.lower().endswith('.yldb') else bank.upper()
            mm = missions.get(stem)
            if mm:
                d = attr.setdefault(key, {})
                lst = d.setdefault('missions', [])
                if not any(x.get('id') == mm['id'] for x in lst):
                    lst.append(mm)
            meta = bank_meta.get(bank)
            if not meta:
                continue
            d = attr.setdefault(key, {})
            lst = d.setdefault('missions', [])
            if any(x.get('id') == meta['id'] for x in lst):
                continue
            title = (missions.get(meta['id']) or {}).get('title', '')
            cat = meta.get('category', '')
            lst.append({'id': meta['id'],
                        'title': title or ('%s · 未收录任务（%s）' % (meta['id'], cat or 'UNMATCHED_AUD')),
                        'chapter': cat or 'UNMATCHED_AUD'})

    # ASR 文本匹配的补充音频（非调用点/备用行；精确调用点优先）
    asp = os.path.join(STORY, 'dialogue_audio_asr.csv')
    if os.path.exists(asp):
        for r in csv.DictReader(open(asp, encoding='utf-8-sig')):
            key = (r.get('key') or '').upper().replace('0X', '').strip()
            if not key or key in audio:
                continue
            bank = (r.get('bank') or '').strip()
            stream = (r.get('stream') or '').strip()
            if not bank.startswith('0x') or not stream.isdigit():
                continue
            ap = find_awc(bank)
            if not ap:
                continue
            audio[key] = {
                'awc': os.path.relpath(ap, ROOT).replace('\\', '/'),
                'stream': int(stream), 'line_name': r.get('line_name', ''),
                'beat': r.get('beat', ''), 'context': 'ASR_TEXT',
                'source': 'asr_text', 'score': r.get('score', ''),
                'asr': r.get('asr', ''),
            }

    # 任务台词：<line_id>_01 / <speech_name>_01 哈希 ↔ AWC stream（全量唯一命中）
    mp = os.path.join(STORY, 'dialogue_audio_mission.csv')
    if os.path.exists(mp):
        for r in csv.DictReader(open(mp, encoding='utf-8-sig')):
            key = (r.get('key') or '').upper().replace('0X', '').strip()
            if not key or key in audio or r.get('hits') != '1':
                continue
            try:
                stream = int(r.get('stream', ''))
            except ValueError:
                continue
            audio[key] = {
                'awc': r.get('bank', ''), 'stream': stream,
                'line_name': r.get('match_name', ''), 'beat': '',
                'context': 'MISSION_AUDIO', 'source': 'mission_audio',
                'score': '1.0',
            }

    # ped/语音库 ASR 缓存（build_bank_asr_audio.py 产物）
    bap = os.path.join(STORY, 'bank_audio_asr')
    if os.path.isdir(bap):
        for p in glob.glob(os.path.join(bap, '*.json')):
            try:
                m = json.load(open(p, encoding='utf-8'))
            except Exception:
                continue
            for key, a in m.items():
                key = (key or '').upper().replace('0X', '').strip()
                if not key or key in audio or not a.get('awc'):
                    continue
                audio[key] = {
                    'awc': a['awc'], 'stream': int(a['stream']),
                    'line_name': 'BANK_ASR', 'beat': '', 'context': 'BANK_ASR',
                    'source': 'bank_asr', 'score': a.get('score', ''),
                    'asr': a.get('asr', ''),
                }

    # AWC 子包名归属随机事件：0867_TWO.awc -> RE_TWO -> beat_trapped_woman
    code_beat, ev_title, awc_names = awc_event_maps()
    for key, a in audio.items():
        rel = a.get('awc', '')
        base = os.path.basename(rel)
        if not base.lower().startswith('0x'):
            continue
        try:
            h = int(base, 16)
        except ValueError:
            continue
        name = awc_names.get(h, '')
        m = re.match(r'^\d{4}_([A-Za-z0-9]+)\.awc$', name)
        if not m:
            continue
        beat = code_beat.get(m.group(1).upper())
        if not beat:
            continue
        typ, ttl = ev_title.get(beat, ev_title.get(beat + '.c', ('', '')))
        title = ('%s · %s' % (typ, ttl)) if typ and ttl else (ttl or beat)
        d = attr.setdefault(key, {})
        lst = d.setdefault('events', [])
        if not any(x.get('beat') == beat for x in lst):
            lst.append({'beat': beat, 'title': title, 'line': '', 'func': '',
                        'context': 'AWC_SUBBANK', 'state': 'AWC 子包', 'kind': 'awc_sub'})

    json.dump(attr, open(OUT_ATTR, 'w', encoding='utf-8'), ensure_ascii=False)
    json.dump(audio, open(OUT_AUDIO, 'w', encoding='utf-8'), ensure_ascii=False)
    print('attribution keys', len(attr), 'audio keys', len(audio))
    print('event keys', sum(1 for v in attr.values() if v.get('events')),
          'mission keys', sum(1 for v in attr.values() if v.get('missions')))
    print('->', OUT_ATTR)
    print('->', OUT_AUDIO)


if __name__ == '__main__':
    main()
