#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""为脚本级变量/全局变量生成"定名档案"：声明行 + 采样使用行。

函数档案（rdr2_func_dossier.py）只覆盖函数内部的形参/临时量；脚本顶层的
iLocal_/uLocal_/sLocal_/Global_ 没有函数上下文，需要独立的用法采样。

用法：
    python -X utf8 tools/rdr2_var_dossier.py --beat beat_dead_john --out _scratch/vars_025
输出：
    <out>/chunk_000.json ... 每块 50 个变量，含声明行与最多 12 条使用行
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
ROOT = Path(os.environ.get('RDR2_ROOT') or r'D:/BrainMaker/大镖客2解包分析')
sys.path.insert(0, str(TOOLS))
import rdr2_var_audit as VA  # noqa: E402

VAR_RX = re.compile(r'\b([iufbsv](?:Local_|ScriptParam_)\d+)\b')
GLOBAL_RX = re.compile(r'\b(Global_\d+)\b')
DECL_RX = re.compile(r'\b(?:var|int|float|bool|char\s*\*|Vector3|struct<\d+>)\s+'
                     r'(?:/\*[\d*]+\*/\s*)?([iufbsv]Local_\d+|Global_\d+)\b')


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--beat', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--per-chunk', type=int, default=50)
    a = ap.parse_args(argv)
    path, lines = VA.source_rows(a.beat)
    masked = VA.mask_non_code('\n'.join(lines)).split('\n')
    decl = {}
    uses = {}
    for ln, code in enumerate(masked, 1):
        m = DECL_RX.search(code)
        if m:
            decl.setdefault(m.group(1), ln)
        for name in set(VAR_RX.findall(code)) | set(GLOBAL_RX.findall(code)):
            uses.setdefault(name, []).append(ln)
    names = sorted(uses, key=lambda n: (0 if n.startswith('Global_') else 1,
                                        int(re.sub(r'\D', '', n) or 0)))
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    chunks = []
    for i in range(0, len(names), a.per_chunk):
        part = names[i:i + a.per_chunk]
        items = []
        for n in part:
            ls = uses[n]
            sample = []
            # 优先取赋值/比较行，避免只给声明
            for ln in ls:
                code = lines[ln - 1].strip()
                if re.search(r'\b' + re.escape(n) + r'\b\s*(=|\[|\+|-|\*|/|\||&|==|!=|>=|<=|>|<)', code) \
                        or 'if' in code or 'switch' in code:
                    sample.append({'line': ln, 'text': code[:160]})
                if len(sample) >= 12:
                    break
            if len(sample) < 5:
                for ln in ls:
                    if ln == decl.get(n):
                        continue
                    sample.append({'line': ln, 'text': lines[ln - 1].strip()[:160]})
                    if len(sample) >= 8:
                        break
            items.append({'name': n, 'decl_line': decl.get(n, 0), 'uses': len(ls),
                          'sample': sample})
        payload = {'beat': a.beat, 'source': path, 'vars': items}
        fn = 'chunk_%03d.json' % len(chunks)
        (out / fn).write_text(json.dumps(payload, ensure_ascii=False, indent=1) + '\n',
                              encoding='utf-8', newline='\n')
        chunks.append({'file': fn, 'count': len(items)})
    index = {'beat': a.beat, 'source': path, 'total': len(names), 'chunks': chunks}
    (out / 'index.json').write_text(json.dumps(index, ensure_ascii=False, indent=1) + '\n',
                                    encoding='utf-8', newline='\n')
    print('vars=%d chunks=%d out=%s' % (len(names), len(chunks), out))
    print('globals=%d locals=%d' % (sum(1 for n in names if n.startswith('Global_')),
                                    sum(1 for n in names if not n.startswith('Global_'))))
    return 0


if __name__ == '__main__':
    sys.exit(main())