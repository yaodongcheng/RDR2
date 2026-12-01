#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Refresh curated 050 single-graph source evidence (not gameplay annotations).

Keeps the approved long-variant diagram, but records all four case19 completion
returns plus caller cleanup and real thread termination. The multism generator
covers *all* variants independently. Input/output is the existing curated JSON.
"""
import argparse
import json
import re
import sys
from rdr2_state_graph_build import ROOT, CONFIG
from rdr2_state_graph_source import Ledger
import rdr2_state_graph as renderer

def build():
    path = ROOT / 'export/story/state_graph_050.json'
    data = json.loads(path.read_text(encoding='utf-8'))
    ledger = Ledger.read(ROOT / CONFIG['050']['source'])
    data['meta']['source_sha256'] = ledger.sha256
    for n in data['nodes']:
        if n['id']=='0':
            n['title']='0 系统设置伤者在马上的待机演出'
            n['details']=['开场布置已让伤者骑在马上（L1282）','本步骤设置待机演出后当帧进1（L2339–2347）']
        elif n['id']=='3':
            n['details']=['玩家走近查看仍在坐骑上的伤者','按角色预设分支：派发下马动作后进11，另一预设直接进19（L2431–2443）']
        elif n['id']=='11':
            n['title']='11 系统等待伤者下马或倒地'
            n['details']=['此时可能仍在坐骑上；不是已确认摔落','等待动画事件/倒地/不在马上且无任务（L2451）']
        elif n['id']=='12':
            n['title']='12 系统等待0.1秒过渡'
            n['details']=['这里只查0.1秒计时（L2488）','不是玩家扶起伤者的输入步骤']
        elif n['id']=='13':
            n['title']='13 玩家准备或尝试搬运伤者去诊所'
            n['details']=['未背起/携带/放下/走远都在此步','携带/靠近后才显示送医目标','不能假定全程正在扛伤者']
        elif n['id']=='15':
            n['title']='15 系统等待玩家把伤者放上椅子'
            n['details']=['医生每次提醒都会重置计时','失败需当前>10秒及医生条件等同时满足','此前两次提醒也须已经触发']
        elif n['id']=='9':
            n['title']='9 系统准备启动放上椅子的演出'
            n['details']=['列表已加载且前置条件满足才启动','演出开始同帧进入16，不等播完']
        elif n['id']=='16':
            n['title']='16 系统处理演出与恢复玩家操作'
            n['details']=['玩家离开或不在演出中才恢复操作','>97.5%独立进17并起6秒计时']
        elif n['id']=='8':
            n['title']='8 系统等待进入后2秒及医生无语音'
            n['details']=['进入8时重置计时（L2841）','超过2秒且医生当前无语音，再查列表是否加载（L2993–2995）']
        elif n['id']=='18':
            n['title']='18 系统放弃本次运送并处理放下'
            n['details']=['入口包含超时、偏离、相距45米、伤者无效等','不是只有不能搬运才进入；全部入口见写入全表']
        elif n['id']=='14':
            n['title']='14 系统等待 PBL_DIA_01 演出段加载'
            n['details']=['玩家可把伤者送进诊所；本步检查 PBL_DIA_01 演出段是否加载（L2731/L2736）','加载后切到该演出段并进15；这是动画场景播放列表，不是单独播一句语音对白','进入还要求医生动画事件/等待动作与玩家对伤者的搬运关系（L2734）']
        elif n['id']=='4':
            n['title']='4 系统按异常条件分流处理'
            n['details']=['按场景与医生任务等条件进入5或6','本步骤未启动一条医生翻脸支线']
        elif n['id']=='6':
            n['title']='6 系统请求医生骂话并派发逃离任务'
            n['details']=['请求医生骂话后立即派发导航/逃离任务（L3165–3180）','恢复道具物理并进19，不等语音说完（L3181–3185）']
        elif n['id']=='17':
            n['title']='17 系统切善后演出并处理道具'
            n['details']=['列表加载后设置善后演出','固定注射器、删除止血带','并请求椅子场景类型后进入19']
        elif n['id']=='19':
            n['title']='19 系统等待善后结束条件'
            n['details']=['前置判断仍可能禁止检查室内搜刮','不能把进入19理解为无条件可搜刮','结束条件满足才报告完成']
    data['meta']['title']='截肢男·长版源码图（含外部写入；玩法部分待核）'
    data['meta']['notes']=[note for note in data['meta'].get('notes',[]) if '已摔下等扛' not in note]
    labels={('11','12'):'伤者下马/倒地后启用可携带任务',
            ('15','9'):'玩家在椅子区域按放下且正携带伤者',
            ('9','16'):'放下到椅子的演出开始',
            ('16','17'):'演出进度超过97.5%',
            ('15','8'):'当前计时>10秒且前两次提醒及医生条件满足',
            ('8','19'):'进入已过2秒、医生无语音且列表已加载',
            ('4','5'):'待核：场景条件及尚未进入场景任务分支',
            ('4','6'):'场景任务分支或其他异常处理条件',
            ('6','19'):'系统已经安排医生逃离任务',
            ('17','19'):'善后演出列表已加载'}
    for e in data['edges']:
        if (e['from'],e['to']) in labels: e['label']=labels[(e['from'],e['to'])]
        if 'L8062' in e.get('source',''):
            e['label']='交互计时>25秒且伤者当帧被遮挡、无语音'
            e['condition_source']='L8052/L8056/L8058/L8060'
    for n in data['nodes']:
        if n['id']=='EXT':
            n['details']=['一组搬运状态/动作条件会重置计时（L8056–8058）','当前遮挡判定不证明连续遮挡25秒（L8060）','外部函数另有通缉/附近警察的条件，见全部写入表']
    returns = [ledger.line(r.start()) for r in re.finditer(r'\breturn\s+true\s*;',ledger.code)
               if any(c['var']=='iLocal_886' and c['case']=='19' for c in ledger.contexts(r.start()))]
    cleanup = next(f for f in ledger.functions if f['name']=='func_8')
    terminate = [ledger.line(t.start()) for t in re.finditer(r'\bSCRIPT::TERMINATE_THIS_THREAD\s*\(',ledger.code)
                 if cleanup['body'] < t.start() < cleanup['end']]
    primary_function = next(s['function'] for s in ledger.switches if s['var']=='iLocal_886')
    callers = [c for c in ledger.calls if c['function']==primary_function and any(x['var']=='iLocal_887' and x['case']=='4' for x in c['contexts'])]
    path_lines = []
    for call in callers:
        block = next((b for b in sorted(ledger.braces) if b > call['pos']), None)
        cleanup_calls = [c for c in ledger.calls if c['function']=='func_8' and block is not None and block < c['pos'] < ledger.braces[block]]
        if cleanup_calls: path_lines.extend([call['line']]+[c['line'] for c in cleanup_calls])
    if not returns or not terminate or not path_lines: raise ValueError('completion/cleanup proof missing')
    for e in data['edges']:
        if e['to']=='END':
            e['source']='/'.join(f'L{ln}' for ln in returns+path_lines+terminate)
    errors = renderer.validate(data)
    if errors: raise ValueError(errors)
    return data

def main():
    ap=argparse.ArgumentParser(); ap.add_argument('--check',action='store_true'); args=ap.parse_args()
    path=ROOT/'export/story/state_graph_050.json'
    original=json.loads(path.read_text(encoding='utf-8')) if path.is_file() else None
    data=build()
    if args.check:
        if original != data:
            print('[check] FAIL 050 single graph differs from disk; run without --check to refresh')
            return 1
        print('[check] PASS 050 curated single graph; source_sha256='+data['meta']['source_sha256'])
        return 0
    path.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8'); print('[json]',path)
    return 0
if __name__=='__main__': sys.exit(main())
