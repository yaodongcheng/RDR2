#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""给 beat 脚本里的每个局部变量"猜一句话的意思"——纯靠它在文件里被怎么用。

不是符号表，是**用法归纳**：同一个变量出现在哪些原语/helper 的位置，就能大致判断它装什么。
输出：{变量名: {label, why, count, kind}}

用法：
    python -X utf8 tools/rdr2_beat_gvar_gloss.py --beat beat_injured_rider --show 40
被 tools/rdr2_script_viewer.py 直接 import 用（gen_gloss / gloss_note）。
"""
import argparse
import os
import re
import sys
from collections import Counter, OrderedDict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BEATS = os.path.join(ROOT, '大镖客2随机事件分析', '01_原材料', '01_游戏脚本')

VAR_RE = re.compile(r'\b([iufbsv]Local_\d+)\b')

# (正则, 类别, 说明)；按"越具体越先命中"排序
EVID = [
    # 数组/表：被当"名字表"索引的
    (r'TASK_[A-Z_]*ANIM\([^,]+,.*?%s\[', '动画字典/片段名数组', '作为 TASK_PLAY_ANIM 的动画名（非第一个参数）'),
    (r'ANIMSCENE::(?:SET|REQUEST)_ANIM_SCENE_PLAY_LIST\([^;\n]*?%s\[', '演出播放段名数组', '作为播放段参数'),
    (r'strcpy_s\(&\(%s\[\)?\.f_23', '生成描述（外观名）', '生成参数表的 .f_23 外观字段'),
    (r'%s\[[^\n]*?\.f_1\s*=', '生成参数表（模型/坐标）', '被写 .f_1（模型哈希）与坐标'),
    (r'CREATE_PED\([^;\n]*?&%s\[?\d*\]?', 'ped 句柄（生成的人）', 'CREATE_PED 生成'),
    (r'CREATE_OBJECT\([^;\n]*?&%s\[?\d*\]?', 'object 句柄（生成的物体）', 'CREATE_OBJECT 生成'),
    (r'CREATE_VEHICLE\([^;\n]*?&%s\[?\d*\]?', '载具句柄', 'CREATE_VEHICLE 生成'),
    (r'func_31\(%s', '语音说者', '作为 func_31 的说话人'),
    (r'func_198\(&%s|func_11\(&%s|func_12\(&%s|func_14\(&%s', 'beat 主数据结构', '被 beat API 传址'),
    (r'func_16\(&?%s|func_21\(%s', '旗标位域', 'func_16 置位 / func_21 测位'),
    (r'func_36\(&%s|func_33\(&%s|func_168\(&%s|func_173\(&%s|func_203\(&%s|func_209\(&%s',
     '计时器', 'func_33/36/168/173 计时器'),
    (r'ANIMSCENE::[A-Z_]+\(%s', '演出句柄', 'anim scene 句柄'),
    (r'TASK_[A-Z_]+\(%s|IS_PED_[A-Z_]+\(%s|SET_PED_[A-Z_]+\(%s', 'ped 句柄', 'ped 原语'),
    (r'IS_ENTITY_[A-Z_]+\(%s|SET_ENTITY_[A-Z_]+\(%s|GET_ENTITY_[A-Z_]+\(%s|FREEZE_ENTITY_POSITION\(%s',
     '实体句柄', '实体原语'),
    (r'func_22\(%s|func_26\(%s|func_186\(%s|func_214\(%s', '实体（被判定/算距离）', '存在性与距离判定'),
    (r'HAS_MODEL_LOADED\(%s|SET_MODEL_AS_NO_LONGER_NEEDED\(%s|REQUEST_MODEL\(%s',
     '模型/资产哈希', '模型请求与加载'),
    (r'BLIP_ADD[A-Z_]*\([^;\n]*?%s', '标记句柄', 'blip（也用于跟踪实体）'),
    (r'func_211\(%s', '提示文本 ID', '目标提示'),
    (r'(?:ATTACH_ENTITY|DETACH_ENTITY|SET_ENTITY_ATTACHED)\([^;\n]*?%s', '附着关系', '附着/分离'),
    (r'AUDIO::[A-Z_]+\(%s', '音频相关', '音频原语参数'),
    (r'PLAYER::[A-Z_]+\(%s', '玩家相关', '玩家原语'),
    (r'OBJECT::[A-Z_]+\(%s|PHYSICS::[A-Z_]+\(%s', '物体/物理', '物体与物理原语'),
]


# 自检：把 (?:a|b) 组剔除后，每个 | 分支都必须含 %s（否则等于全文件匹配）
_bad = []
for _rx, _k, _n in EVID:
    _flat = re.sub(r'\(\?:[^()]*\)', '', _rx)
    for _part in _flat.split('|'):
        if '%s' not in _part:
            _bad.append((_rx, _part))
assert not _bad, 'EVID 缺 %s 的分支: ' + repr(_bad)

KIND_FALLBACK = {'i': '整型', 'u': '句柄/无符号', 'f': '浮点', 'b': '布尔',
                 's': '结构体/字符串', 'v': '坐标（Vector3）'}


def gen_gloss(lines, beat=''):
    """单遍扫描：先按变量收集它出现的行，再只在那些行上跑模式（快 20 倍以上）。"""
    decls = {}
    occ = {}
    for i, ln in enumerate(lines):
        m = re.match(r'^\s*(var|int|float|bool|char\*|char|Vector3|struct<\d+>)\s*(/\*[\d]+\*/)?\s*'
                     r'([iufbsv]Local_\d+)(\[\d+\])?', ln)
        if m:
            decls[m.group(3)] = {'line': i + 1, 'type': m.group(1), 'array': m.group(4) or ''}
        for v in set(VAR_RE.findall(ln)):
            occ.setdefault(v, []).append((i + 1, ln))

    CALL = re.compile(r'([A-Z][A-Z0-9_]*::[A-Z0-9_]+|func_\d+)\s*\(')
    out = OrderedDict()
    for var, d in decls.items():
        pairs = occ.get(var, [])
        hits = [ln for _no, ln in pairs]
        n = len(hits)
        ctx = '\n'.join(hits)                      # 只拼含该变量的行
        body_pairs = [(no, h) for no, h in pairs
                      if not re.match(r'^\s*(?:var|int|float|bool|char|Vector3|struct)', h.strip())]
        body = [h for _no, h in body_pairs]
        assign_vals = set(re.findall(r'\b%s\s*=\s*(-?\d+)\s*;' % var, ctx))
        cmp_vals = set(re.findall(r'\b%s\s*[!=]=\s*(-?\d+)' % var, ctx))
        calls = Counter()
        for h in body:
            for m in CALL.finditer(h):
                calls[m.group(1)] += 1
        label, why = None, []
        if n <= 1:
            label, why = '未使用', []
        else:
            for rx, kind, note in EVID:
                if re.search(rx.replace('%s', re.escape(var)), ctx):
                    label, why = kind, [note]
                    break
            if label is None:
                scalar = var[0] in 'ib'
                if scalar and cmp_vals and not calls:
                    label = '开关（比较 %s）' % '/'.join(sorted(cmp_vals)[:3])
                    why = ['只在条件里出现']
                elif scalar and cmp_vals and len(cmp_vals) <= 3 and calls and calls.most_common(1)[0][0].startswith('func_'):
                    label = '开关/分支标志（比较 %s）' % '/'.join(sorted(cmp_vals)[:3])
                    why = ['作为条件，值域很小']
                elif re.search(r'switch\s*\(\s*%s\s*\)' % var, ctx) and len(assign_vals) >= 2:
                    label = '状态变量（switch 依据）'
                    why = ['被赋 %d 个不同值' % len(assign_vals)]
                elif d['type'] == 'Vector3':
                    # 向量不会被 CREATE_PED 生成，也不会是句柄；它在距离/坐标参数位上
                    # 只有"所有赋值都是常量坐标"才算固定点；声明行的 {0,0,0} 不算
                    alines = [h for h in body if re.search(r'\b%s\s*=' % re.escape(var), h)]
                    if alines and all(re.search(r'=\s*\{\s*-?\d', h) for h in alines):
                        label = '坐标（固定点/摆放点）'
                        why = ['Vector3，只被赋成常量坐标，再用于距离/摆放']
                    else:
                        label = '坐标（位置/距离）'
                        why = ['Vector3，出现在距离/坐标参数位']
                elif calls:
                    top = calls.most_common(2)
                    label = '作 %s 的参数' % top[0][0]
                    why = ['、'.join('%s×%d' % (k, v) for k, v in top)]
                elif cmp_vals:
                    label = '开关（比较 %s）' % '/'.join(sorted(cmp_vals)[:3])
                    why = ['只在条件里出现']
                elif assign_vals:
                    label = '数值状态（%d 个取值）' % len(assign_vals)
                    why = ['只被赋值']
                else:
                    label, why = '引用/占位', ['用法未命中已知模式']
        idxs = sorted(set(re.findall(r'\b%s\[(\d+)\]' % var, ctx)))
        # 赋值内容：只对"固定点"给值；动态坐标的首个赋值往往是 {0,0,0}，写出来反而误导
        value, assign_line = '', 0
        if d['type'] == 'Vector3' and label.startswith('坐标（固定点'):
            for no, h in body_pairs:
                m = re.search(r'\b%s\s*=\s*\{\s*(-?[\d.]+)f?\s*,\s*(-?[\d.]+)f?\s*,\s*(-?[\d.]+)f?'
                              % re.escape(var), h)
                if m:
                    value = '(%s, %s, %s)' % m.groups()
                    assign_line = no
                    break
            if not value:
                for no, h in body_pairs:
                    m = re.search(r'\b%s\s*=\s*(.+?);' % re.escape(var), h)
                    if m:
                        value = m.group(1).strip()
                        if len(value) > 80:
                            value = value[:77] + '…'
                        assign_line = no
                        break
        out[var] = {'label': label, 'why': '；'.join(why), 'count': n,
                    'kind': d['type'], 'array': (len(idxs) if idxs else 0),
                    'line': d['line'], 'distinct_vals': len(assign_vals),
                    'value': value, 'assign_line': assign_line,
                    'calls': calls.most_common(3)}
    return out


def gloss_note(g, var):
    if not g:
        return None
    bits = [g['label']]
    if g.get('array'):
        bits.append('数组')
    if g.get('count'):
        bits.append('%d 次' % g['count'])
    return '推测：' + '｜'.join(bits)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--beat', required=True)
    ap.add_argument('--show', type=int, default=30)
    a = ap.parse_args(argv)
    lines = open(os.path.join(BEATS, a.beat + '.c'), encoding='utf-8', errors='replace').read().split('\n')
    g = gen_gloss(lines, a.beat)
    print('%s：%d 个变量（声明区 %d 行）' % (a.beat, len(g), len(lines)))
    for var, d in list(g.items())[:a.show]:
        print('%-14s L%-5d %-22s %s' % (var, d['line'], d['label'], d['why']))
    used = sum(1 for d in g.values() if d['count'] > 1)
    print('\n有实际用途的：%d / %d' % (used, len(g)))
    return 0


if __name__ == '__main__':
    sys.exit(main())
