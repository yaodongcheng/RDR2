#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""025 瓦伦丁女杀手（beat_dead_john）主步骤源码单机账本。

主变量 iLocal_1026（func_66 的 switch L3283）。显式 case 只有
0/1/2/4/5/8/10/11/13/14；13/14 另有外部函数直接写入。
节点标题是按源码动作写的分析标签，不是官方文案；未读透的后果显式待核。
反编译缺损：func_312 缺一个右花括号（L12977），由 Ledger 记录并合成函数边界，
不影响主链；详见 source_ledger.brace_defects。
"""
from __future__ import annotations
import argparse
import json
import os
import sys
from pathlib import Path
from rdr2_state_graph_source import Ledger
import rdr2_state_graph as graph_tool

ROOT = Path(os.environ.get('RDR2_ROOT') or r'D:/BrainMaker/大镖客2解包分析')
OUT = ROOT/'export/story/state_graph_025.json'
SOURCE = ROOT/'raw/script_full/1491.50/beat_dead_john.c'
BEAT = 'beat_dead_john'
VAR = 'iLocal_1026'
TITLES = {
    '0': '0 载入开场演出并布置酒馆门口',
    '1': '1 等待玩家走近女人',
    '2': '2 女人搭话并带路',
    '4': '4 跟随女人上楼',
    '5': '5 房间演出：看到尸体',
    '8': '8 对白演出段',
    '10': '10 女人提出处理尸体',
    '11': '11 监控尸体与猪圈位置',
    '13': '13 收尾清理',
    '14': '14 事件结束清理',
}
DETAILS = {
    '0': ['启动 PED_MAN 演出并设置导航阻挡（L3298–3318）', '这是开场布置，不是玩家可见的阶段文案'],
    '1': ['玩家走到女人面前且无遮挡时，女人开始搭话（L3335）',
          '搭话成立后，事件推进到第 2 步：女人带玩家进酒馆（L3337–3338）',
          '白天靠近则女人逃跑并结束本步（L3329–3332）'],
    '2': ['每帧运行 M13；返回 true 才写 4（L3359）',
          '同帧设置染血床铺、尸体标记与可搬运（L3364–3456）',
          'M13 false 留在 2；白天靠近直接返回（L3351–3359）'],
    '4': ['设置跟随目标 DEADHK_OBJ_01（L3393）', '门/演出条件满足后写 5（L3422–3457）', '玩家离开过远走清理（L3461–3465）'],
    '5': ['房间演出 PBL_NORMAL（L3468）', '条件满足后写 8（L3486–3501）'],
    '8': ['对白段 PBL_DIALOGUE_04（L3510–3522）', '条件满足后写 10（L3528–3545）'],
    '10': ['设置 ACTION_1 并把尸体设为可搬运（L3575–3607）', '写 11；只证明动作/可搬运，不证明玩家已在对话里答应'],
    '11': ['监控尸体与猪圈 volume 的位置关系（L3612–3622）', '本 case 不直接推进主步骤；后续由外部函数写 13/14'],
    '13': ['清理演出、区域、提示与事件标志（L3624–3732）', '完成后写 14（L3733）'],
    '14': ['善后：被绑的女人、布娃娃物理与残留实体（L3735–…）', '不是线程 END；真正终止看调用方清理路径'],
}
LABELS = {
    ('0', '1'): '开场演出就绪',
    ('1', '2'): '玩家走近无遮挡',
    ('2', '4'): 'M13 返回真',
    ('4', '5'): '开门上楼',
    ('5', '8'): '房间演出结束',
    ('8', '10'): '对白结束',
    ('10', '11'): '尸体可搬运',
    ('13', '14'): '清理完成',
    ('4', '13'): '玩家离得太远',
    ('1', 'RETURN_TRUE'): '白天靠近→逃跑',
    ('2', 'RETURN_TRUE'): '白天靠近→逃跑',
}


def build():
    ledger = Ledger.read(SOURCE)
    sw = next(s for s in ledger.switches if s['var'] == VAR)
    cases = {c['value']: c['line'] for c in sw['cases'] if c['value'] != 'default'}
    if set(cases) != set(TITLES):
        raise ValueError(f'source case set changed: {sorted(cases)}; gameplay labels require review')
    writes = [w for w in ledger.scan(VAR) if not w['initialization']]
    groups = {}
    for w in writes:
        frm = w['case'] if w['case'] is not None else 'EXT'
        groups.setdefault((frm, w['to']), []).append(w)
    values = set(cases) | {w['to'] for w in writes}
    nodes = []
    for value in sorted(values, key=lambda x: int(x)):
        nodes.append({'id': value, 'title': TITLES.get(value, f'{value} 外部赋值目标（行为待核）'),
                      'kind': 'state' if value in cases else 'external',
                      'details': DETAILS.get(value, ['源码仅能确认赋值目标，不是显式 case', '外部写入的行为需按函数分别核实']),
                      'source': f'case {value} L{cases[value]}' if value in cases else '/'.join(f'L{w["line"]}' for w in writes if w['to'] == value)})
    nodes.append({'id': 'EXT', 'title': '其他函数直接改变主步骤', 'kind': 'external',
                  'details': ['外部写入接到 13/14；失败/清理路径需按函数分别核实'],
                  'source': '/'.join(f'L{w["line"]}' for w in writes if w['case'] is None)})
    edges = []
    for i, ((frm, to), ws) in enumerate(groups.items(), 1):
        grade = 'reconstructed_missing_case' if any(w['source_case_status'] == 'reconstructed_missing_case' for w in ws) else 'lexical_case'
        edges.append({'id': f'e{frm}_{to}', 'from': frm, 'to': to,
                      'kind': 'external' if frm == 'EXT' else 'switch',
                      'style': 'dashed' if frm == 'EXT' else 'solid',
                      'color': 'muted' if frm == 'EXT' else 'normal', 'priority': i,
                      'source': '/'.join(f'L{w["line"]}' for w in ws), 'source_case_status': grade,
                      'label': ('待核：Jump 后仅能确认目标' if grade == 'reconstructed_missing_case'
                                else LABELS.get((frm, to), '待核：此条件的玩法后果')),
                      'write_count': len(ws)})
    return {'schema': 'rdr2-state-graph/v1',
            'meta': {'event': BEAT, 'title': '025 瓦伦丁女杀手 · 主步骤源码账本（含缺损声明）',
                     'variant': 'source', 'source_file': str(SOURCE.relative_to(ROOT)).replace('\\', '/'),
                     'source_sha256': ledger.sha256,
                     'counts': {'states': len(values), 'state_edges': len(edges), 'monitors': 0, 'control_edges': 0},
                     'notes': [f'显式 case 只有 {sorted(cases)}；节点总数另含赋值目标，不能伪造缺失 case。',
                               f'{len(writes)} 次写入：主 switch {sum(w["case"] is not None for w in writes)}，外部 {sum(w["case"] is None for w in writes)}。',
                               '反编译缺损：func_312 缺一个右花括号，Ledger 以合成函数边界记录；本图主链不依赖该函数。',
                               '节点标题是分析标签（非源码/官方文案）；13/14 是清理与善后，不是线程 END。']},
            'nodes': nodes, 'monitors': [], 'edges': edges}


def main(argv=None):
    ap = argparse.ArgumentParser(); ap.add_argument('--check', action='store_true'); args = ap.parse_args(argv)
    data = build(); errors = graph_tool.validate(data)
    if errors: raise ValueError(errors)
    print('[check] PASS', BEAT, json.dumps(data['meta']['counts']), 'source_sha256=' + data['meta']['source_sha256'])
    if not args.check:
        if not OUT.parent.is_dir(): raise ValueError('output directory must already exist')
        OUT.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8'); print('[json]', OUT)
    return 0


if __name__ == '__main__':
    sys.exit(main())