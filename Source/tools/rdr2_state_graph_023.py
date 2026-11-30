#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""023 暗巷捅人源码单机账本：显式case与赋值目标严格分开。

旧seed混入女子求助/尸体报酬剧情，不能再作为语义种子。
仅0/1/3/4/7有源码case；Jump缺损区域来源是词法归属，不是
已核行为边。全部赋值点保留；无case不证明终点。多机另见共用builder。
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
OUT = ROOT/'export/story/state_graph_023.json'
SOURCE = ROOT/'大镖客2随机事件分析/01_原材料/01_游戏脚本/beat_dark_alley_stabber.c'
BEAT = 'beat_dark_alley_stabber'
TITLES = {
 '0':'0 系统载入主行凶演出',
 '1':'1 凶手逼迫被害者',
 '3':'3 系统等待计时及场景点可见',
 '4':'4 凶手行凶或被解除武装',
 '7':'7 事件受干预后双方按条件反应',
}
DETAILS = {
 '0':['演出载入后系统启动主场景（L2228–2230）','系统将被害者设为一击必死（L2231）'],
 '1':['按玩家相对位置请求/选择左或右列表','事件接近判断通过后设置计时并进3（L2264–2294）'],
 '3':['计时>2秒且点可见：记下已看见（L2326）','计时>4秒且点可见：激活动作并进4（L2333–2336）'],
 '4':['变体0（main）：动画事件后凶手逃离，写14','变体1（disarm）：动作完成后写14','变体1不必然是复访；入口另受特殊条件影响'],
 '7':['事件受干预后处理凶手/被害者的逃离与反应','来源含外层及其他函数；Jump后运行时来源缺损，不能把全部后续行动都归凶手'],
}
LABELS = {('0','1'):'主行凶场景载入完成', ('1','3'):'玩家接近判定通过',
          ('3','4'):'超过4秒且场景点可见', ('4','14'):'变体0动画事件/变体1动作完成'}

def build():
    ledger=Ledger.read(SOURCE)
    sw=next(s for s in ledger.switches if s['var']=='iLocal_647')
    cases={c['value']:c['line'] for c in sw['cases'] if c['value']!='default'}
    defaults=[c for c in sw['cases'] if c['value']=='default']
    if set(cases)!=set(TITLES): raise ValueError(f'source case set changed: {cases}; gameplay labels require review')
    writes=[w for w in ledger.scan('iLocal_647') if not w['initialization']]
    groups={}
    for w in writes:
        frm=w['case'] if w['case'] is not None else 'EXT'
        groups.setdefault((frm,w['to']),[]).append(w)
    values=set(cases)|{w['to'] for w in writes}
    nodes=[]
    for value in sorted(values,key=lambda x:int(x)):
        nodes.append({'id':value,'title':TITLES.get(value,f'{value} 外部赋值目标（行为待核）'),
                      'kind':'state' if value in cases else 'external',
                      'details':DETAILS.get(value,['源码仅能确认赋值目标，不是显式case','反编译Jump后控制流缺损；不能据无case认定终点']),
                      'source':f'case {value} L{cases[value]}' if value in cases else '/'.join(f'L{w["line"]}' for w in writes if w['to']==value)})
    if defaults:
        nodes.append({'id':'DEFAULT','title':'其他数值走默认分支','kind':'external','details':['源码只有break，不推断事件结束'], 'source':'/'.join(f'default L{c["line"]}' for c in defaults)})
    nodes.append({'id':'EXT','title':'其他函数直接改变主步骤','kind':'external','details':['外部写入接到7/12/14；行为需按函数分别核实'],
                  'source':'/'.join(f'L{w["line"]}' for w in writes if w['case'] is None)})
    edges=[]
    for i,((frm,to),ws) in enumerate(groups.items(),1):
        grade='reconstructed_missing_case' if any(w['source_case_status']=='reconstructed_missing_case' for w in ws) else 'lexical_case'
        edges.append({'id':f'e{frm}_{to}','from':frm,'to':to,'kind':'external' if frm=='EXT' else 'switch',
                      'style':'dashed' if frm=='EXT' else 'solid', 'color':'muted' if frm=='EXT' else 'normal','priority':i,
                      'source':'/'.join(f'L{w["line"]}' for w in ws),'source_case_status':grade,
                      'label':'待核：Jump后仅能确认目标' if grade=='reconstructed_missing_case' else LABELS.get((frm,to),'待核：此条件的玩法后果'),
                      'write_count':len(ws)})
    return {'schema':'rdr2-state-graph/v1','meta':{'event':BEAT,'title':'023 暗巷捅人 · 主步骤源码账本（含缺损声明）',
        'variant':'source','source_file':str(SOURCE.relative_to(ROOT)).replace('\\','/'),'source_sha256':ledger.sha256,
        'counts':{'states':len(values),'state_edges':len(edges),'monitors':0,'control_edges':0},
        'notes':[f'显式case只有{sorted(cases)}；节点总数另含赋值目标，不能伪造缺失case。',
                 f'{len(writes)}次写入：主switch {sum(w["case"] is not None for w in writes)}，外部 {sum(w["case"] is None for w in writes)}。',
                 'Jump @...区域source_case_status=reconstructed_missing_case；词法归属不证明运行时来源。',
                 '8–14是赋值目标，无case不等于终点；未恢复控制流前不得宣称完整行为图。',
                 '节点标题是分析标签（非源码）；旧女子求助/尸体/报酬故事已移除，五个case按源码动作核实，其余行为显式待核。']},
        'nodes':nodes,'monitors':[],'edges':edges}

def main(argv=None):
    ap=argparse.ArgumentParser(); ap.add_argument('--check',action='store_true'); args=ap.parse_args(argv)
    data=build(); errors=graph_tool.validate(data)
    if errors: raise ValueError(errors)
    print('[check] PASS',BEAT,json.dumps(data['meta']['counts']), 'source_sha256='+data['meta']['source_sha256'])
    if not args.check:
        if not OUT.parent.is_dir(): raise ValueError('output directory must already exist')
        OUT.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8'); print('[json]',OUT)
    return 0
if __name__=='__main__': sys.exit(main())
