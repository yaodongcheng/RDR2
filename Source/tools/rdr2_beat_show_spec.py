#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""从 116 个 beat 脚本里抽「演出清单」（复刻用的分镜表）。

一个随机事件脚本里的"动态演出"其实全是**显式脚本调用**，本工具把它们抽成可读清单：

  · TASK 序列（OPEN_SEQUENCE_TASK … CLOSE_SEQUENCE_TASK 之间的走位/动画/搜刮/瞄准）
  · ANIMSCENE（整段演出：场景槽位名、play list 阶段、请求/绑定/播放顺序）
  · TASK_PLAY_ANIM（动画字典 + 片段名，会把 `sLocal_x[n].f_0` 这类数组项还原成字面量）
  · 场景点（SET_SCENARIO_TYPE_ENABLED / CREATE_SCENARIO_POINT_* / TASK_USE_SCENARIO_POINT）
  · 道具（CREATE_OBJECT 的模型名 + 世界坐标）
  · 人物（CREATE_PED / SET_PED_MODEL 的模型名）
  · 镜头（CREATE_CAM / SET_CAM_* / 相机提示）

用法：
    python -X utf8 tools/rdr2_beat_show_spec.py                  # 全量 → CSV + JSON
    python -X utf8 tools/rdr2_beat_show_spec.py --beat beat_injured_rider   # 打一个事件的分镜表
    python -X utf8 tools/rdr2_beat_show_spec.py --summary        # 只打 116 个事件的覆盖统计

输出（export/story/）：
    beat_show_spec.csv   | beat,line,kind,func,args
    beat_show_spec.json  | 逐 beat：counts + sequences + anim_scenes + scenarios + props + peds + cams
