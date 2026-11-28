#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""台词 → 音频定位：给每句台词算出「音频 wave 名 + 语音包（.awc）+ 包内条目哈希」。

背景（2026-11-28 实测）：
  · 对话台词的音频名 = `行ID` + `_01/_02…`（`conversation_assets.json` 里是**精确**的 wave 名列表）
  · RDR2 语音按**说话人**分包：`x64/audio/sfx/S_RE.rpf` 里 861 个 `.awc`，条目名 = joaat(可读名)，
    `names.txt` 能把 861/861 全部还原（如 `JOHN_PLAYER_MC.awc`、`PC_TOWNSPERSON_TWO.awc`）
  · `.awc` 内部：ADAT v1，明文头 + 每 stream 一条 vorbis（`codec=0x08`）、48 kHz、单声道，
    另有 `RSC8` 面部动画资源；**音频帧本身被逐帧混淆**（首字节 LSB 恒为 1，不是标准 vorbis 包），
    解成可播波形要靠 RDR2AudioTool 那类工具 / 后续解混淆
  · 每条 stream 与台词文本的对应（speech2.dat14.rel 的映射）**尚未解出** —— 所以本工具给的是
    「这句话在哪个语音包里、wave 叫什么、包里哪几条 stream 可能是它（按时长排序）」，不是逐句音频文件

用法：
    python -X utf8 tools/rdr2_dialogue_audio.py index          # 建索引（默认扫 S_RE/SCRIPT/PEDS_00-10/S_MISC）
    python -X utf8 tools/rdr2_dialogue_audio.py show "JOHN_PLAYER_MC"
    python -X utf8 tools/rdr2_dialogue_audio.py cmd 0x16720A8C S_RE

输出（export/story/）：
    dialogue_audio.csv   | line_key,line_id,speech_name,actor,wave,bank,pack,entry,size,yldb_key,zh,en
    dialogue_audio.json  | { "<yldb_key 8hex>": {wave,bank,pack,entry,size,actor,...} }
