#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""台词检索闸门：中文 → 英文 + 事件/任务 + 精确音频。

用法：
    python tools/_check_dialogue_lookup.py --url http://127.0.0.1:8792
"""
import argparse
import json
import sys
import urllib.parse
import urllib.request

CASES = [
    # q, bank(optional), key, expect_event, expect_audio
    ('我的胳膊', 'reir_rider.yldb', '0x511BB0E5', '050 截肢男', True),
    ('你们男人都一个样', 'redj_woman1.yldb', '0xA626C4CF', '025 死去的约翰', True),
    ('谁来救救我', '0846_a_f_m_civ_black_avoid_01.yldb', '0xCEC182AC', '023 暗巷捅人', True),
    ('嘿，先生', 'redj_woman1.yldb', '0xD2617374', '025 死去的约翰', True),
]


def get_json(base, path):
    with urllib.request.urlopen(base + path, timeout=30) as r:
        return json.loads(r.read().decode('utf-8'))


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--url', default='http://127.0.0.1:8792')
    a = ap.parse_args(argv)
    base = a.url.rstrip('/')
    errors = []
    for q, bank, key, event, need_audio in CASES:
        qs = urllib.parse.urlencode({'q': q, 'limit': 50, 'bank': bank})
        try:
            data = get_json(base, '/api/dialogue/search?' + qs)
        except Exception as e:
            errors.append('%s: search failed %s' % (q, e))
            continue
        rows = data.get('yldb') or []
        row = next((r for r in rows if (r.get('key') or '').upper() == key.upper()), None)
        if not row:
            errors.append('%s: key %s not found' % (q, key))
            continue
        evs = row.get('events') or []
        if not any(e.get('title') == event for e in evs):
            errors.append('%s: event %s missing (got %s)' % (q, event, [e.get('title') for e in evs]))
        if not row.get('en'):
            errors.append('%s: English missing' % q)
        src = (row.get('audio') or {}).get('src')
        if need_audio and not src:
            errors.append('%s: audio src missing' % q)
        if src:
            try:
                with urllib.request.urlopen(base + src, timeout=30) as r:
                    raw = r.read(2000)
                    ctype = r.headers.get('Content-Type', '')
                    if r.status != 200 or len(raw) < 100 or 'audio' not in ctype:
                        errors.append('%s: audio bad %s %s %s' % (q, r.status, ctype, len(raw)))
            except Exception as e:
                errors.append('%s: audio fetch failed %s' % (q, e))
        print('%-14s key=%s event=%s audio=%s' % (q, key, bool(evs), bool(src)))
    # 任务归属
    try:
        data = get_json(base, '/api/dialogue/search?' + urllib.parse.urlencode({'q': '我发誓', 'limit': 20}))
        if not any(r.get('missions') for r in (data.get('yldb') or [])):
            errors.append('我发誓: mission attribution missing')
        else:
            print('mission attribution OK')
    except Exception as e:
        errors.append('mission search failed %s' % e)

    # 普通任务 bank（未匹配标题也要有 PHM5 归属）
    try:
        data = get_json(base, '/api/dialogue/search?' + urllib.parse.urlencode(
            {'q': '把你找到的东西', 'limit': 10, 'bank': 'phm5aud.yldb'}))
        row = next((r for r in (data.get('yldb') or []) if (r.get('key') or '').upper() == '0XA3CD7ACD'), None)
        if not row:
            errors.append('PHM5: key 0xA3CD7ACD not found')
        elif not any(m.get('id') == 'PHM5' for m in (row.get('missions') or [])):
            errors.append('PHM5: mission attribution missing')
        else:
            src = (row.get('audio') or {}).get('src')
            if not src:
                errors.append('PHM5: audio src missing')
            else:
                try:
                    with urllib.request.urlopen(base + src, timeout=30) as r:
                        if r.status != 200 or len(r.read(2000)) < 100 or 'audio' not in r.headers.get('Content-Type', ''):
                            errors.append('PHM5: audio bad')
                except Exception as e:
                    errors.append('PHM5: audio fetch failed %s' % e)
            print('PHM5 mission + audio OK' if not [x for x in errors if x.startswith('PHM5:')] else 'PHM5 FAIL')
    except Exception as e:
        errors.append('PHM5 search failed %s' % e)

    # 泛用 ped 语音库（无任务，但必须给语音库 + ASR 匹配音频）
    try:
        data = get_json(base, '/api/dialogue/search?' + urllib.parse.urlencode(
            {'q': '我的脚骨折了', 'limit': 10, 'bank': '0867_a_f_m_civ_poor_white_avoid_05.yldb'}))
        row = next((r for r in (data.get('yldb') or []) if (r.get('key') or '').upper() == '0X14593E5D'), None)
        if not row:
            errors.append('0867: key 0x14593E5D not found')
        else:
            if not row.get('voice'):
                errors.append('0867: voice label missing')
            if not any('Trapped Woman' in (e.get('title') or '') for e in (row.get('events') or [])):
                errors.append('0867: AWC sub-bank event missing')
            src = (row.get('audio') or {}).get('src')
            if not src:
                errors.append('0867: audio src missing')
            else:
                try:
                    with urllib.request.urlopen(base + src, timeout=30) as r:
                        if r.status != 200 or len(r.read(2000)) < 100 or 'audio' not in r.headers.get('Content-Type', ''):
                            errors.append('0867: audio bad')
                except Exception as e:
                    errors.append('0867: audio fetch failed %s' % e)
            print('0867 voice + audio OK' if not [x for x in errors if x.startswith('0867:')] else '0867 FAIL')
    except Exception as e:
        errors.append('0867 search failed %s' % e)

    # 目标/UI 库（<mission_id>.yldb）任务归属
    try:
        data = get_json(base, '/api/dialogue/search?' + urllib.parse.urlencode(
            {'q': '帮派成员的马死了', 'limit': 5, 'bank': 'wnt1.yldb'}))
        row = next((r for r in (data.get('yldb') or []) if (r.get('key') or '').upper() == '0X46C4BA45'), None)
        if not row or not any(m.get('id') == 'WNT1' for m in (row.get('missions') or [])):
            errors.append('WNT1: mission attribution missing')
        else:
            print('WNT1 mission attribution OK')
    except Exception as e:
        errors.append('WNT1 search failed %s' % e)

    # 短标签 key/EN 必须用 dump offset 精确定位
    try:
        data = get_json(base, '/api/dialogue/search?' + urllib.parse.urlencode(
            {'q': '让马克', 'limit': 25, 'bank': 'rmayr.yldb'}))
        row = next((r for r in (data.get('yldb') or []) if r.get('offset') == '00002690'), None)
        if not row or (row.get('key') or '').upper() != '0X134D281D' or not row.get('en'):
            errors.append('rmayr: offset/key/EN mismatch')
        else:
            print('rmayr offset/key/EN OK')
    except Exception as e:
        errors.append('rmayr search failed %s' % e)

    if errors:
        for e in errors:
            print('FAIL', e)
        print('DIALOGUE LOOKUP: FAIL')
        return 1
    print('DIALOGUE LOOKUP: PASS')
    return 0


if __name__ == '__main__':
    sys.exit(main())
