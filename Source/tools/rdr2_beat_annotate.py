#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""给一个 beat 脚本出「结构骨架」：函数表 + 状态机 case + 各类调用分布 + 字符串常量表。

用途：逐行解析前先把 2.5 万行拆成"哪个函数管什么"，避免瞎读。

用法：
    python -X utf8 tools/rdr2_beat_annotate.py beat_injured_rider
    python -X utf8 tools/rdr2_beat_annotate.py beat_injured_rider --func func_184   # 打某个函数原文
"""
import argparse
import collections
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BEATS = os.path.join(ROOT, '大镖客2随机事件分析', '01_原材料', '01_游戏脚本')

FUNC_DEF = re.compile(r'^\s*(?:[\w\*\s]+?)\b(func_\d+)\s*\([^;]*\)\s*$')
SWITCH = re.compile(r'switch\s*\(\s*([iu]Local_\d+)\s*\)')
CASE = re.compile(r'^\s*case\s+(\d+)\s*:')
CATS = [
    ('animscene', re.compile(r'ANIMSCENE::')),
    ('task', re.compile(r'\bTASK::(TASK_[A-Z0-9_]+|_?TASK_[A-Z0-9_]+)\(')),
    ('audio', re.compile(r'\bAUDIO::')),
    ('prop', re.compile(r'\bOBJECT::CREATE_OBJECT')),
    ('ped', re.compile(r'\bPED::CREATE_PED')),
    ('ai', re.compile(r'\bAI::')),
    ('ui', re.compile(r'\b(?:HUD|UIFEED)::')),
    ('text', re.compile(r'\bTEXT_LABEL|_SET_TEXT|SET_OBJECTIVE|DISPLAY_')),
    ('entity', re.compile(r'\bENTITY::')),
    ('player', re.compile(r'\bPLAYER::')),
    ('cam', re.compile(r'\bCAMERA::')),
    ('stream', re.compile(r'\bSTREAMING::')),
]
STR = re.compile(r'"([^"]{3,})"')


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('beat')
    ap.add_argument('--func', help='打印这个函数原文')
    ap.add_argument('--max-str', type=int, default=60)
    a = ap.parse_args(argv)

    path = os.path.join(BEATS, a.beat + '.c')
    lines = open(path, encoding='utf-8', errors='replace').read().split('\n')
    n = len(lines)

    if a.func:
        start = None
        for i, ln in enumerate(lines):
            if FUNC_DEF.match(ln) and FUNC_DEF.match(ln).group(1) == a.func:
                start = i
                break
        if start is None:
            print('找不到', a.func)
            return 2
        depth = 0
        started = False
        for i in range(start, n):
            print('%6d %s' % (i + 1, lines[i]))
            depth += lines[i].count('{') - lines[i].count('}')
            if '{' in lines[i]:
                started = True
            if started and depth == 0:
                break
        return 0

    # 1) 函数表
    funcs = []
    for i, ln in enumerate(lines):
        m = FUNC_DEF.match(ln)
        if m:
            funcs.append((i + 1, m.group(1)))
    print('== %s：%d 行，%d 个本地函数' % (a.beat, n, len(funcs)))
    print('   全局区：1–%d 行' % (funcs[0][0] - 1 if funcs else n))

    # 2) 每个函数的规模与类别计数
    bounds = [(funcs[k][0], funcs[k][1], (funcs[k + 1][0] - 1) if k + 1 < len(funcs) else n)
              for k in range(len(funcs))]
    print('\n%-10s %6s %6s %6s  %s' % ('func', '起', '止', '行数', '类别计数'))
    rows = []
    for start, name, end in bounds:
        text = '\n'.join(lines[start - 1:end])
        c = collections.Counter()
        for k, rx in CATS:
            v = len(rx.findall(text))
            if v:
                c[k] = v
        rows.append((name, start, end, end - start + 1, c))
    big = sorted(rows, key=lambda r: -r[3])[:18]
    for name, start, end, size, c in big:
        print('%-10s %6d %6d %6d  %s' % (name, start, end, size, dict(c)))

    # 3) 状态机
    print('\n== switch 状态机')
    for i, ln in enumerate(lines):
        m = SWITCH.search(ln)
        if m:
            owner = [f for f in bounds if f[0] <= i + 1 <= f[2]]
            print('  %6d switch(%s)  在 %s' % (i + 1, m.group(1), owner[0][1] if owner else '?'))
            depth = 0
            started = False
            cases = []
            for j in range(i, n):
                s = lines[j]
                depth += s.count('{') - s.count('}')
                if '{' in s:
                    started = True
                cm = CASE.match(s)
                if cm:
                    cases.append((j + 1, cm.group(1)))
                if started and depth == 0:
                    break
            print('         case 行号: %s' % ', '.join('%s@%d' % (c, l) for l, c in cases))
            print('         共 %d 个 case' % len(cases))

    # 4) 字符串常量（去重，按出现顺序）
    print('\n== 字符串常量（前 %d 个）' % a.max_str)
    seen = []
    for i, ln in enumerate(lines):
        for m in STR.finditer(ln):
            s = m.group(1)
            if s not in [x[0] for x in seen]:
                seen.append((s, i + 1))
    for s, l in seen[:a.max_str]:
        print('  %6d  %s' % (l, s))
    print('  …共 %d 个不同字符串' % len(seen))

    # 5) 全局变量规模
    print('\n== 全局区变量（前 25 行非空）')
    cnt = 0
    for i in range(0, funcs[0][0] - 1 if funcs else n):
        s = lines[i].strip()
        if s and not s.startswith('//'):
            print('  %6d  %s' % (i + 1, s[:120]))
            cnt += 1
            if cnt >= 25:
                break
    return 0


if __name__ == '__main__':
    sys.exit(main())