"""
import argparse
import collections
import csv
import json
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'export', 'story')
GAME = r'H:\EPICGAMES\RedDeadRedemption2'
SFX = os.path.join(GAME, 'x64', 'audio', 'sfx')
EXE = os.path.join(ROOT, 'tools', 'rdr2rpf', 'bin', 'Release', 'net9.0', 'rdr2rpf.exe')
NAMES = os.path.join(ROOT, 'tools', 'rdr2rpf', 'src', 'names.txt')
CACHE = os.path.join(ROOT, '_scratch', 'speech_20261128', 'lists2')

PACKS = ['S_RE', 'SCRIPT', 'S_MISC', 'WALLA'] + ['PEDS_%02d' % i for i in range(11)]


def joaat(s):
    h = 0
    for ch in s.lower():
        h = (h + ord(ch)) & 0xFFFFFFFF
        h = (h + (h << 10)) & 0xFFFFFFFF
        h ^= h >> 6
    h = (h + (h << 3)) & 0xFFFFFFFF
    h ^= h >> 11
    h = (h + (h << 15)) & 0xFFFFFFFF
    return h


def load_names():
    m = {}
    with open(NAMES, encoding='utf-8', errors='replace') as f:
        for line in f:
            n = line.strip()
            if n:
                m[joaat(n)] = n
    return m


def load_waves():
    """社区整理的全量 wave 名（RDR2AudioTool 抽的），用来判定 `<行ID>_NN` 是否真实存在。"""
    p = os.path.join(ROOT, '_scratch', 'speech_20261128', 'ext', 'strings.txt')
    s = set()
    if os.path.exists(p):
        with open(p, encoding='utf-8', errors='replace') as f:
            for line in f:
                n = line.strip()
                if n:
                    s.add(n)
    return s


def resolve_waves(base, waves, n=5):
    """`<base>_01` … `<base>_0n` 里真实存在的那些。"""
    out = []
    for i in range(1, n + 1):
        w = '%s_%02d' % (base, i)
        if w in waves:
            out.append(w)
    if not out:
        for i in range(1, n + 1):
            w = '%s_%d' % (base, i)
            if w in waves:
                out.append(w)
    return out


def pack_entries(pack):
    """读某个 audio 包的 TOC（缓存），返回 [(hash, size, name)]。"""
    os.makedirs(CACHE, exist_ok=True)
    cache = os.path.join(CACHE, pack + '.tsv')
    if not os.path.exists(cache):
        rpf = os.path.join(SFX, pack + '.rpf')
        if not os.path.exists(rpf):
            return []
        p = subprocess.run([EXE, 'list', rpf], capture_output=True, text=True, encoding='utf-8',
                           errors='replace')
        with open(cache, 'w', encoding='utf-8', newline='\n') as f:
            f.write(p.stdout)
    rows = []
    for line in open(cache, encoding='utf-8', errors='replace'):
        m = re.search(r'(0x[0-9A-Fa-f]{8})', line)
        if not m:
            continue
        size = re.search(r'^\s+(\d+)\s+res=', line)
        rows.append((int(m.group(1), 16), int(size.group(1)) if size else 0))
    return rows


def norm(s):
    return re.sub(r'[^a-z0-9]', '', s.lower())


def build_actor_banks(names_by_hash, pack_rows):
    """把 awc 名按「可能的人名 token」建索引：JOHN_PLAYER_MC -> john。"""
    by_token = collections.defaultdict(list)
    for h, size, name, pk in pack_rows:
        base = os.path.splitext(name)[0]
        toks = re.split(r'[_\-]', base.upper())
        for t in toks:
            if len(t) >= 3 and t not in ('MC', 'PC', 'SS', 'RE', 'AUD', 'M', 'F'):
                by_token[norm(t)].append((name, h, size, pk))
    return by_token


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('sub', choices=['index', 'show', 'cmd'])
    ap.add_argument('arg', nargs='*')
    a = ap.parse_args(argv)
    os.makedirs(OUT, exist_ok=True)

    names = load_names()
    pack_rows = []
    for pk in PACKS:
        ent = pack_entries(pk)
        got = 0
        for h, size in ent:
            n = names.get(h)
            if n:
                pack_rows.append((h, size, n, pk))
                got += 1
        print('[%-8s] %4d 条，可读名 %4d' % (pk, len(ent), got))

    if a.sub == 'show':
        want = norm(a.arg[0]) if a.arg else ''
        hits = [r for r in pack_rows if want in norm(r[2])]
        print('\n匹配 %d 条：' % len(hits))
        for h, size, n, pk in hits[:40]:
            print('  %-34s %-8s 0x%08X %8d B' % (n, pk, h, size))
        return 0

    if a.sub == 'cmd':
        h = int(a.arg[0], 16) if a.arg else 0
        pk = a.arg[1] if len(a.arg) > 1 else 'S_RE'
        print('"%s" extract "%s" "%s" 0x%08X' % (EXE, os.path.join(SFX, pk + '.rpf'),
                                                 os.path.join(OUT, 'audio_banks'), h))
        return 0

    # ---- index ----
    by_token = build_actor_banks(names, pack_rows)
    wave_set = load_waves()
    print('wave 名表 %d 条' % len(wave_set))
    bank_by_name = {r[2]: r for r in pack_rows}
    conv = list(csv.DictReader(open(os.path.join(OUT, 'conversation_index.csv'), encoding='utf-8-sig')))
    lines = list(csv.DictReader(open(os.path.join(OUT, 'conversation_lines.csv'), encoding='utf-8-sig')))
    assets = json.load(open(os.path.join(OUT, 'conversation_assets.json'), encoding='utf-8'))

    # line_key(=speech name) -> (line_id, yldb key, zh, en)
    by_name = {}
    for r in lines:
        if r['speech_name']:
            by_name.setdefault(r['speech_name'], r)

    rows = []
    for c in conv:
        lk = c['line_key']
        src = by_name.get(lk)
        if not src:
            continue
        lid = c['speech_context']
        waves = assets.get(lid) or resolve_waves(lid, wave_set)
        actor = c['actor']
        banks = by_token.get(norm(actor), []) if actor else []
        bank_names = [b[0] for b in banks[:3]]
        packs = sorted({bank_by_name[b][3] for b in bank_names if b in bank_by_name})
        rows.append({
            'line_key': lk,
            'line_id': lid,
            'speech_name': lk,
            'actor': actor,
            'wave': ';'.join(waves[:6]),
            'bank': ';'.join(bank_names),
            'pack': ';'.join(packs),
            'entry': ';'.join('0x%08X' % b[1] for b in banks[:3]),
            'size': ';'.join(str(b[2]) for b in banks[:3]),
            'yldb_key': src['key'],
            'zh': src['zh'],
            'en': src['en'],
        })

    p = os.path.join(OUT, 'dialogue_audio.csv')
    with open(p, 'w', encoding='utf-8-sig', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    js = {}
    for r in rows:
        k = (r['yldb_key'] or '').upper().replace('0X', '')
        if k:
            js[k] = {'wave': r['wave'], 'bank': r['bank'], 'pack': r['pack'],
                     'entry': r['entry'], 'size': r['size'], 'actor': r['actor'],
                     'line_id': r['line_id']}
    pj = os.path.join(OUT, 'dialogue_audio.json')
    json.dump(js, open(pj, 'w', encoding='utf-8'), ensure_ascii=False)

    # 统计
    has_bank = sum(1 for r in rows if r['bank'])
    has_wave = sum(1 for r in rows if r['wave'])
    print('\n台词 %d 条；有 wave 名 %d；能对上语音包 %d (%.1f%%)' % (
        len(rows), has_wave, has_bank, 100.0 * has_bank / max(1, len(rows))))
    actors = collections.Counter(r['actor'] for r in rows if r['bank'])
    print('能对上语音包的说话人 top10：%s' % actors.most_common(10))
    print('→ %s\n→ %s' % (p, pj))
    return 0


if __name__ == '__main__':
    sys.exit(main())
