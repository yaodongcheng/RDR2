#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""State source gate regression: fixed lexical oracle + real 050/023 mutations.

No source/graph files are mutated on disk. A negative only passes if the named
fault triggers its specific diagnostic, not merely an unrelated failure.
"""
import copy
import re
import sys
from collections import Counter
from rdr2_state_graph_source import Ledger
from rdr2_state_graph_build import build, CONFIG, ROOT
import rdr2_state_graph_multism as multism_renderer
import xml.etree.ElementTree as ET
from _check_state_graph_source import check_multism_data, validate_terminal_edge, check_known_semantic_regressions
import json

POSITIVE = 0
NEGATIVE = 0

def positive(label, truth):
    global POSITIVE
    if not truth: raise AssertionError(label)
    POSITIVE += 1; print('PASS',label)

def negative(label, data, ledger, mutate, needle):
    global NEGATIVE
    broken = copy.deepcopy(data); mutate(broken)
    errors = check_multism_data(broken,ledger)
    if not any(needle in e for e in errors):
        raise AssertionError(f'{label}: diagnostic {needle!r} absent: {errors}')
    NEGATIVE += 1; print('CAUGHT',label, '=>',next(e for e in errors if needle in e))

def main():
    global NEGATIVE
    # Independent oracle; comments/strings contain fake switches, braces/writes.
    code = '''int iLocal_1 = 0;
int iLocal_2 = 0;
void func_1() {
 // switch(iLocal_99) { iLocal_1 = 999; }
 char *s = "} case 77: iLocal_1 = 777;";
 switch(iLocal_1) {
 case 0:
   switch(iLocal_2) { case 7: iLocal_1 = 3; break; }
   ++iLocal_1; iLocal_1--; iLocal_1 += 2;
   break;
 case 1: case 2: iLocal_1 = (1 + iLocal_1); break;
 default: iLocal_1 = func_9(); break;
 }
 switch(iLocal_1) { case 4: iLocal_1 = 5; }
 switch(sLocal_3.f_1) { case 0: sLocal_3.f_1 = 1; }
 switch(*uParam0) { case 0: (*uParam0); }
}
'''
    l = Ledger(code)
    positive('lexical fake switches excluded',len(l.switches)==5)
    positive('same-variable multiple switches',sum(s['var']=='iLocal_1' for s in l.switches)==2)
    ws = l.scan('iLocal_1')
    positive('all writes incl init,prefix,postfix,compound,expression',len(ws)==8)
    positive('independent source-case oracle',[(w['case'],w['to']) for w in ws]==[(None,'0'),('0','3'),('0','DYNAMIC'),('0','DYNAMIC'),('0','DYNAMIC'),('2','DYNAMIC'),('default','DYNAMIC'),('4','5')])
    positive('multiple writes on one line retained',len([w for w in ws if w['line']==9])==3)
    positive('struct field promoted and covered','sLocal_3.f_1' in l.variables and l.scan('sLocal_3.f_1')[0]['to']=='1')
    positive('numeric comments not misread',all(w['to'] not in ('999','777') for w in ws))
    symbolic_labels=Ledger('void func_1(){switch(iParam0){case joaat("FOG"):break;case FOO::MODE:break;case (1 << 2):break;default:char *s="case joaat(FAKE):"; /* case joaat("FAKE2"): */ }}')
    labels=symbolic_labels.switch_inventory[0]['non_numeric_cases']
    positive('non-numeric label original expression oracle',[c['source_label_expression'] for c in labels]==['joaat("FOG")','FOO::MODE','(1 << 2)'])
    positive('non-numeric case never falsely numericized',all(c['numeric_value'] is None for c in labels))
    positive('strings and comments cannot fabricate symbolic case',len(labels)==3 and all('FAKE' not in c['source_label_expression'] for c in labels))
    arithmetic_cases={
        'stacked labels':'void func_1(){switch(iLocal_1){case 1:case 2:++iLocal_1;}}',
        'fallthrough after assignment':'void func_1(){switch(iLocal_1){case 0:iLocal_1=3;case 1:++iLocal_1;}}',
        'pointer helper changes value':'void func_2(var uParam0){*uParam0=4;} void __SCRIPT(){switch(iLocal_1){case 0:func_2(&iLocal_1);++iLocal_1;}}',
        'native potential out':'void __SCRIPT(){switch(iLocal_1){case 0:FOO::GET_STATE(&iLocal_1);++iLocal_1;}}',
        'noarg global writer':'void func_2(){iLocal_1=4;} void __SCRIPT(){switch(iLocal_1){case 0:func_2();++iLocal_1;}}'}
    for label,code in arithmetic_cases.items():
        a=Ledger(code)
        positive('non-literal never guessed: '+label,all(w['to']=='DYNAMIC' for w in a.writes if w['op']=='++'))
    helper_code = '''int iLocal_4=0;
void func_2(var uParam0) { *uParam0 = 4; }
void func_3(var uParam0) { uParam0->f_1 = 9; }
void __SCRIPT() {
 switch(iLocal_4) { case 0: func_2(&iLocal_4); }
 switch(sLocal_3.f_1) { case 0: func_3(&sLocal_3); }
 if (true && iLocal_4 == 0) {}
}
'''
    h = Ledger(helper_code)
    aliases=[w for w in h.writes if 'call_line' in w]
    positive('helper pointer write independently bound',any(w['var']=='iLocal_4' and w['line']==2 and w['call_line']==5 and w['to']=='4' for w in aliases))
    positive('struct root alias reaches switched field',any(w['var']=='sLocal_3.f_1' and w['line']==3 and w['call_line']==6 and w['to']=='9' for w in aliases))
    positive('logical && is not pointer escape',all(e['line']!=7 for e in h.escapes))
    noarg=Ledger('int iLocal_2=0; void func_2(){switch(iLocal_2){case 0:break;}} void __SCRIPT(){switch(iLocal_1){case 0:func_2();func_2();}}')
    positive('ordinary global-switch calls do not forge alias case sites',not noarg.alias_switches)
    vectors=Ledger('int iLocal_4=0; void func_2(Vector3 vParam0,var uParam3){*uParam3=4;} void __SCRIPT(){switch(iLocal_4){case 0:func_2(0.0f,0.0f,0.0f,&iLocal_4);}}')
    positive('flattened Vector3 does not shift helper out binding',any(w.get('alias')=='*uParam3' and w['to']=='4' for w in vectors.writes))
    natives=Ledger('void __SCRIPT(){switch(iLocal_4){case 0:FOO::GET_STATE(&iLocal_4);Stack.Invoke(&iLocal_4);} switch(sLocal_3.f_1){case 0:FOO::SETUP(&sLocal_3);}}')
    positive('native scalar out direction explicitly unknown',any(e['var']=='iLocal_4' and e['status']=='unresolved_native_out' for e in natives.escapes))
    positive('native struct-root out includes switched descendant',any(e['var']=='sLocal_3.f_1' and e['status']=='unresolved_native_out' for e in natives.escapes))
    positive('indirect Stack.Invoke out direction explicitly unknown',any(e['status']=='unresolved_indirect_out' for e in natives.escapes))
    types=Ledger('struct<18> func_7(){ switch(iLocal_1){ case 0: iLocal_1=1; }}\nchar* func_8(){ return 0; }\nint *func_9(){ return 0; }')
    positive('struct and pointer return scopes recognized',len(types.functions)==3 and types.writes[0]['function']=='func_7' and not types.writes[0]['initialization'])
    aggregate=Ledger('struct<4> sLocal_8 = {1,2,7,4}; void func_1(){ switch(sLocal_8.f_1.f_1){case 0:break;} }')
    positive('flat aggregate nested field initial slot oracle',aggregate.writes[0]['aggregate_slot']==2 and aggregate.writes[0]['to']=='7')
    malformed=Ledger('struct<4> sLocal_8 = {1,2}; void func_1(){ switch(sLocal_8.f_1){case 0:break;} }')
    positive('aggregate layout not guessed when cardinality differs',not malformed.writes)
    j=Ledger('void func_1(){ switch(iLocal_1){ case 0: Jump @999; iLocal_1 = 2; }}')
    positive('decompiler Jump ownership not promoted to proof',j.writes[0]['source_case_status']=='reconstructed_missing_case')
    for key in ('050','023'):
        cfg=CONFIG[key]; ledger=Ledger.read(ROOT/cfg['source']); data=build(key)
        positive(key+' unmutated gate',not check_multism_data(data,ledger))
        svg=multism_renderer.render(data); ET.fromstring(svg)
        positive(key+' source graph SVG is well-formed',True)
        positive(key+' parent4 opens actual inner machine', 'data-node="4" data-open="M4"' in svg)
        positive(key+' parent0 opens actual resource helper',('data-node="0" data-open="M2"' if key=='050' else 'data-node="0" data-open="M5"') in svg)
        if key=='023': positive('023 unresolved ownership renders dotted', 'stroke-dasharray="3 5"' in svg)
        positive(key+' independent complete-switch count',len(ledger.switches)==(222 if key=='050' else 204))
        positive(key+' explicit initializer inclusion',any(w['initialization'] for w in ledger.writes))
        positive(key+' actual same-line unique ids',len({w['id'] for w in ledger.writes})==len(ledger.writes))
        if key=='050':
            from rdr2_state_graph_050 import build as single_build
        else:
            from rdr2_state_graph_023 import build as single_build
        semantic_graph=single_build()
        positive(key+' finite independently verified semantic facts',not check_known_semantic_regressions(semantic_graph,key))
        defaults=[n for m in data['machines'] for n in m['nodes'] if n['id']=='default']
        positive(key+' default is branch not invented case',all(n['kind']=='default' and 'case default' not in n['source'] for n in defaults))
        if defaults:
            def default_node(d): return next(n for m in d['machines'] for n in m['nodes'] if n['id']=='default')
            negative(key+' false numeric state default',data,ledger,lambda d:default_node(d).update(kind='state'),'default is branch, not numeric state')
        corruptions = [('0','伤者骑在马上，等待玩家接近'),('12','玩家扶起伤者'),('15','玩家10 秒限时'),('8','医生说完话 2 秒'),('18','伤者不能再被扛')] if key=='050' else [('0','女人拦下玩家求助'),('1','玩家跟她上楼'),('4','她求玩家处理尸体')]
        for nid,text in corruptions:
            bad=copy.deepcopy(semantic_graph); n=next(n for n in bad['nodes'] if n['id']==nid); n['title']=text
            errs=check_known_semantic_regressions(bad,key)
            if not any('node '+nid in err for err in errs): raise AssertionError('semantic mutant not caught '+nid)
            NEGATIVE+=1; print('CAUGHT',key+' legacy gameplay mutant node '+nid)
        if key=='050':
            bad=copy.deepcopy(semantic_graph); next(e for e in bad['edges'] if 'L8062' in e.get('source',''))['label']='伤者被连续遮挡25秒'
            if not any('occlusion' in err for err in check_known_semantic_regressions(bad,key)): raise AssertionError('occlusion mutant not caught')
            NEGATIVE+=1; print('CAUGHT 050 continuous occlusion false causal claim')
        def first(d): return next((m,e) for m in d['machines'] for e in m['edges'] if e.get('kind')=='write')
        negative(key+' delete valid write',data,ledger,lambda d:first(d)[0]['edges'].remove(first(d)[1]),'covered 0 times')
        negative(key+' duplicate valid write',data,ledger,lambda d:first(d)[0]['edges'].append(copy.deepcopy(first(d)[1])),'covered 2 times')
        negative(key+' wrong numeric destination',data,ledger,lambda d:first(d)[1].update(to='999'),'write source/target mismatch')
        def invented_node(d):
            m=d['machines'][0]; m['nodes'].append({'id':'999','kind':'external','title':'虚构目标','source':'L1','case_lines':[]})
            d['layout']['nodes'][m['id']]['999']=[1,1,1,1]; d['meta']['counts']['nodes']+=1
        negative(key+' invented target hidden by updated counts/layout',data,ledger,invented_node,'source node-set mismatch')
        negative(key+' wrong source case',data,ledger,lambda d:first(d)[1].update(**{'from':'999'}),'write source/target mismatch')
        negative(key+' valid write id but wrong source line',data,ledger,lambda d:first(d)[1].update(source='L1'),'invalid evidence')
        negative(key+' extra unrelated source line',data,ledger,lambda d:first(d)[1].update(source=first(d)[1]['source']+'/L1'),'invalid evidence')
        negative(key+' fake thread END bypass',data,ledger,lambda d:first(d)[1].update(kind='terminal',to='END'),'unsupported/unproved edge kind')
        negative(key+' non-existent cross node',data,ledger,lambda d:d['cross_edges'][0]['to'].update(node='999'),'machine/node 无效')
        def cw(d): return next(e for e in d['cross_edges'] if e['style']=='write')
        negative(key+' cross write wrong source state',data,ledger,lambda d:cw(d)['from'].update(node='999'),'cross write source/target mismatch')
        negative(key+' source snapshot wrong version',data,ledger,lambda d:d['meta'].update(source_sha256='0'*64),'sha256 mismatch')
        negative(key+' fabricated string-literal case in inventory',data,ledger,lambda d:d['source_ledger']['switches'][0]['non_numeric_cases'].append({'line':1,'source_label_expression':'joaat("STRING_FAKE")','numeric_value':None}),'source ledger snapshot mismatch')
        negative(key+' forged counts',data,ledger,lambda d:d['meta']['counts'].update(writes=999),'count writes')
        def child(d): return next(m for m in d['machines'] if m.get('parent'))
        negative(key+' asymmetric parent contains',data,ledger,lambda d:child(d).update(parent_state='999'),'parent/contains mismatch')
        def first_case_node(d): return next(n for m in d['machines'] for n in m['nodes'] if n['id'].isdigit() and n.get('case_lines'))
        negative(key+' remove source case',data,ledger,lambda d:first_case_node(d).update(case_lines=[]),'case coverage/source mismatch')
        negative(key+' fake END terminal badge exemption',data,ledger,lambda d:d['machines'][0]['nodes'][0].update(id='END',terminal=True),'no source proof for terminal badge')
        def ret(d): return next((m,e) for m in d['machines'] for e in m['edges'] if e.get('kind')=='return')
        negative(key+' bad return evidence',data,ledger,lambda d:ret(d)[1].update(source='L1'),'invalid return evidence')
        negative(key+' omit completion return',data,ledger,lambda d:ret(d)[0]['edges'].remove(ret(d)[1]),'return coverage mismatch')
        def call(d): return next(e for e in d['cross_edges'] if e['style']=='call')
        negative(key+' wrong valid call source line',data,ledger,lambda d:call(d).update(source='L1'),'call/inline source context mismatch')
        def hide_call(d):
            d['cross_edges'].remove(call(d))
            for m in d['machines']:
                m['parent']=None; m.pop('parent_state',None); m['contains']=[]
            d['meta']['counts']['cross_edges']=len(d['cross_edges'])
        negative(key+' omit call and conceal containment/counts',data,ledger,hide_call,'complete source call/inline relation coverage mismatch')
        if key=='050':
            # L520 is in monitor case1, NOT case0; this was the original hidden bug.
            w=next(w for w in ledger.writes if w['var']=='iLocal_886' and w['line']==520)
            positive('050 L520 independent context oracle',any(c['var']=='iLocal_659' and c['case']=='1' for c in w['contexts']))
            fog=next(s for s in ledger.switch_inventory if s['function']=='func_589' and s['line']==21269)
            positive('050 real FOG hash-case preserved at source line',any(c['line']==21271 and c['source_label_expression']=='joaat("FOG")' for c in fog['non_numeric_cases']))
            def erase_fog(d):
                s=next(s for s in d['source_ledger']['switches'] if s['line']==21269)
                s['non_numeric_cases']=[]
            negative('050 actual hash-case inventory omission',data,ledger,erase_fog,'source ledger snapshot mismatch')
            positive('050 six formerly omitted FSMs promoted',set(('iLocal_888','iLocal_1002','iLocal_656','iLocal_666','iLocal_664','iLocal_657')).issubset(ledger.variables))
            single=json.loads((ROOT/'export/story/state_graph_050.json').read_text(encoding='utf-8'))
            end=next(e for e in single['edges'] if e['to']=='END')
            positive('050 independently checked full END path',not validate_terminal_edge(end,ledger,'iLocal_886') and set(re.findall(r'L(\d+)',end['source']))=={'3484','3493','3502','3507','611','614','856'})
            for label,source in [('END naked termination','L856'),('END returns plus terminate but no caller','L3484/L3493/L3502/L3507/L856')]:
                broken={**end,'source':source}
                positive('negative '+label,bool(validate_terminal_edge(broken,ledger,'iLocal_886')))
                NEGATIVE+=1
        else:
            positive('023 M2 both switch sites preserved',sum(s['var']=='iLocal_431' for s in ledger.switches)==2)
            positive('023 counter increment stays dynamic',next(w for w in ledger.writes if w['var']=='iLocal_820' and not w['initialization'])['to']=='DYNAMIC')
            positive('023 struct selector inventoried','sLocal_163.f_51.f_4' in ledger.variables)
            positive('023 helper field output source oracle',any(w['var']=='sLocal_163.f_51.f_4' and w['line']==1037 and w.get('call_line')==464 and w['to']=='0' for w in ledger.writes))
            positive('023 actual aggregate field init independent oracle',any(w['var']=='sLocal_163.f_51.f_4' and w['line']==52 and w.get('aggregate_slot')==55 and w['to']=='0' for w in ledger.writes))
            positive('023 polluted seed is not copied',next(m for m in data['machines'] if m['var']=='iLocal_647')['nodes'][0]['title']=='0 系统载入主行凶演出')
            def aliases_m(d): return next(m for m in d['machines'] if m.get('alias_case_sites'))
            negative('023 erase helper alias case sites',data,ledger,lambda d:aliases_m(d).update(alias_case_sites=[]),'helper alias case evidence mismatch')
            def ambiguous_edge(d): return next(e for m in d['machines'] for e in m['edges'] if e.get('source_case_status')=='reconstructed_missing_case')
            negative('023 false upgrade Jump source grade',data,ledger,lambda d:ambiguous_edge(d).update(source_case_status='lexical_case'),'source evidence grade mismatch')
    print(f'REGRESSION PASS positives={POSITIVE} negatives_caught={NEGATIVE}')
    return 0
if __name__=='__main__': sys.exit(main())
