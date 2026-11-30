#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Source-driven multism builder; see random-event precision standard §2.

Graphs cover event-local switch lvalues, every direct write and initialization.
All other switches are included in the immutable source inventory, not silently
called state machines. No guessed 4->7, counter range, or terminal state.
Pending semantic labels are intentionally explicit; structural PASS != DoD.
"""
from __future__ import annotations
import copy
import json
import os
import re
from pathlib import Path
from rdr2_state_graph_source import Ledger, check_write_edges
from rdr2_state_graph_multism import validate
ROOT = Path(os.environ.get('RDR2_ROOT') or r'D:/BrainMaker/大镖客2解包分析')
CONFIG = {
 '050': {'beat':'beat_injured_rider', 'source':'raw/script_full/1491.50/beat_injured_rider.c',
         'order':['iLocal_887','iLocal_885','iLocal_659','iLocal_886'], 'cn':'截肢男', 'primary':'iLocal_886'},
 '023': {'beat':'beat_dark_alley_stabber', 'source':'大镖客2随机事件分析/01_原材料/01_游戏脚本/beat_dark_alley_stabber.c',
         'order':['iLocal_648','iLocal_431','iLocal_816','iLocal_647','iLocal_646','iLocal_649','iLocal_820'], 'cn':'暗巷捅人',
         'primary':'iLocal_647', 'curated_values':('0','1','3','4','7')},
 # 025: main step is iLocal_1026 (func_66 switch L3283); 13/14 also get external writes.
 '025': {'beat':'beat_dead_john', 'source':'raw/script_full/1491.50/beat_dead_john.c',
         'order':['iLocal_1026','iLocal_1027','iLocal_1028','iLocal_1029','iLocal_1030','iLocal_15',
                  'iLocal_1032','iLocal_1185','iLocal_1186','iLocal_1031','iLocal_1172','iLocal_1162',
                  'iLocal_1173','iLocal_1180','iLocal_1171','iLocal_1163','iLocal_1174','iLocal_1178',
                  'iLocal_1179','iLocal_1025','iLocal_1033'],
         'cn':'瓦伦丁女杀手', 'primary':'iLocal_1026', 'root':'iLocal_1027',
         'curated_values':('0','1','2','4','5','8','10','11','13','14'),
         'machine_names':{'iLocal_1173':'打招呼：陌生人反应与接受/拒绝',
                          'iLocal_15':'异常监视：女人死亡/击倒/玩家离开',
                          'iLocal_1174':'门口路人：生成三个背景 NPC'},
         'machine_copy':{'iLocal_1173':{
             '0':('0 女人注意到玩家并紧张', ['玩家进入约 10–12m 且视线通、未骑马时，女人播放紧张反应（L10447–10464）', '系统出现“陌生人”标记，女人进入下一段']),
             '1':('1 玩家走近，女人转身打招呼', ['玩家走到 5m 内，女人转身面对玩家、播放打招呼上身动画（L10466–10545）', '系统在楼梯口创建触发体积，女人进入下一段']),
             '2':('2 女人等玩家回应（接受/拒绝）', ['女人等待玩家选择“接受/拒绝”，并处理玩家走开又回来（L10546–10660）', '接受、拒绝或超时后，女人都会进入下一段']),
             '3':('3 女人按回应说同意或拒绝', ['女人按玩家的回应说同意/拒绝台词（L10661–10686）', '台词事件触发后，女人进入收尾段']),
             '4':('4 结束打招呼，继续事件', ['系统清理打招呼任务序列，本组结束（L10687–10716）', '控制权回到主事件机，继续等玩家上楼']),
             'DYNAMIC':('下一段（本组自增）', ['本组每段结束时 iLocal_1173 自增 1，进入下一段', '第 4 段结束后本组返回，控制权回主事件机']),
         },
         'iLocal_15':{
             '0':('0 正常进行', ['女人存活、玩家在事件内，主步骤正常推进（L1590–1604）']),
             '1':('1 正常（监视器已启动）', ['监视器已启动，当前没有异常（L1605–1607）']),
             '2':('2 女人被击倒/失能', ['女人被击倒或失能（L3916–3921）', '监视器切到击倒失败 UI（L1608–1612）']),
             '3':('3 女人死亡', ['女人死亡且不是击倒（L3909–3914）', '监视器切到死亡失败 UI（L1613–1615）']),
             '4':('4 玩家离开/事件失败', ['玩家离开或事件失败（L1580–1586、L9059、L18317、L26024）', '监视器切到失败 UI（L1616–1641）']),
             '5':('5 待核：交付分支', ['由 iLocal_1200/1201 条件写入（L1475–1477）', '具体玩法含义待核']),
             '6':('6 初始化/重置', ['初始化或重置监视器（L894）']),
         },
         'iLocal_1174':{
             '0':('0 生成第一个门口路人', ['在酒馆门口锚点生成第 1 个背景 NPC，令其在区域内游荡（L11493–11497）']),
             '1':('1 生成第二个门口路人', ['在锚点 +1 偏移处生成第 2 个背景 NPC，令其游荡（L11499–11503）']),
             '2':('2 生成第三个门口路人', ['在锚点 -1 偏移处生成第 3 个背景 NPC（L11505–11508）', '把 iLocal_1175 设为 3，标记路人已生成完（L11509）']),
         }},
         'dynamic_labels':{'iLocal_1173':'进入下一段（自增）'},
         'ext_labels':{'iLocal_15':{
             '0':'异常解除→0', '2':'女人被击倒→2', '3':'女人死亡→3',
             '4':'玩家离开/失败→4', '5':'交付分支→5', '6':'初始化→6',
         }},
         'cross_labels':{'iLocal_15':{
             '0':'异常解除→0', '2':'女人被击倒→2', '3':'女人死亡→3',
             '4':'玩家离开/失败→4', '5':'交付分支→5', '6':'初始化→6',
         }},
         'init_notes':{
             'iLocal_1026':'事件主步骤；0 表示事件尚未开始，先载入开场演出',
             'iLocal_1027':'根机阶段；0 表示总控从第 0 段开始',
             'iLocal_1173':'打招呼进度；0 表示女人还没注意到玩家',
             'iLocal_15':'异常监视初值；0 表示没有异常',
             'iLocal_1174':'生成进度；0 表示还没生成路人',
         },
         'machine_notes':{
             'iLocal_15':'本机是结果/异常状态：2/3/4 只通过 func_100(84,0,…) 写全局 beat 状态（结算/失败 UI），不改 iLocal_1026；主流程收尾由 M1 的 13/14 负责。',
             'iLocal_1174':'本组只负责生成 3 个门口背景 NPC 并让其游荡（L11491–11512）；不影响主事件步骤。',
         },
         'edge_conditions':{
             ('2','4'):'M13 打招呼子机（iLocal_1173）返回 true；func_228() 为真（L3359）。返回 false 时不写状态，下一帧继续跑 case 2（留在 2，不画边）',
             ('1','RETURN_TRUE'):'当前时间不在 21:00–05:00（白天 05:00–21:00），且 M13 进度≤1 → 女人逃跑并 return true，事件提前结束；func_223(128) 是时间窗判定',
             ('2','RETURN_TRUE'):'当前时间不在 21:00–05:00（白天 05:00–21:00），且 M13 进度≤1 → 女人逃跑并 return true，事件提前结束；func_223(128) 是时间窗判定',
         },
         'return_node':('事件返回（不是线程END）', ['1/2 号入边：女人先逃跑，事件提前结束', '14 号入边：清理完成，事件正常结束']),
         'increment_edges':{'iLocal_1173':{
             'L10462':('1','女人紧张反应播完'),
             'L10493':('2','玩家走近并打完招呼'),
             'L10627':('3','玩家回应后进入下一段'),
             'L10654':('3','玩家拒绝或超时'),
             'L10680':('4','台词播完进入收尾'),
             'L10684':('4','玩家已回来'),
         },
         'iLocal_1174':{
             'L11497':('1','生成第一个后进入下一段'),
             'L11503':('2','生成第二个后进入下一段'),
         }},
         },
}

# Per-machine gameplay copy is authored as small fragments under tools/copy_025/.
# Only keys not already present in CONFIG['025'] are filled from them.
_COPY_DIR = ROOT / 'tools' / 'copy_025'
if _COPY_DIR.is_dir():
    for _frag in sorted(_COPY_DIR.glob('*.json')):
        _ov = json.loads(_frag.read_text(encoding='utf-8'))
        for _k, _v in _ov.items():
            if isinstance(_v, dict):
                CONFIG['025'].setdefault(_k, {})
                for _kk, _vv in _v.items():
                    if isinstance(_vv, dict) and isinstance(CONFIG['025'][_k].get(_kk), dict):
                        for _k3, _v3 in _vv.items():
                            CONFIG['025'][_k][_kk].setdefault(_k3, _v3)
                    else:
                        CONFIG['025'][_k].setdefault(_kk, _vv)
            else:
                CONFIG['025'].setdefault(_k, _v)


def build(key):
    cfg = CONFIG[key]; ledger = Ledger.read(ROOT / cfg['source'])
    order = cfg['order'] + [v for v in ledger.variables if v not in cfg['order']]
    var_ids = {v:f'M{i+1}' for i,v in enumerate(order)}
    seed_path = ROOT / 'export/story' / f'state_graph_{key}.json'
    import importlib
    build_primary = importlib.import_module(f'rdr2_state_graph_{key}').build
    seed = build_primary()  # curated labels only; never reuse a contaminated legacy artifact
    seed_nodes = {n['id']:n for n in seed['nodes']}
    seed_labels = {(str(e.get('from')), str(e.get('to'))): e.get('label')
                   for e in seed.get('edges', []) if e.get('label')}
    primary = cfg['primary']
    curated_values = cfg.get('curated_values')
    machines = []; crosses = []; serial = 0; resolved = {}
    def edge(frm, to, source, kind, write_ids=None, expression=None):
        nonlocal serial
        serial += 1
        lab = seed_labels.get((str(frm), str(to)))
        if kind == 'initialization':
            lab = '系统设置初值'
        elif kind == 'return':
            lab = {'1': '白天靠近→逃跑', '2': '白天靠近→逃跑',
                   '14': '清理完成'}.get(str(frm)) or lab or '函数返回'
        elif str(frm) == 'EXT':
            lab = cfg.get('ext_labels', {}).get(var, {}).get(str(to)) or f'外部改为 {to}'
        else:
            lab = lab or '源码条件满足'
        cond = cfg.get('edge_conditions', {}).get((str(frm), str(to))) or (lab if lab not in ('源码条件满足', '系统设置初值') else (expression or '见 source 行的源码条件'))
        e = {'id':f'S{serial}', 'from':frm, 'to':to, 'source':source, 'kind':kind,
             'style':'write' if kind in ('initialization','external') else 'solid',
             'label': lab,
             'condition': cond}
        if write_ids is not None: e['write_ids'] = write_ids
        return e
    for var in order:
        switches = [s for s in ledger.switches if s['var'] == var]
        alias_switches = [s for s in ledger.alias_switches if s['var'] == var]
        cases = {}
        for s in switches + alias_switches:
            for c in s['cases']: cases.setdefault(c['value'], []).append(c['line'])
        writes = [w for w in ledger.writes if w['var'] == var]
        values = set(cases) | {w['to'] for w in writes}
        nodes = []
        for value in sorted(values, key=lambda x:(not x.lstrip('-').isdigit(), int(x) if x.lstrip('-').isdigit() else x)):
            old = seed_nodes.get(value) if var == primary and (curated_values is None or value in curated_values) else None
            cp = cfg.get('machine_copy', {}).get(var, {}).get(value)
            source = '/'.join((f'default L{ln}' if value=='default' else f'case {value} L{ln}') for ln in cases[value]) if value in cases else '/'.join(f'L{w["line"]}' for w in writes if w['to'] == value)
            n = {'id':value, 'source':source, 'kind':'state' if value in cases else 'external', 'terminal':False,
                 'title':old['title'] if old else (cp[0] if cp else f'{value} 系统检查此步骤（玩法待核）'),
                 'details':copy.deepcopy(old.get('details',[])) if old else (list(cp[1]) if cp else ['待核：本图仅提取源码条件与出口，不自动编造玩法后果']),
                 'case_lines':cases.get(value,[]), 'semantic_status':'curated_unreviewed' if (old or cp) else 'pending'}
            if value == 'default': n.update(title='默认分支（未匹配显式case）', kind='default', details=['这是默认分支，不是数值状态','动作/等待/终止必须另按源码核实，不据default推断'])
            if value == 'DYNAMIC':
                if cp:
                    n.update(title=cp[0], details=list(cp[1]))
                else:
                    n.update(title='动态目标（未推断值域）', details=['表达式写入；目标数值需运行时信息，不伪造0→1→2→3'])
            nodes.append(n)
        mid = var_ids[var]
        m = {'id':mid,'var':var,'name':var + '（源码switch写入组）','role':'outer' if mid=='M1' else 'helper',
             'parent':None,'entry':'0' if '0' in values else nodes[0]['id'], 'color':'#4d9fd0',
             'cases':'/'.join(c for c in cases if c!='default'), 'default_lines':cases.get('default',[]),'case_sites':[{ 'switch_line':s['line'],'function':s['function'],'cases':s['cases'], 'non_numeric_cases':s['non_numeric_cases']} for s in switches],
             'alias_case_sites':alias_switches, 'nodes':nodes,'edges':[],'contains':[]}
        if key=='025' and var=='iLocal_15':
            m['role']='monitor'
        m['semantic_class']='state_or_selector_unreviewed'
        init_w = next((w for w in writes if w['initialization']), None)
        if init_w:
            note = cfg.get('init_notes', {}).get(var) or f'{var} 从第 0 段开始'
            m['init_note'] = f'初值 {var} = {init_w["to"]}：{note}'
        if var in cfg.get('machine_notes', {}):
            m['machine_note'] = cfg['machine_notes'][var]
        if var in cfg.get('machine_names', {}):
            m['name'] = cfg['machine_names'][var]
        if var==primary: m['role']='inner'
        if key=='050' and var=='iLocal_659':
            m['role']='monitor'; m['name']='异常监视器轮询（源码）'
        if key=='023' and var=='sLocal_163.f_51.f_4':
            m['name']='位置变体选择器 / 配置写入账本'
            m['semantic_class']='mutable_configuration_selector'
        machines.append(m)
        for w in writes:
            evidence = '/'.join(f'L{ln}' for ln in [w['line']] + ([w['call_line']] if 'call_line' in w else []))
            ctx = [c for c in w['contexts'] if c['var'] in var_ids and c['var'] != var]
            # Own state context takes precedence even under a nested selector switch.
            if w['case'] is None and ctx and not w['initialization']:
                c = ctx[-1]
                e = edge({'machine':var_ids[c['var']],'node':c['case']},{'machine':mid,'node':w['to']},evidence,'write',[w['id']],w['text'])
                e['style']='write'
                if var in cfg.get('cross_labels', {}):
                    e['label'] = cfg['cross_labels'][var].get(str(w['to']), e['label'])
                crosses.append(e)
            else:
                frm = 'INIT' if w['initialization'] else w['case'] if w['case'] is not None else 'EXT'
                if frm != 'INIT' and frm not in {n['id'] for n in m['nodes']}:
                    m['nodes'].append({'id':frm,'title':'系统设置初值' if frm=='INIT' else '其他函数直接改变此步骤','kind':'external','source':f'L{w["line"]}','details':[],'terminal':False})
                inc = cfg.get('increment_edges', {}).get(var, {}).get(f'L{w["line"]}')
                to_id = inc[0] if (inc and w['to'] == 'DYNAMIC') else w['to']
                m['edges'].append(edge(frm,to_id,evidence,'initialization' if w['initialization'] else 'write',[w['id']],w['text']))
                if inc and w['to'] == 'DYNAMIC':
                    m['edges'][-1]['label'] = inc[1]
                    m['edges'][-1]['condition'] = inc[1]
                    resolved[str(w['line'])] = to_id
            e = crosses[-1] if w['case'] is None and ctx and not w['initialization'] else m['edges'][-1]
            e['source_case_status'] = w['source_case_status']
            e['target_status']=w.get('target_status','unknown')
            if w['to']=='DYNAMIC' and str(w['line']) not in resolved:
                e['label']='待核：表达式目标未作数值推导'
                e['condition'] += '；符号目标保留，不把入口case当作本语句时的当前值'
                if var in cfg.get('dynamic_labels', {}):
                    e['label'] = cfg['dynamic_labels'][var]
                    e['condition'] = '女人完成本段后自增，进入下一段'
                if var in cfg.get('dynamic_notes', {}):
                    e['label'], e['condition'] = cfg['dynamic_notes'][var]
            if not isinstance(e['from'],dict) and e['from'] in ('EXT','INIT'): e['style']='write'
            if w['source_case_status'] == 'reconstructed_missing_case':
                e['label'] = '待核：Jump后仅能确认目标'
                e['condition'] += '；源case仅词法归属，反编译Jump导致运行时来源缺损，不是已核行为边'
        # Every return-true in a case is an explicit function result, NOT thread END.
        for r in re.finditer(r'\breturn\s+true\s*;', ledger.code):
            ctx = [c for c in ledger.contexts(r.start()) if c['var']==var]
            if not ctx: continue
            if 'RETURN_TRUE' not in {n['id'] for n in m['nodes']}:
                rt_title, rt_details = cfg.get('return_node', ('子函数报告完成（不是线程END）', ['父机是否终止需看调用点清理路径']))
                m['nodes'].append({'id':'RETURN_TRUE','title':rt_title,'kind':'end','source':'','details':list(rt_details),'terminal':False})
            e=edge(ctx[-1]['case'],'RETURN_TRUE',f'L{ledger.line(r.start())}','return')
            e['source_case_status']=ledger.case_grade(r.start())
            if e['source_case_status']=='reconstructed_missing_case': e['label']='待核：Jump后返回完成'
            m['edges'].append(e)
        used_targets = {e['to'] for e in m['edges']}
        m['nodes'] = [n for n in m['nodes'] if n['id'] != 'DYNAMIC' or 'DYNAMIC' in used_targets]
    # Call/containment evidence is recovered from actual direct calls or inline nested switches.
    by_id = {m['id']:m for m in machines}
    for var in order:
        mid = var_ids[var]; m = by_id[mid]; sites=[]
        for sw in [s for s in ledger.switches if s['var']==var]:
            outer = [c for c in ledger.contexts(sw['start']) if c['var'] in var_ids and c['var'] != var]
            if outer: sites.append((outer[-1],sw['line'],'inline'))
            for call in ledger.calls:
                if call['function'] != sw['function']: continue
                ctx = [c for c in call['contexts'] if c['var'] in var_ids and c['var'] != var]
                if ctx: sites.append((ctx[-1],call['line'],'call'))
        unique = {(var_ids[c['var']],c['case']) for c,ln,k in sites}
        if len(unique)==1:
            parent, state = next(iter(unique)); m['parent']=parent; m['parent_state']=state
            by_id[parent]['contains'].append({'machine':mid,'at_state':state})
        for c,ln,k in sorted(sites,key=lambda x:x[1]):
            serial += 1
            pos = next(s['start'] for s in ledger.switches if s['var']==var and s['line']==ln) if k=='inline' else next(call['pos'] for call in ledger.calls if call['line']==ln and call['function'] in {s['function'] for s in ledger.switches if s['var']==var})
            grade=ledger.case_grade(pos)
            crosses.append({'id':f'C{serial}', 'source_case_status':grade,'from':{'machine':var_ids[c['var']],'node':c['case']},
                            'to':{'machine':mid,'node':m['entry']},'style':'call','kind':k,
                            'label':'待核：Jump后调用来源缺损' if grade=='reconstructed_missing_case' else '系统执行子步骤','condition':'调用不重置子机；图中 entry 只是入口标记；source_case_status区分词法归属与Jump缺损', 'source':f'L{ln}', 'callee':ledger.function(next(s['start'] for s in ledger.switches if s['var']==var))})
    # Make generic cross-machine edges readable from the authored target copy.
    for c in crosses:
        tgt = by_id.get(c['to']['machine'])
        if not tgt:
            continue
        if c.get('style') == 'call' and c.get('label') in ('系统执行子步骤',):
            nm = (tgt.get('name') or tgt['var']).split('：')[0].split('（')[0]
            c['label'] = ('调用 ' + nm)[:16]
        elif c.get('label') == '源码条件满足':
            node = next((n for n in tgt['nodes'] if n['id'] == c['to']['node']), None)
            if node:
                short = node['title'].split(' ', 1)[-1]
                c['label'] = ('改为 ' + short)[:16]
    # Generic in-machine writes get the same target-based reading.
    for m in machines:
        for e in m['edges']:
            if e.get('label') != '源码条件满足':
                continue
            node = next((n for n in m['nodes'] if n['id'] == e['to']), None)
            if node:
                short = node['title'].split(' ', 1)[-1]
                e['label'] = ('改为 ' + short)[:16]
    # 尾部自增的机器（switch 之后统一 iLocal_xxx++）补出状态链，
# 否则每个 case 都只连到 DYNAMIC，节点之间看起来没有边。
    for m in machines:
        rule = cfg.get('chain_rules', {}).get(m['var'])
        if not rule:
            continue
        ids = {str(n['id']) for n in m['nodes']}
        for i in range(int(rule.get('max', 0))):
            a, b = str(i), str(i + 1)
            if a in ids and b in ids:
                serial += 1
                m['edges'].append({'id': f'S{serial}', 'from': a, 'to': b, 'kind': 'chain',
                                   'style': 'solid', 'label': rule['label'], 'condition': rule['label'],
                                   'source': rule['source'], 'write_ids': []})
        # The tail-increment DYNAMIC node is source evidence, not a state; hide it
        # now that the chain carries the same information.
        for n in m['nodes']:
            if n['id'] == 'DYNAMIC':
                n['hidden'] = True
        for e in m['edges']:
            if e['to'] == 'DYNAMIC':
                e['hidden'] = True
    # Presentation priority only: a state may contain both an inner event and a monitor.
    # Keep the primary inner machine first for clients that select the first matching child.
    for m in machines:
        m['contains'].sort(key=lambda c:(by_id[c['machine']].get('role')!='inner',c['machine']))
    # Root is the outer stage; a case can have several independent root trees, so
    # allow an explicit CONFIG['root'] instead of assuming M1 or uniqueness.
    root_var = cfg.get('root')
    if root_var:
        root_m = next(m for m in machines if m['var'] == root_var)
        for m in machines:
            if m is not root_m and m.get('role') == 'outer':
                m['role'] = 'inner' if m['var'] == primary else 'helper'
        root_m['role'] = 'outer'
        root_id = root_m['id']
    else:
        roots = [m for m in machines if not m.get('parent') and m.get('contains')]
        root_id = roots[0]['id'] if len(roots) == 1 else 'M1'
        if len(roots) == 1:
            for m in machines:
                if m['id'] != root_id and m.get('role') == 'outer':
                    m['role'] = 'inner' if m['var'] == primary else 'helper'
            roots[0]['role'] = 'outer'
    # Wider gutters so orthogonal edge routes and their labels fit between nodes.
    # 4 columns keeps each frame narrower (better fit) while vertical gap 85px gives
    # the router a real channel instead of the old 30px squeeze.
    COLS, X0, XSTEP, Y0, YSTEP, NW, NH = 4, 110, 560, 80, 250, 460, 165
    frame_w = X0 + (COLS - 1) * XSTEP + NW + 110
    layout = {'canvas': {'w': frame_w + 120, 'h': 0}, 'frames': {}, 'nodes': {}}
    y = 110
    for m in machines:
        rows = (len(m['nodes']) + COLS - 1) // COLS
        height = Y0 + (rows - 1) * YSTEP + NH + 50
        layout['frames'][m['id']] = {'x': 60, 'y': y, 'w': frame_w, 'h': height}
        layout['nodes'][m['id']] = {
            n['id']: [X0 + (i % COLS) * XSTEP, y + Y0 + (i // COLS) * YSTEP, NW, NH]
            for i, n in enumerate(m['nodes'])
        }
        y += height + 40
    layout['canvas']['h']=y
    data = {'schema':'rdr2-state-graph-multism/v1','meta':{'event':cfg['beat'],'no':int(key),'cn':cfg['cn'],
             'title':cfg['cn']+' · 事件局部状态/选择器写入账本（语义及间接方向待核）','root_machine':root_id,'source_file':cfg['source'],
             'source_sha256':ledger.sha256,'counts':{'machines':len(machines),'nodes':sum(len(m['nodes']) for m in machines),
             'edges':sum(len(m['edges']) for m in machines),'cross_edges':len(crosses),'writes':len(ledger.writes),'monitors':sum(m['role']=='monitor' for m in machines)},
             'resolved_increments':resolved,
             'notes':['INIT为声明初值；EXT为其他函数直接写入；跨机写入只出现一次。',
                      '所有表达式/++/--均保留；DYNAMIC不假设当前值。RETURN_TRUE不是线程END。',
                      '新增玩法名待核；源码选择器/参数字段switch见source_ledger，不宣称全部语义已核。']},
            'machines':machines,'cross_edges':crosses,'layout':layout,'source_ledger':ledger.snapshot()}
    errs = validate(data)+check_write_edges(data,ledger)
    if errs: raise ValueError('\n'.join(errs))
    return data

def main(key, argv=None):
    import argparse
    ap = argparse.ArgumentParser(description='生成全源码事件局部状态账本')
    ap.add_argument('--check',action='store_true'); args=ap.parse_args(argv)
    data=build(key)
    print('[check] PASS',key,json.dumps(data['meta']['counts']), 'source_sha256='+data['meta']['source_sha256'])
    if not args.check:
        out=ROOT/'export/story'/f'state_graph_{key}_multism.json'
        if not out.parent.is_dir(): raise ValueError('output directory must already exist')
        out.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8'); print('[json]',out)
    return 0