"""
import argparse
import collections
import csv
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BEATS = os.path.join(ROOT, '大镖客2随机事件分析', '01_原材料', '01_游戏脚本')
OUT = os.path.join(ROOT, 'export', 'story')
SKIP = {'beat_author', 'beat_diagnostics', 'beat_layout_editor'}

FLD_LIT = re.compile(r'(\w+)\[(\d+)[^\]]*\]\.f_(\d+)\s*=\s*"([^"]*)"')
FLD_HASH = re.compile(r'(\w+)\[(\d+)[^\]]*\]\.f_(\d+)\s*=\s*joaat\("([^"]*)"\)')
ARR_LIT = re.compile(r'(\w+)\[(\d+)[^\]]*\]\s*=\s*"([^"]*)"')
ARR_HASH = re.compile(r'(\w+)\[(\d+)[^\]]*\]\s*=\s*joaat\("([^"]*)"\)')
VAR_LIT = re.compile(r'^\s*(\w+)\s*=\s*"([^"]*)"\s*;')
REF = re.compile(r'\b(\w+)\[(\d+)[^\]]*\](?:\.f_(\d+))?')

# 哪些调用算"演出"
KIND = [
    ('sequence_open', re.compile(r'\bTASK::OPEN_SEQUENCE_TASK\(')),
    ('sequence_close', re.compile(r'\bTASK::CLOSE_SEQUENCE_TASK\(')),
    ('task', re.compile(r'\bTASK::(TASK_[A-Z0-9_]+)\(')),
    ('sequence_apply', re.compile(r'\bAI::TASK_PERFORM_SEQUENCE\(')),
    ('animscene', re.compile(r'\bANIMSCENE::([A-Z_0-9]+)\(')),
    ('anim', re.compile(r'\bANIM::([A-Z_0-9]+)\(')),
    ('scenario', re.compile(r'\bTASK::((?:SET_SCENARIO_TYPE_ENABLED|CREATE_SCENARIO_POINT_[A-Z0-9_]+|TASK_USE_SCENARIO_POINT|TASK_START_SCENARIO_[A-Z0-9_]+))\(')),
    ('prop', re.compile(r'\bOBJECT::(CREATE_OBJECT|CREATE_OBJECT_NO_OFFSET|DELETE_OBJECT|DOOR_SYSTEM_SET_DOOR_STATE)\(')),
    ('ped', re.compile(r'\bPED::(CREATE_PED|SET_PED_MODEL|SET_PED_COMPONENT_VARIATION|SET_PED_RANDOM_COMPONENT_VARIATION)\(')),
    ('cam', re.compile(r'\bCAMERA::(CREATE_CAM|CREATE_CAMERA|DESTROY_CAM|DESTROY_ALL_CAMS|SET_CAM_[A-Z0-9_]+|POINT_CAM_AT_[A-Z0-9_]+|ATTACH_CAM_TO_[A-Z0-9_]+|RENDER_SCRIPT_CAMS|DO_SCREEN_FADE_[A-Z]+)\(')),
]

ASSET = re.compile(r'"((?:script@|script_re@|cut_)[^"]{5,})"')
SCENE_CREATE = re.compile(r'\bANIMSCENE::(_CREATE_ANIM_SCENE|CREATE_ANIM_SCENE)\(')

SCENE_SLOTS = re.compile(r'\bANIMSCENE::SET_ANIM_SCENE_ENTITY\(')


def build_maps(lines):
    """数组/结构体数组/局部变量 → 字面量（含 joaat 名）。"""
    fld = {}
    arr = {}
    var = {}
    for ln in lines:
        for m in FLD_LIT.finditer(ln):
            fld[(m.group(1), int(m.group(2)), int(m.group(3)))] = m.group(4)
        for m in FLD_HASH.finditer(ln):
            fld[(m.group(1), int(m.group(2)), int(m.group(3)))] = m.group(4)
        for m in ARR_LIT.finditer(ln):
            arr[(m.group(1), int(m.group(2)))] = m.group(3)
        for m in ARR_HASH.finditer(ln):
            arr[(m.group(1), int(m.group(2)))] = m.group(3)
        m = VAR_LIT.match(ln)
        if m:
            var[m.group(1)] = m.group(2)
    return fld, arr, var


def annotate(line, fld, arr, var):
    """把 `sLocal_x[n].f_m` / `sLocal_x[n]` 就地还原成「引用 → 字面量」。"""
    def rep(m):
        name, idx = m.group(1), int(m.group(2))
        f = int(m.group(3)) if m.group(3) else None
        if f is None:
            v = arr.get((name, idx))
            return '%s[%d]%s' % (name, idx, '＝"%s"' % v if v else '')
        v = fld.get((name, idx, f))
        return '%s[%d].f_%d%s' % (name, idx, f, '＝"%s"' % v if v else '')
    return REF.sub(rep, line)


def parse_file(path):
    lines = open(path, encoding='utf-8', errors='replace').read().split('\n')
    fld, arr, var = build_maps(lines)
    rows = []
    sequences = []
    assets = []
    cur_seq = None
    for i, ln in enumerate(lines, 1):
        s = ln.strip()
        if not s or s.startswith('//'):
            continue
        for m in ASSET.finditer(s):
            if m.group(1) not in assets:
                assets.append(m.group(1))
        if SCENE_CREATE.search(s):
            rows.append((i, 'animscene_create', '_CREATE_ANIM_SCENE',
                         annotate(s, fld, arr, var)[:300]))
            continue
        kind = None
        func = ''
        for k, rx in KIND:
            m = rx.search(s)
            if m:
                kind = k
                func = m.group(1) if m.groups() else ''
                break
        if not kind or kind == 'sequence_apply':
            # 序列外也要收：AI::TASK_PERFORM_SEQUENCE
            m = KIND[3][1].search(s)
            if m:
                rows.append((i, 'sequence_apply', 'AI::TASK_PERFORM_SEQUENCE', annotate(s, fld, arr, var)[:300]))
            continue
        note = annotate(s, fld, arr, var)
        note = re.sub(r'\s+', ' ', note)[:300]
        if kind == 'sequence_open':
            cur_seq = {'line': i, 'tasks': []}
            sequences.append(cur_seq)
            continue
        if kind == 'sequence_close':
            cur_seq = None
            continue
        rows.append((i, kind, func, note))
        if kind == 'task' and cur_seq is not None:
            cur_seq['tasks'].append({'line': i, 'func': func, 'args': note})
    return rows, sequences, assets


def summarize(rows):
    c = collections.Counter()
    for _l, k, f, _a in rows:
        c[k] += 1
        if k in ('task', 'animscene', 'anim', 'scenario'):
            c[k + ':' + f] += 1
    return c


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--beat', help='只打这一个 beat（不带 .c）')
    ap.add_argument('--summary', action='store_true', help='只打覆盖统计')
    ap.add_argument('--limit', type=int, default=40, help='打印行数上限')
    a = ap.parse_args(argv)
    os.makedirs(OUT, exist_ok=True)

    files = [f for f in sorted(os.listdir(BEATS)) if f.startswith('beat_') and f.endswith('.c')
             and f[:-2] not in SKIP]
    if a.beat:
        files = [f for f in files if f[:-2] == a.beat]
        if not files:
            print('没有这个 beat：%s' % a.beat)
            return 2

    spec = {}
    all_rows = []
    for fn in files:
        beat = fn[:-2]
        rows, seqs, assets = parse_file(os.path.join(BEATS, fn))
        c = summarize(rows)
        # 场景槽位名（SET_ANIM_SCENE_ENTITY 的第 2 个实参）
        slots = []
        for i, k, f, args in rows:
            if k == 'animscene' and f == 'SET_ANIM_SCENE_ENTITY':
                m = re.search(r'\(([^,]+),\s*"([^"]+)"', args)
                if m:
                    slots.append(m.group(2))
        spec[beat] = {
            'counts': {k: v for k, v in c.items() if ':' not in k},
            'top': dict(list((k.split(':', 1)[1], v) for k, v in c.most_common() if k.startswith('task:'))[:12]),
            'sequences': len(seqs),
            'assets': assets[:8],
            'sequence_tasks': [s for s in seqs if s['tasks']][:40],
            'slots': sorted(set(slots)),
        }
        for i, k, f, args in rows:
            all_rows.append((beat, i, k, f, args))

    if a.beat:
        s = spec[files[0][:-2]]
        print('== %s  counts=%s  sequences=%d' % (files[0][:-2], s['counts'], s['sequences']))
        print('   ANIMSCENE 槽位名: %s' % (', '.join(s['slots']) or '—'))
        print('\n-- 序列（OPEN…CLOSE 之间的 TASK）--')
        for q in s['sequence_tasks'][:6]:
            print('   [line %d]' % q['line'])
            for t in q['tasks']:
                print('      %-38s %s' % (t['func'], t['args'][:150]))
        print('\n-- 其余演出调用（前 %d 行）--' % a.limit)
        n = 0
        for beat, i, k, f, args in all_rows:
            if k == 'task':
                continue
            print('  %6d %-12s %-32s %s' % (i, k, f, args[:140]))
            n += 1
            if n >= a.limit:
                break
        return 0

    with open(os.path.join(OUT, 'beat_show_spec.csv'), 'w', encoding='utf-8-sig', newline='') as f:
        w = csv.writer(f)
        w.writerow(['beat', 'line', 'kind', 'func', 'args'])
        for r in all_rows:
            w.writerow(r)
    with open(os.path.join(OUT, 'beat_show_spec.json'), 'w', encoding='utf-8') as f:
        json.dump(spec, f, ensure_ascii=False, indent=1)

    print('beat %d 个；演出调用点 %d 行 → %s' % (len(spec), len(all_rows), os.path.join(OUT, 'beat_show_spec.csv')))
    agg = collections.Counter()
    for b, s in spec.items():
        for k, v in s['counts'].items():
            agg[k] += v
        for k in s['counts']:
            agg['has:' + k] += 1
    print('\n%-14s %-10s %s' % ('类别', '调用数', '覆盖 beat'))
    for k in ('task', 'animscene', 'anim', 'scenario', 'prop', 'ped', 'cam'):
        print('%-14s %-10d %d/116' % (k, agg[k], agg['has:' + k]))
    if a.summary:
        return 0
    return 0


if __name__ == '__main__':
    sys.exit(main())
