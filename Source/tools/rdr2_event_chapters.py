#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Rebuild authoritative 050/023 chapters, never the obsolete dossier templates.

Input: normalized UTF-8 source, in-memory rdr2_state_graph_build.build ledger,
existing yldb text/index and speech-call inventory. Output: two docs chapters and
existing D-drive chapter mirrors. No directories or shared graph artifacts made.
See docs/任务与剧情/RDR2_050_023_解析补缺_20261129.md.

--check is read-only and rejects drift in either copy (including legacy overwrite).
--publish is deliberately fail-closed while semantic/diagram debt remains. It does
NOT make direct execution of arbitrary external historical scripts impossible.
"""
from __future__ import annotations
import argparse
import bisect
import csv
import hashlib
import json
import os
import re
import struct
import sys
import threading
import time
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
ROOT = Path(os.environ.get('RDR2_ROOT') or r'D:/BrainMaker/大镖客2解包分析')
sys.path.insert(0, str(TOOLS))
from rdr2_state_graph_source import mask, pairs, pairs_lenient
from rdr2_state_graph_build import CONFIG, build

FORMAL = 'docs/任务与剧情/RDR2_{key}_解析.md'
MIRROR = '大镖客2随机事件分析/02_解析过程/生成源/ch_{key}.md'
# CONFIG also carries 025 for graph builds, but the 025 chapter is not authored yet;
# writing it through the 050/023 render branches would emit wrong prose.
CHAPTER_KEYS = ('050', '023')


def cell(value):
    return re.sub(r'\s+', ' ', str(value)).replace('|', '&#124;').strip()


def row(*values):
    return '| ' + ' | '.join(cell(v) for v in values) + ' |'


def table(lines, headings):
    lines.extend([row(*headings), row(*(['---'] * len(headings)))])


def endpoint(value, mid=None):
    return value['machine'] + '.' + value['node'] if isinstance(value, dict) else mid + '.' + value


def all_edges(graph):
    return [(m['id'], e) for m in graph['machines'] for e in m['edges']] + [('CROSS', e) for e in graph['cross_edges']]


def contains_text(items):
    """Canonical order only: preserve every item, including duplicates/extra fields."""
    ordered=sorted(items,key=lambda item:(int(item['machine'][1:]),str(item.get('at_state','')),json.dumps(item,sort_keys=True,ensure_ascii=False)))
    return json.dumps(ordered,ensure_ascii=False,sort_keys=True)


class SourceEvidence:
    """Light evidence view, not another state-machine extractor.

    build(key) already validates its complete write snapshot against its Ledger.
    Here current source bytes are freshly decoded/hashed and lexical predicates
    reread, while avoiding a third identical expensive Ledger extraction. This
    is not advertised as an independent semantic audit.
    """
    def __init__(self,text,writes):
        self.text=text; self.lines=text.splitlines(); self.code=mask(text)
        self.sha256=hashlib.sha256(text.encode('utf-8')).hexdigest()
        self.starts=[0]+[match.end() for match in re.finditer('\n',text)]
        self.parens=pairs(self.code,'(',')'); self.braces=pairs_lenient(self.code)[0]
        self.writes=list(writes)
    def line(self,pos):
        return bisect.bisect_right(self.starts,pos)


def guards(ledger):
    """Lexical enclosing ifs only; never assert helper meanings or path feasibility."""
    result = []
    for match in re.finditer(r'\bif\s*\(', ledger.code):
        op = ledger.code.find('(', match.start(), match.end())
        cp = ledger.parens[op]
        p = cp + 1
        while p < len(ledger.code) and ledger.code[p].isspace():
            p += 1
        end = ledger.braces.get(p, ledger.code.find(';', p))
        result.append((p, end, ledger.line(match.start()), ledger.text[op+1:cp]))
    return result


def evidence(edge, ledger, blocks):
    nums = [int(n) for n in re.findall(r'\bL(\d+)\b', edge.get('source', ''))]
    snippets = ['L%d `%s`' % (n, cell(ledger.lines[n-1])) for n in nums]
    active = [(ln, text) for start, end, ln, text in blocks if nums and start <= ledger.starts[nums[0]-1] < end]
    # indentation can put the line start before the enclosing body, use statement offset
    if edge.get('write_ids'):
        write = next((w for w in ledger.writes if w['id'] == edge['write_ids'][0]), None)
        if write:
            active = [(ln, text) for start, end, ln, text in blocks if start < write['offset'] < end]
    predicates = '; '.join('L%d `%s`' % (ln, cell(text)) for ln, text in active)
    prefix = '待核：Jump缺损；仅词法重建，运行时源步骤未恢复。' if edge.get('source_case_status') == 'reconstructed_missing_case' else '解析：源码词法证据，玩法条件仍待逐项核实。'
    aggregate = ''
    if edge.get('write_ids'):
        write = next((w for w in ledger.writes if w['id'] == edge['write_ids'][0]), None)
        if write and write.get('op') == 'aggregate_init':
            aggregate = ' 聚合初始化定位：容器%d槽中的slot%d（零基）；这不是字段独立声明/单独赋值语句。' % (write['aggregate_size'], write['aggregate_slot'])
    return prefix + aggregate + (' 包围条件 ' + predicates if predicates else ' 无包围if证据；分支/else/调用上下文需联读。') + '；实际语句 ' + '; '.join(snippets)


def current_speech_call(key, raw):
    """Recheck old CSV hints against actual wrapper argument positions per beat.

    Never take an inner func_30/192 literal or a voice override argument as actor.
    Masking preserves offsets and prevents commas inside strings/comments from
    becoming fake arguments. Non-call rows are isolated, not silently trusted.
    """
    code=mask(raw)
    match=re.match(r'^\s*(?:return\s+)?(func_\d+)\s*\(',code)
    positions={'050':{'func_31':2,'func_412':1},'023':{'func_193':2,'func_44':1}}[key]
    if not match or match[1] not in positions:
        return None
    start=match.end(); begin=start; depth=0; args=[]; closed=False
    for i in range(start,len(code)):
        char=code[i]
        if char==')' and depth==0:
            args.append(raw[begin:i].strip())
            closed=True
            break
        if char in '([{':
            depth+=1
        elif char in ')]}':
            depth-=1
        elif char==',' and depth==0:
            args.append(raw[begin:i].strip()); begin=i+1
    pos=positions[match[1]]
    if not closed or len(args)<=pos:
        return None
    return {'callee':match[1],'speaker':args[0],'expression':args[pos]}


def verified_yldb_offsets(data, key, text, candidates):
    """Jointly verify key->node->UTF8 bytes AND an existing dump offset.

    Layout follows tools/yldb_keys.py; dump offsets exclude the 16-byte RSC8
    header (tools/yldb_dump.py). Unlike dialogue_server.line_info, no text.find
    first-match shortcut can bind duplicate Chinese text to the wrong key.
    Unsupported layouts stay unverified, not repaired by guessing addresses.
    """
    if not data or data[:4]!=b'RSC8':
        return []
    try:
        packed=struct.pack('<I',int(key,16))
    except (ValueError,struct.error):
        return []
    candidate_map={int(off,16):off for off in candidates if re.fullmatch(r'[0-9A-Fa-f]{8}',off)}
    expected=text.encode('utf-8'); base=0x50000000; found=set(); at=0
    while True:
        at=data.find(packed,at)
        if at<0:
            break
        pos=at; at+=1
        if pos+16>len(data) or data[pos+4:pos+8]!=bytes(4) or data[pos+12:pos+16]!=bytes(4):
            continue
        node=struct.unpack_from('<I',data,pos+8)[0]-base
        if node<0 or node+0x2c>len(data):
            continue
        pointer,length=struct.unpack_from('<I',data,node+0x20)[0],struct.unpack_from('<I',data,node+0x28)[0]
        start=pointer-base+0x10
        if start<16 or length<=0 or start+length>len(data):
            continue
        if start-16 not in candidate_map or data[start:start+length].rstrip(b'\x00')!=expected:
            continue
        found.add(candidate_map[start-16])
    return sorted(found,key=lambda off:int(off,16))


def verified_yldb_text(data, key, text):
    """Verify raw-bank key/text without claiming an event binding or dump offset."""
    if not data or not text or data[:4]!=b'RSC8':
        return False
    encoded=text.encode('utf-8')
    candidates=[f'{match.start()-16:08x}' for match in re.finditer(re.escape(encoded),data) if match.start()>=16]
    return bool(verified_yldb_offsets(data,key,text,candidates))


def yldb_offset_regressions():
    data=bytearray(256); data[:4]=b'RSC8'; base=0x50000000
    text='同文'; encoded=text.encode('utf-8')+b'\x00'
    for entry,key,node,start in [(32,0x12345678,64,160),(48,0x87654321,112,192)]:
        struct.pack_into('<I',data,entry,key)
        struct.pack_into('<I',data,entry+8,base+node)
        struct.pack_into('<I',data,node+0x20,base+start-16)
        struct.pack_into('<I',data,node+0x28,len(encoded))
        data[start:start+len(encoded)]=encoded
    raw=bytes(data); candidates=['00000090','000000b0']; errors=[]
    if verified_yldb_offsets(raw,'12345678',text,candidates)!=['00000090']:
        errors.append('duplicate Chinese text bound to wrong first key offset')
    if verified_yldb_offsets(raw,'87654321',text,candidates)!=['000000b0']:
        errors.append('duplicate Chinese text bound to wrong second key offset')
    if verified_yldb_offsets(raw,'12345678',text,['000000b0']):
        errors.append('key accepted another text-identical row offset')
    if verified_yldb_offsets(raw,'12345678','其他文本',candidates):
        errors.append('key accepted mismatched UTF8 text')
    damaged=bytearray(raw); struct.pack_into('<I',damaged,40,0xFFFFFFFF)
    if verified_yldb_offsets(bytes(damaged),'12345678',text,candidates):
        errors.append('key accepted out-of-range node pointer')
    if verified_yldb_offsets(raw,'11111111',text,candidates):
        errors.append('missing key fabricated offset')
    if not verified_yldb_text(raw,'12345678',text) or not verified_yldb_text(raw,'87654321',text):
        errors.append('raw key/text check rejected valid duplicate-text keys')
    if verified_yldb_text(raw,'11111111',text) or verified_yldb_text(raw,'12345678','其他文本'):
        errors.append('raw key/text check accepted arbitrary text or missing key')
    return errors


def dialogue_data(root, key, source):
    """Use actual bank records; never derive subtitles from OCR or speech hashes."""
    banks = {'reir_rider.yldb'} if key == '050' else {
        s.lower() + '.yldb' for s in re.findall(r'"(\d{4}_[A-Za-z0-9_]+)"', source)
        if any(token in s.lower() for token in ('aggressive', 'avoid', 'rhd', 'blw'))}
    offsets = {}
    with (root/'export/story/dialogue_chinesesimp.txt').open(encoding='utf-8') as stream:
        for raw in stream:
            fields = raw.rstrip('\n').split('\t', 2)
            if len(fields) == 3 and fields[0].lower() in banks:
                offsets.setdefault((fields[0].lower(), fields[2]), []).append(fields[1])
    records = []
    bank_blobs={}; english_blobs={}; bank_info=[]
    for bank in sorted(banks):
        path=root/'raw/story/lang/chinesesimp'/bank
        try:
            bank_blobs[bank]=path.read_bytes()
            bank_info.append({'bank':bank,'sha256':hashlib.sha256(bank_blobs[bank]).hexdigest(),'status':'原始库字节可读；不是事件状态绑定'})
        except OSError as exc:
            bank_blobs[bank]=None
            bank_info.append({'bank':bank,'sha256':'待核：原始库不可读','status':type(exc).__name__+'；只保留文本候选，不猜地址'})
        english_blobs[bank]=None
        bank_info[-1]['en_sha256']='待核：英文原始库未找到'
        bank_info[-1]['en_source']='待核：无可读英文库'
        for folder in ('raw/story/lang_en/yldb','raw/story/lang/american','raw/story/lang_en_rel/out'):
            english_path=root/folder/bank
            try:
                english_blobs[bank]=english_path.read_bytes()
            except OSError:
                continue
            bank_info[-1]['en_sha256']=hashlib.sha256(english_blobs[bank]).hexdigest()
            bank_info[-1]['en_source']=folder+'/'+bank
            break
    with (root/'export/story/yldb_index.csv').open(encoding='utf-8-sig', newline='') as stream:
        for record in csv.DictReader(stream):
            if record['bank'].lower() in banks:
                record = dict(record)
                candidates=offsets.get((record['bank'].lower(),record['zh']),[])
                record['offsets'] = '/'.join(candidates) or '待核：文本转储未匹配，不造offset'
                checked=verified_yldb_offsets(bank_blobs.get(record['bank'].lower()),record['key'],record['zh'],candidates)
                record['key_offsets']='/'.join(checked) or '待核：未通过key→指针→原文→转储offset联合验证'
                record['offset_verified']=bool(checked)
                record['en_verified']=verified_yldb_text(english_blobs.get(record['bank'].lower()),record['key'],record['en'])
                records.append(record)
    calls = []
    with (root/'export/story/beat_speech_calls.csv').open(encoding='utf-8-sig', newline='') as stream:
        for record in csv.DictReader(stream):
            if record['beat'] == CONFIG[key]['beat']:
                calls.append(record)
    return sorted(banks), records, calls, bank_info


def check_dialogue(root=ROOT):
    errors=[]
    for key in CHAPTER_KEYS:
        source=(root/CONFIG[key]['source']).read_text(encoding='utf-8')
        banks,records,calls,info=dialogue_data(root,key,source)
        verified=[record for record in records if record['offset_verified']]
        print('DIALOGUE BANK LOCATOR',key,'banks='+str(len(banks)),'key_verified='+str(len(verified))+'/'+str(len(records)),'english_verified='+str(sum(record['en_verified'] for record in records))+'/'+str(len(records)))
        if not verified:
            errors.append(key+': no real-bank key/offset joint validation succeeded; layout/input remains unresolved')
        for record in verified[:3]:
            print('  VERIFIED',record['bank'],record['key'],record['key_offsets'])
        for bank in info:
            print('  BANK',bank['bank'],bank['sha256'],bank['status'])
    errors += yldb_offset_regressions()
    print('DIALOGUE BANK LOCATOR','FAIL' if errors else 'PASS','(library location only; event dialogue binding not accepted)',errors)
    return 1 if errors else 0


def source_extract(lines, ledger, start, end):
    lines += ['```c'] + ['L%d %s' % (i, ledger.lines[i-1]) for i in range(start, end+1)] + ['```', '']


CLAIM_ANCHORS = {
    '050': {
        2106: 'iVar0 = 1;', 2110: 'iVar0 = 2;',
        2115: 'func_164("IR", "LWL", sParam0, 1)',
        2117: 'func_164("IR", "FTH"', 2119: 'func_164("IR", "LWL", sParam0, iVar0)',
        2123: 'return "INVALID";', 7184: 'strcpy_s(&cVar0, 64, "RE_");',
        7191: 'strcat_s(&cVar0, 64, "_V");', 7199: 'strcat_s(&cVar0, 64, sParam2);',
        2126: 'char* sParam2', 16063: 'char* sParam1',
        2494: 'iLocal_886 = 13;', 2503: 'if (func_204(&uLocal_963) > 360.0f)',
        2512: 'if (fVar9 > 150.0f)', 2534: 'iLocal_886 = 18;',
        2639: 'if (!func_22(uLocal_860[0], 0, 1) || func_214(uLocal_860[0], 1, 1) > 45.0f)',
        2644: 'sLocal_423.f_44 = 1;', 2648: 'sLocal_423.f_45 = 0;',
        2933: 'func_16(&iLocal_654, 64);', 3061: 'func_55(uLocal_860[0], 1, 0);',
        3373: 'iLocal_989 = 1;', 3466: 'if (func_249(uLocal_860[0]))',
        3470: 'func_67(sLocal_423.f_3, 0, 3, 0, 0);', 3473: 'sLocal_423.f_44 = 1;',
        3477: 'if (func_33(&uLocal_942) > 5.0f)', 3499: 'if (fVar33 > 50.0f)',
        3511: 'return false;', 3796: 'UILOG::_UILOG_CLEAR_CACHED_OBJECTIVE();',
        3814: 'ENTITY::SET_ENTITY_HEALTH(iParam0, 0, 0);',
        7586: 'func_24(13, 0, 0, "RE_HONOR_HELPED_VICTIM"',
        8060: 'if ((func_33(&uLocal_903) > 25.0f && !AUDIO::IS_ANY_SPEECH_PLAYING(uLocal_860[0])) && ENTITY::IS_ENTITY_OCCLUDED(uLocal_860[0]))',
        10368: 'return ENTITY::_IS_ENTITY_FULLY_LOOTED(iParam0);',
        505: 'iLocal_659 = (1 + iLocal_659);', 575: 'iLocal_659++;', 607: 'iLocal_659 = 0;',
        889: 'STREAMING::REQUEST_CLIP_SET(sLocal_309);',
        893: 'TASK::_REQUEST_CARRIABLE_CONFIG(joaat("INJURED_CARRIABLE_HUMAN"));',
        910: 'iLocal_663 < 10', 943: 'PED::_REQUEST_META_PED_ASSET_BUNDLE(1160251923, 0);',
        4645: 'PED::_RESERVE_AMBIENT_PEDS(iVar0);',
        4660: '(func_295(30, 0) + func_295(30, 2)) >= 1',
        4662: 'iLocal_310 = 0;', 4666: 'iLocal_310 = 1;', 4671: 'iLocal_310 = 0;',
        725: 'func_55(uLocal_860[0], 1, 0);', 2347: 'iLocal_886 = 1;',
        3094: 'func_55(uLocal_860[0], 1, 0);', 3299: 'func_55(uLocal_860[0], 1, 0);',
        3321: 'func_55(uLocal_860[0], 1, 0);',
        20609: 'func_55(iVar0, func_689(&(uParam1->f_22)), 0);',
        2838: '"RE_HONOR_REFUSED_HELP"', 2840: 'iLocal_886 = 8;',
        8212: 'ENTITY::GET_ENTITY_SPEED(Global_35) <= 2.0f', 8223: 'iLocal_886 = 18;',
        16290: 'LAW::_0x0C392DB374655176(vParam0, fParam3, iVar1);',
        16569: '(7.5f + fParam0)', 22367: 'AUDIO::_IS_ANY_CONVERSATION_PLAYING(bParam0);',
        22398: 'fVar0 -= 20.0f;',
    },
    '023': {
        464: 'func_15(&sLocal_163, &iLocal_15, &(sLocal_163.f_51.f_4));',
        577: '"GENERIC_SHOCKED_HIGH"', 2012: 'char* sParam1', 7039: 'char* sParam2',
        7021: 'iVar0 = 1;', 7025: 'iVar0 = 2;',
        7030: 'func_366("DAS", "NBX"', 7032: 'func_366("DAS", "BLW", sParam0, iVar0)',
        7036: 'return "INVALID";', 13143: 'strcpy_s(&cVar0, 64, "RE_");',
        13150: 'strcat_s(&cVar0, 64, "_V");', 13158: 'strcat_s(&cVar0, 64, sParam2);',
        759: 'func_63(82, 3) == 0 && !func_64(0)', 761: 'iLocal_365 = 0;',
        765: 'iLocal_365 = 1;', 778: 'func_63(82, 1) == 0 && !func_64(0)',
        3414: 'Global_1347702[58 /*49*/].f_15',
        866: '"RE_HONOR_IGNORED_VICTIM"', 951: 'STREAMING::REQUEST_CLIP_SET(sLocal_405);',
        976: 'STREAMING::HAS_CLIP_SET_LOADED(sLocal_405)',
        3931: 'PED::_RESERVE_AMBIENT_PEDS(iVar0);', 1037: '*uParam2 = 0;',
        1069: '*uParam2 = 0;', 2129: 'iParam1 |= 1;',
        2955: 'func_207(1908880053, 0, 1065353216',
        3719: 'if (func_218() != -1)', 6182: '"RE_HONOR_WITNESSED_DEATH"',
        6186: '"RE_HONOR_IGNORED_VICTIM"', 6458: 'iLocal_431 = 3;',
        6475: 'iLocal_647 = 12;', 6509: 'iLocal_431 = 3;',
        6510: '"RE_HONOR_HELPED_STRANGER"', 6511: '"PLY_KEEP_IT"',
        6611: 'func_209(-2.0f, 1, 0, 0)', 6622: 'func_35(&uLocal_822) > 1.0f',
        6632: 'func_35(&uLocal_822) > 4.5f', 6642: 'func_35(&uLocal_822) > 3.0f',
        6652: 'func_35(&uLocal_822) > 6.0f', 6661: 'func_35(&uLocal_822) > 4.0f',
        6669: 'case 6:',
        6523: 'iLocal_647 = 14;', 6866: '"RE_HONOR_SAVED_VICTIM"',
        6868: 'func_362(uLocal_798[1], 4);', 7500: 'func_383(iVar0, bParam1, fParam2, iParam3, iVar1);',
        7735: 'return -5;', 7753: 'return 1;', 7759: 'return 10;',
        7830: 'Global_40.f_11095.f_35 += iVar5;',
        13100: 'DECORATOR::DECOR_SET_INT(iParam0, "honor_bank", MISC::ABSI(iVar0));',
        13556: 'MONEY::_MONEY_INCREMENT_CASH_BALANCE(iVar1, iParam4);',
    },
}


def claim_anchor_errors(key, text):
    """Fail closed if a prose fact's exact source anchor changes; not semantic proof."""
    source = text.splitlines()
    return [f'{key} L{ln}: factual anchor changed: {snippet}'
            for ln, snippet in CLAIM_ANCHORS[key].items()
            if ln > len(source) or snippet not in source[ln-1]]


def check_claims(root=ROOT):
    errors=yldb_offset_regressions()
    contains=[{'machine':'M2','at_state':'0'},{'machine':'M10','at_state':'3'}]
    if contains_text(contains)!=contains_text(list(reversed(contains))):
        errors.append('contains presentation depends on upstream set iteration')
    if contains_text(contains)==contains_text(contains+[contains[0]]):
        errors.append('contains canonicalization silently discarded a duplicate')
    for key in CHAPTER_KEYS:
        text=(root/CONFIG[key]['source']).read_text(encoding='utf-8')
        errors += claim_anchor_errors(key,text)
        if key=='023':
            speech=current_speech_call(key,text.splitlines()[576])
            if not speech or speech['speaker']!='uLocal_798[1]' or speech['expression']!='"GENERIC_SHOCKED_HIGH"':
                errors.append('023 L577: actual speech confused with voice override')
            speech=current_speech_call(key,text.splitlines()[6452])
            if not speech or speech['speaker']!='Global_35' or speech['expression']!='func_192("YOU_OK")':
                errors.append('023 L6453: inner key confused with speaker')
            if current_speech_call('050',text.splitlines()[6452]) is not None:
                errors.append('speech wrapper beat scope leaked')
        comma=current_speech_call('023','func_44(uLocal_798[1], "A,B", joaat("SPEECH_PARAMS_TEST"), 0, 1, 0, 0, 1);')
        if not comma or comma['expression']!='"A,B"':
            errors.append('speech string comma split into fake argument')
        if current_speech_call(key,'if (AUDIO::IS_ANY_SPEECH_PLAYING(Global_35))') is not None:
            errors.append('condition row falsely accepted as speech call')
        if current_speech_call('023','func_44(uLocal_798[1], "A,B", joaat("SPEECH_PARAMS_TEST"), 0, 1,') is not None:
            errors.append('incomplete multiline speech call falsely accepted')
        source=text.splitlines()
        line=next(iter(CLAIM_ANCHORS[key]))
        source[line-1]='/* altered factual anchor: negative test, memory only */'
        if not claim_anchor_errors(key,'\n'.join(source)):
            errors.append(key+': source fact drift negative test missed')
        print('SOURCE FACT ANCHORS',key,len(CLAIM_ANCHORS[key]),'negative drift checked',flush=True)
    print('SOURCE FACT ANCHORS', 'FAIL' if errors else 'PASS', errors)
    return 1 if errors else 0


def result_decisions(lines, key):
    lines += ['## 玩家交互与结果分类器：真实决策而非概念优先级', '',
              '本节逐条保留实际条件、实际记录与调用后果。相邻独立判断可在同帧先后执行；没有源码互斥链就不拼成DEAD>LOOTED>LEFT>TIMEOUT>HELPED。提前搜刮/杀死若实际写步骤，写入仍在边全表，不能借“结果分类器”过滤。', '',
              '荣誉调用表示尝试记账，不等于必已发放或屏幕必显示；通用函数可能提前返回，基础数值还受倍率/上限影响。完整总优先级不作无证据宣称。', '']
    table(lines, ['判定位置/组合', '真实条件', '实际记录 / 副作用', '后续后果与限制', '源码行 / 等级'])
    if key == '050':
        facts = [
            ('13中的弃置判定', '计时已启用且读数>360秒，或伤者距诊所>本次起点距诊所且伤者距本次起点>150m；两种原因独立记同一结果', '将弃置记号记为1；携带时先请求放下；携带状态不属6/5/4/8时才写18', '不是玩家距医生150m；送医路上对白推进有减20秒、最低0并刷新起点的补偿，不是固定不可变六分钟', 'L2501–2536 / L22393–22404；源码；补偿调用见L16657/16671/16685/16699/16713/16727/16741/16755'),
            ('13中的失效/走远分流', '伤者通用检查不通过，或玩家与伤者距离>45m；通用检查还包括非0/未死/未致命伤/未捆绑，不等于只判死亡', '写18；若已记相关进度且启动模式为1，或启动模式为0，则f_44=1；其他分支f_45=0；模式0也包含非0/2变体', 'f_44不是“成功”唯一标记，f_45清零也不能单凭字段命名等同完整结算语义', 'L2639–2649 / L1586–1593 / L5600–5629 / L9109–9115；源码'),
            ('外部弃置监测', '入口未被相关进度挡住、计时已启用且实体存在；计时>25秒、伤者当前未发声且当前被遮挡', '写18并停止该计时；按进度/已缓存启动模式条件写f_44=1或f_45=0', '携带等条件重置计时；可见本身不重置，不能解释为连续遮挡25秒', 'L8052–8079；源码'),
            ('18的系统强制处置', '本帧缓冲判定允许执行（计时是否启用/达到2秒、携带放下任务等分支）', '先作放下/脱离等处理；通过后对尚未死亡的伤者把生命写0，再写19；已死亡时生命函数不重复写', '设置生命0的真实实现见L3799–3815；不是“只是放下，伤者可继续无限等待”', 'L3010–3063 / L3799–3815；源码'),
            ('外部执法条件分流（不假译警察围住）', '已进入送医承诺、伤者通用检查通过、未记手术段；两种执法谓词组合为真且玩家速度<=2', '请求相关坐骑动作后，写18并启用缓冲计时', '20.0传入LAW原生查询再查集合非空；集合对象是否必为警察、20的空间语义尚未证，不写成警察在20米围住玩家或单一通缉等级判断', 'L8210–8224 / L16281–16296；源码条件/写入；LAW参数对象语义待核'),
            ('4中断演出后的伤者处置', '处于4的后一个分流，伤者通用检查通过、不在诊所演出、已倒地且不是由玩家携带', '结束伤者生命后写6（本分流其他不满足死亡条件仍写6）', '不能把状态6本身等同伤者死亡；死亡发生在这里的具体条件支路', 'L3080–3097 / L3799–3815；源码'),
            ('19中拒绝帮助后的独立死亡判断', '已记15、伤者通用检查通过且携带状态不是6也不是5', '对伤者执行结束生命函数', '发生在L3369通用失效清理与L3466搜刮检测之前；不是单纯播放悲伤对白', 'L3293–3301 / L3799–3815；源码'),
            ('19中特定角色预设的独立死亡判断', '角色预设等于-187303136、伤者通用检查通过且伤者倒地', '结束伤者生命，并停止玩家发声', '同样先于L3369/L3466；这里的倒地与携带/阶段15判据不同，不可合并去掉', 'L3315–3323 / L3799–3815；源码'),
            ('清理函数中的生命结束', '伤者通用检查通过、未记64，且不是“未记1又不在屏幕上”的删除分流', '结束伤者生命，随后移除网络管理并将实体标记不再需要；前一分流则直接DELETE_PED', '是否被释放不是生命仍然存活的证据；此清理分流与手术成功路径的条件不同', 'L717–728 / L3799–3815；源码'),
            ('通用人物创建器的条件性生命结束', '创建/复用的人物未死亡，且f_22被func_687检查命中', '设可倒地/倒地/尸体持久条件后，执行结束该人物生命的函数', '这里iVar0不是固定原名伤者，需追实际调用对象与f_22位；第二参只控制禁痛音，为假也不阻止生命写0', 'L20578–20614 / L3799–3815；源码动作；具体事件实体归属待核'),
            ('15中未及时放上椅子的分流', '本次计时>10秒、两个提醒已记、医生等待动作/动画事件满足且对白间隔闸门通过', '尝试RIDER_DIES语音、记15、首个该次分支尝试Refused Help类型2，写8并重置本次计时', '计时会被前面提醒重置，不能解释为抵达诊所起固定10秒；func199(-6)是会话/冷却判据，不是朝向角度；8还处理演出列表加载', 'L2777–2843 / L8678–8695 / L16563–16573 / L22365–22367；源码'),
            ('19中的搜刮完成（独立判断）', '未记本次搜刮结果且实体fully_looted为真', '可按另一个进度位写事件记录槽0/状态3；记8，f_44=1，启动5秒计时', '检查发生在通用失效清理之后，不构成DEAD与LOOTED的互斥总分类；不凭槽0编造Killed等名字', 'L3369–3383 / L3464–3475 / L10366–10368；源码'),
            ('19中的搜刮后5秒出口', '计时>5秒；特殊处理记号为1时还需另一完成记号；否则已缓存启动模式为1且玩家距诊所<50m时本分支不返回，其余分支返回true', '允许返回的路径恢复伤者影响通缉设置，然后报告子函数完成', '不是“搜完固定5秒立即线程END”；后续独立50m判断仍会执行，父机另决定清理', 'L3477–3495；源码；特殊记号完整玩法含义待核'),
            ('19中的走远/实体消失出口（独立判断）', '伤者实体存在且玩家与伤者相距>50m；或伤者实体不存在', '存在且走远时恢复影响通缉设置，返回true；不存在直接返回true', '仍不是玩家离医生50m；未满足上述出口最终返回false', 'L3496–3511；源码'),
            ('19中的通用失效清理', '伤者通用检查不通过且此前尚未处理该次失效', '记已处理，删除伤者/医生/诊所地图标记，清除缓存目标并重设交互', '该通用检查可因致命伤/捆绑等失败，不可一律命名死亡；清目标函数本身不是结果分类器', 'L3369–3383 / L3794–3797 / L5600–5629；源码'),
            ('帮助荣誉尝试', '玩家动画事件1519825423触发，且指定演出道具存在', '删演出道具，执行奖励函数，恢复地图/控制相关状态，尝试RE_HONOR_HELPED_VICTIM，类型13', '这是动画事件级触发，不是所有非死亡结果默认Helped；类型13不是直接现金13', 'L7571–7587；源码；完整奖励金额及全局荣誉抑制另待核'),
            ('清理时的事件记录', '已缓存启动模式为1、伤者与医生均未死、事件未被干预、已记64（进入手术段时设置）', '写事件记录槽3/状态3，并处理后续事件106及冷却，最后f_44=1', '这是特定条件的进度记录，不证明手术每帧已成功；与搜刮槽0记录可先后发生，不能伪互斥', 'L796–814 / L2933 / L4396–4417；源码'),
            ('通用冷却', 'f_48为真且f_45为假', '请求冷却入口，时间输入2落在小时位；入口还可因已有状态与末尾真参数提前返回，不保证每次改写', 'f_44不出现在此谓词；因此不能只用f_44==1当“已成功”的统一分类器', 'L4340–4347 / L4447–4455；源码；冷却完整调用效果待核'),
        ]
    else:
        facts = [
            ('已看见但仍停在3时清理', '已看见记号为1且主步骤仍为3', '尝试Ignored Victim，类型2', '未泛化为“玩家一离开必扣荣誉”；其他阶段不由这一条件覆盖', 'L862–868 / L2326–2331；源码'),
            ('行凶动画事件后的二选一', '尚未记录该行凶事件、被害者通过非0/未死/未致命伤/未捆绑检查，且动画事件191330232触发', '先记事件已处理；玩家到凶手或被害者任一有清晰视线则尝试Witnessed Death，否则尝试Ignored Victim；类型均2', '这是局部if/else；与后续独立Saved/KeepIt等判断不是全事件统一互斥链', 'L6171–6187 / L2127–2134 / L6089–6118；源码'),
            ('Saved Victim：保护被害者的局部记账', '未记已救助、未记行凶事件，且被害者通过非0/未死/未致命伤/未捆绑检查', '尝试Saved Victim（类型13），随后记已救助；被害者存在时honor_bank写入类型4基础值的绝对值20', '荣誉函数即使提前返回，后面的已救助/honor_bank仍按函数语句继续执行；不能把标记存在当必已到账', 'L6862–6869 / L13093–13101 / L7738–7739；源码；调用点L2386为普通路径，L2796/L2877在Jump缺损段，运行时来源待核'),
            ('被害者交互编号0且交互步骤2', '交互处理返回0，且交互步骤为2', '交互步骤写3；将交接场景对齐被害者、绑定玩家，重设交互；只有取到玩家演出位置才写主步骤12并说PLY_THANKS', '不是按下接受必已经拿到现金；场景位置查询失败时本处不写12；编号0的玩家按钮文案动态变化另待核', 'L6437–6479；源码'),
            ('被害者交互编号1且交互步骤2', '交互处理返回1，且交互步骤为2', '交互步骤写3；尝试Helped Stranger（类型10）；说PLY_KEEP_IT；给被害者远离威胁坐标后漫游任务；主步骤写14', 'PLY_KEEP_IT仅作拒收解读的标签线索，未绑定文本时不写具体字幕；这是本事件交接选择，不是另一事件的楼上尸体报酬', 'L6508–6534；源码；输入号至实际提示仍须追动态交互层'),
            ('交接演出内的现金函数链', 'ObjectExchange检查通过且交接道具存在（此段在Jump缺损区域）', '删除道具并调现金奖励入口；金额来自配置查询，正金额才交给增加现金余额的native', '只确认此段源码含现金路径；Jump缺损未恢复前不保证由12实际可达，不给虚构金额；P129处理楼上尸体报酬不属于本事件，此现金须按本章源码独立核查', 'L2950–2955 / L7485–7501 / L13521–13558；待核：Jump缺损、运行时路径重建未完成'),
            ('荣誉函数前置闸门与基础量', '通用模式检查不为-1则提前返回；全局抑制掩码命中也提前返回', '类型2基础-5，类型10基础+1，类型13基础+10；以本事件倍率1进入后续荣誉累计，后续还可能有1.5倍率及上下限裁剪', '这些是基础内部数值，不是UI档位、美元或不受上限的最终到账；独立剧情标签不能绕过通用闸门', 'L3719–3731 / L7734–7735 / L7752–7759 / L7807–7832；源码'),
        ]
    for fact in facts:
        lines.append(row(*fact))
    lines += ['', '### 决策与结果的阅读边界', '',
              '上表按真实判定点列事实，不把表的排列当执行优先级。f_44、f_45等名字只在依据/决策表使用；同一记录可由多种原因写入，不能拿一个字段代替玩法结论。金额、输入号、缺损路径及通用全局抑制等未核项继续列入未决，不用结构PASS覆盖。', '']


def render(key, root=ROOT):
    # build() reads only; do not serialize/rebuild shared state products here.
    print('[chapter phase]',key,'read in-memory state ledger',flush=True)
    graph = build(key)
    print('[chapter phase]',key,'ledger built',graph['meta']['counts'],flush=True)
    ledger = SourceEvidence((root/CONFIG[key]['source']).read_text(encoding='utf-8'),graph['source_ledger']['writes'])
    if graph['meta']['source_sha256'] != ledger.sha256:
        raise ValueError('source/build root mismatch')
    anchor_bad = claim_anchor_errors(key,ledger.text)
    if anchor_bad:
        raise ValueError('\n'.join(anchor_bad))
    blocks = guards(ledger)
    edges = all_edges(graph)
    counts = graph['meta']['counts']
    lines = [f'# RDR2 {key} · {CONFIG[key]["cn"]} · 源码解析草稿', '',
             '> **草稿 / 未验收**：逐边结构可对账不等于语义已核。图形几何、冷读、全量玩法解释、对白绑定及独立监督尚未PASS；禁止收入成品。', '',
             '## 口径卡', '']
    table(lines, ['项', '口径'])
    lines += [row('事件', CONFIG[key]['cn'] + ' / ' + CONFIG[key]['beat'] + '.c'),
              row('版本/真源', '1491.50；' + CONFIG[key]['source']),
              row('源SHA256', ledger.sha256 + '（Path.read_text UTF-8通用换行后重新编码；与Ledger一致，不是磁盘CRLF字节哈希）'),
              row('源码行数', len(ledger.lines)),
              row('局部选择器与状态变量覆盖', '、'.join(m['var'] for m in graph['machines'])),
              row('本轮账本', f'{counts["machines"]}个读写账本分组（简称“机”，不保证都是时序FSM）；{counts["nodes"]}节点（含初值/外部/返回/默认分支，不等于case数）；{counts["edges"]}机内记录；{counts["cross_edges"]}跨机记录；{counts["writes"]}写入点'),
              row('边口径', '每个写入ID独占一行，初始化、重复同向写入、helper实际写入+调用点均保留；return true单列，不能冒充线程END；跨机call不是状态迁移'),
              row('来源/语义', '解析=词法抽取并回源；Jump后来源仅重建待核；本章不把旧自动seed当人工语义核验；账本分组含生命周期、轮询、交互/对白进度及选择器映射，不全是时间推进'),
              row('023位置选择器特别限定' if key=='023' else '账本分组限定', 'M8=sLocal_163.f_51.f_4：位置索引归一化0..7映射自身、8映射0；同字段经helper读写，非等待玩家经历的时间阶段FSM；L464/L1031–1071' if key=='023' else '10个分组是源码读写结构库存，时序推进、轮询和对白/交互子步骤仍须逐组证明，数量不是全语义覆盖证书'),
              row('未覆盖/限制', graph['source_ledger']['coverage']), '',
              '## 全机索引：定义 / case / 外部目标 / 写入者 / 父子', '']
    table(lines, ['机', '状态变量/定义行', '数值case / 默认分支（非数值case）', '外部目标/初值', '写入者', '父子/进入/退出'])
    for m in graph['machines']:
        declaration = next((i for i, text in enumerate(ledger.lines, 1) if re.search(r'\b'+re.escape(m['var'].split('.')[0])+r'\b', text)), None)
        writes = [w for w in ledger.writes if w['var'] == m['var']]
        case_ids = [n['id'] for n in m['nodes'] if n.get('case_lines')]
        externals = [n['id'] for n in m['nodes'] if not n.get('case_lines')]
        writers = sorted({w['function'] + ' L' + str(w['line']) + ('/调用L'+str(w['call_line']) if 'call_line' in w else '') for w in writes})
        lines.append(row(m['id'], m['var'] + f' L{declaration}' + ('（容器声明；字段初值定位见初始化边的聚合槽证据）' if '.' in m['var'] else ''), '/'.join(v if v!='default' else 'default（默认分支）' for v in case_ids), '/'.join(externals) or '无', '; '.join(writers) or '无写入',
                         'parent=' + str(m.get('parent')) + '.' + str(m.get('parent_state', '')) + '; contains=' + contains_text(m.get('contains', [])) + '；进入不自动重置；退出见边全表RETURN_TRUE'))
    lines += ['', '## 各机状态表', '', '全部出口包含机内边及跨机调用/写入；调用是控制关系，不保证把子机重置到入口。无出边仅表示账本无写入，不证明终止/孤立。', '']
    for m in graph['machines']:
        lines += [f'### {m["id"]} · {m["var"]} 状态表', '']
        table(lines, ['状态', '在等什么', '作用（证据等级）', '全部出口', '来源'])
        for node in m['nodes']:
            ep = m['id']+'.'+node['id']
            outgoing = [endpoint(e['to'], mid) + '('+e['id']+('，控制调用' if e.get('style') == 'call' else '')+')' for mid, e in edges if endpoint(e['from'], mid) == ep]
            if m['var']==('iLocal_887' if key=='050' else 'iLocal_648') and node.get('case_lines'):
                if node['id']=='0':
                    wait='源码：等待资源准备子步骤报告完成；动作片段、人物/搬运等具体门见该资源子机，不是等玩家按键；其余准备助手仍待核'
                    meaning='源码：子步骤报告完成才把外层推进到1；没有在本处直接启动主行凶/送医演出'
                elif node['id']=='1':
                    wait='源码：等待地点/启动复合检查通过；检查未通过且已报启动失败时走清理；复合判据的完整玩法意义待核'
                    meaning='源码：通过后处理变体/位置索引等准备再进3；'+('按变体选择main或disarm演出资源（只选路径，不等于已播放）；L457–467/L1017–1028' if key=='023' else '部分变体另记事件进度；L415–427')
                elif node['id']=='3':
                    wait='源码：等待角色准备子步骤报告完成；两角色/实体准备失败会继续报告未完成；创建器内部细节仍待核'
                    meaning=('源码：建立角色演出绑定与两套交互、导航阻挡及视线跟踪点后进4；主演出要等内层0再启动；L475–509/L1244–1261' if key=='023' else '源码：执行后续设置助手，已缓存启动模式为1时另执行专用设置，打开声纳提示后进4；L431–442；设置助手全部副作用仍待核')
                else:
                    wait='源码：按活跃更新轮次持续执行主玩法/监测，等待其完成报告或通用清理判据；更新间隔与通用判据完整语义仍待核'
                    meaning=('源码：主玩法报告完成或清理判据成立时记终止标记并进入清理入口；不是虚构再走一个外层阶段5；L512–720' if key=='023' else '源码：执行坐骑/伤者/医生轮询与内层玩法；内层报告完成会记终止标记并调用清理；L445–618；其它清理条件仍待核')
            elif key=='050' and m['var']=='iLocal_888' and node.get('case_lines'):
                wait='源码：等伤者与坐骑两项配置/实体准备检查通过，任一项失败本次未完成；L1217–1228/L5109–5134；创建器内部具体副作用仍待核'
                meaning='源码：准备通过便报告子函数完成，本变量保持0，不虚构阶段1或直接线程结束'
            elif key=='050' and m['var']=='iLocal_656' and node.get('case_lines'):
                wait={'0':'源码：本步不等任务完成；当本子函数执行时先派发交通路线目标移动任务',
                      '1':'源码：等待本次计时>2秒且伤者通用检查通过；L8454–8459；通用检查失败仍停本分支',
                      '2':'源码：只执行break，不再改这一组交通移动任务；不代表事件结束',
                      '3':'待核：显式case3只有break；当前直接写入库存未证明其实际进入路径，不据无边判终止'}.get(node['id'],'待核：交通任务子步骤')
                meaning={'0':'源码：系统给伤者派发以玩家当前坐标为目标的交通移动任务，未启用计时时启用，随后游标加1；不把人物强行解释为已经步行下马；L8445–8451；实际引擎移动表现仍待核',
                         '1':'源码：检查通过后改为普通交通移动任务，游标加1；没有在本步确认到达目标坐标；实际引擎表现仍待核',
                         '2':'源码：本组没有额外动作；主步骤/监测仍有其它判断，运行时后续仍待核',
                         '3':'源码：本组没有额外动作；未核进入源单列为欠账，不删显式case'}.get(node['id'],'待核：交通任务动作')
            elif key=='050' and m['var']=='iLocal_1002' and node.get('case_lines'):
                n=node['id']
                setup=('设置跟踪人物为伤者，并登记正/负交互；已缓存启动模式/角色预设还影响实际开放项' if n in ('0','1','2') else '本配置分支不重指跟踪人物，只调整现有交互记录' if n in ('3','4','6') else '设置跟踪人物为医生并调整两项医生交互记录')
                if n in ('2','3','4','6','8','9','10'):
                    wait='源码：等待已登记交互选择、会话/冷却检查通过，且玩家与伤者当前均未发声；这里没有直接等待医生无语音；L7815–7822；输入文案绑定仍待核'
                else:
                    wait='源码：本值参与跟踪人物/交互配置；输入处理的具体发声分支尚待逐项复核，不能等同一进入就有角色回应'
                responses={
                    '0':'本处不自动做回应；玩家选择处理另见L7623起，未核部分保留',
                    '1':'本处不自动做回应；玩家发声分支仍待逐项核实',
                    '2':'伤者按已选正/负记录尝试ILO_GROUND_RESP_POS或ILO_GROUND_RESP_NEG_A；负面记录写3，正面不改本游标；L7824–7841',
                    '3':'伤者按已选记录尝试ILO_GROUND_RESP_POS或ILO_GROUND_RESP_NEG_B；负面写4，正面不改本游标；L7843–7861',
                    '4':'伤者按已选记录尝试ILO_GROUND_RESP_POS或ILO_GROUND_RESP_NEG_C；本游标不再改值；L7862–7877',
                    '6':'伤者按已选记录尝试ILO_HORSE_RES_POS或ILO_HORSE_RESP_NEG；本游标不改值；L7878–7893',
                    '7':'设置面向医生的交互而非立即医生说话；本回应函数无case7，实际进入/输入分支仍待核',
                    '8':'玩家选后才按记录尝试医生POS/NEG回应，另一个条件选择SICK或普通key；两段独立判断均可写9并重设计时；L7894–7932',
                    '9':'按记录分别尝试医生DEFUSE或NEG_B，两段独立判断均可写10并重设计时；L7933–7971',
                    '10':'按记录分别尝试医生DEFUSE或NEG_C并重设计时；不改本游标，也不是事件终止；L7972–8007',
                }
                meaning='源码：'+setup+'；'+responses.get(n,'回应分支待核')+'。语音只列key线索不造字幕，所有输入/记录与SICK判据的全量玩法影响仍待核；配置依据L8392–8438'
            elif key=='023' and m['var']=='iLocal_649' and node.get('case_lines'):
                wait='源码：等凶手/被害者两项配置与实体容器数量一致，逐项准备检查通过；任一失败本次未完成；L1195–1206/L4359–4384；创建器内部角色副作用仍待核'
                meaning='源码：通过便报告子函数完成，本游标仍为0；不是先走一个虚构阶段1，更不是线程结束'
            elif key=='023' and m['var']=='iLocal_820' and node['id'] in ('0','default'):
                wait='反应次数选择器：不是剧情时间阶段；外层反应支路触发时检查次数；各外层谓词仍待核'
                meaning=('源码：次数0时尝试让被害者发GENERIC_SHOCKED_HIGH，并传入该角色声线覆盖；不是把声线当speech名；L574–578。' if node['id']=='0' else '默认分支（非数值case）：此switch不播首句惊叫，仅break；L579–580。')+'两者之后外层仍安排被害者反应/上身演出并将次数加1，达到>=3再记反应限制；L582–601；次数不是终点标记'
            elif key=='050' and m['var']=='iLocal_885' and node.get('case_lines'):
                if node['id']=='0':
                    wait='源码：等待所需环境人物预留数量就绪；L4634–4650，数量来源子函数仍待核'
                    meaning='源码：系统请求动作片段集及伤者可搬运配置，执行其余准备助手，然后转1；L877–894；助手具体模型/道具逐项仍待核'
                else:
                    wait='源码：等待动作片段集、搬运配置、两角色模型及各准备检查通过；音效准备最多阻塞前10次失败，不保证音效一定就绪；L898–943'
                    meaning='源码：不满足任一资源条件就报告未完成；通过后请求人物外观资源包并报告完成，不自动等该包加载；其余助手核验细节待核'
            elif key=='023' and m['var']=='iLocal_646' and node.get('case_lines'):
                if node['id']=='0':
                    wait='源码：等待环境人物预留数量就绪；L3920–3936，数量来源助手仍待核'
                    meaning='源码：系统准备角色/动画/道具数据并请求动作片段集，随后转1；L944–952；各准备助手副作用仍待核'
                else:
                    wait='源码：等待多个准备检查与动作片段集就绪；L956–980；各检查资源全集仍待核'
                    meaning='源码：任一检查失败报告未完成；全部通过报告子函数完成，不是线程结束'
            elif key=='023' and m['var']=='iLocal_431' and node.get('case_lines'):
                wait='源码：等待被害者交互处理输出当前两项之一（0/1）；按钮文案动态变化，不能把数字永久等同打招呼/挑衅；输入层细节仍待核'
                meaning={
                    '0':'源码：两种输出均停止凶手/被害者当前发声，尝试玩家朝凶手发声ILO_SHOUT，确保一个计时启用并重设另一计时；本分支不改本游标；L6443–6451/L6494–6502；提示记录完整影响待核',
                    '1':'源码：两种输出均尝试玩家朝凶手发声YOU_OK，并重设两项提示记录；本分支不改本游标；L6452–6456/L6503–6507；提示可用态完整影响待核',
                    '2':'源码：输出0准备交接且位置查询通过才写主步骤12；输出1尝试Helped Stranger/PLY_KEEP_IT、令被害者逃离威胁坐标后漫游并写14；两者本游标都写3；L6457–6479/L6508–6534；提示文案绑定仍待核',
                    '3':'源码：输出0尝试玩家对被害者发声ILO_POS并记16，输出1尝试ILO_NEG并记32；后续被害者回应由另一段独立判断；本游标不改；L6482–6487/L6536–6541/L6346–6399；字幕绑定仍待核',
                }.get(node['id'],'待核：交互步骤尚未人工审查')
            elif key=='023' and m['var']=='iLocal_816' and node.get('case_lines') and node['id'].isdigit():
                i=int(node['id'])
                if i==6:
                    wait='源码：本组对白已到只执行break的游标6；不再等待下一句；整个事件的其他步骤仍待核'
                    meaning='源码：此分支没有发声或写入；不是线程终止，不把它当主行凶事件已结束；L6669–6670'
                else:
                    tokens=['CALLOUT','GIVE','HELP','LAST_CHANCE','GENERIC_FRIGHTENED_HIGH','SCREAM_TERROR']
                    speaker='凶手' if i in (1,3) else '被害者'
                    thresholds=[None,1.0,4.5,3.0,6.0,4.0]
                    wait='源码：玩家距事发参考点低于当前距离阈值；'+('还需对白间隔检查通过（该通用冷却细节待核）' if i==0 else f'还需凶手/被害者均未发声且本次对白计时>{thresholds[i]}秒')+'；L6606–6666'
                    meaning=f'源码：系统尝试让男性{speaker}发声（线索{tokens[i]}，不是字幕），随后推进对白游标并触发角色声源/惊扰相关助手；'+('仅计时未启用才启用计时，并把距离阈值设为35' if i==0 else '本次对白计时重设')+'；发声返回值不作本处推进判据；辅助惊扰完整影响/字幕绑定仍待核'
            elif key=='050' and m['var']=='iLocal_657' and node.get('case_lines') and node['id'].isdigit():
                i=int(node['id'])
                thresholds=[0.85,0.75,0.65,0.55,0.45,0.35,0.25,0.15]
                tokens=['COUGH','RIDING_A','GONNA_DIE','EXERT_HIGH','WHERE','RIDING_B','GONNA_DIE_B','EXERT_HIGH']
                speaker='玩家' if i in (1,5) else '伤者'
                wait='源码：上层未提前返回时，等伤者距诊所参考点/最初距离<'+str(thresholds[i])+'且对白会话/冷却判定通过'+('，并且尚未记21' if i==7 else '')+'；距离比例不是经过秒数；其他上层门控待核'
                meaning=f'源码：系统尝试让{speaker}发声（线索{tokens[i]}，非字幕），然后游标加1并减送医计时20秒/最低0、刷新起点；本处不以发声返回值决定是否推进；L16645–16755/L22393–22404；发声绑定仍待核'
            elif key=='050' and m['var']=='iLocal_664' and node.get('case_lines') and node['id'].isdigit():
                i=int(node['id'])
                thresholds=[3,5,8,10,12,6]
                tokens=['DOCTOR','LOITER_B','LOITER_C','JESUS','MISTER_HELP','EXERT_HIGH']
                wait=f'源码：伤者未死、携带状态不是4/5、尚未记18、玩家与伤者<8m且双方未发声时，等本次计时>{thresholds[i]}秒'+('并且尚未记19' if i==0 else '')+'；L8823/L8889–8957；计时助手边界仍待核'
                meaning='源码：系统尝试伤者发声（线索'+tokens[i]+'，非字幕）；'+('本步记19，只有计时尚未启用才重设' if i==0 else '本步重设计时')+('，随后将对白游标加1' if i<5 else '；游标保持5，可再次检查这一步')+'；前4步还重置弃置计时，实际字幕绑定仍待核'
            elif key=='050' and m['var']=='iLocal_666' and node.get('case_lines') and node['id'].isdigit():
                i=int(node['id'])
                if i==0:
                    wait='源码：在店铺/本地体积相关条件尚未满足时，等玩家与伤者未发声并满足携带状态4/9/5，或非玩家携带且玩家距伤者>=5m；区域助手含义仍待核'
                    meaning='源码：系统尝试玩家发声RIDING_C或RIDING_C_ALT后游标加1；若区域条件已经满足也可直接加1而不播首句；L8827–8852；不是每句必播'
                else:
                    tokens={1:('医生','DOC_BUSY'),2:('玩家','BROUGHT_RIDER'),3:('医生','DOC_GET_HIM')}
                    speaker,token=tokens[i]
                    wait='源码：等玩家不在携带伤者、区域0或本地体积4判断为真、医生通过生存检查、玩家和医生均未发声；L8854–8883/L9118–9133；具体区域边界仍待核'
                    meaning=f'源码：系统尝试让{speaker}发声（线索{token}，非字幕），游标加1并重置弃置计时；不等于医生已接手或手术完成；语音绑定仍待核'
            elif key=='050' and m['var']=='iLocal_659' and node.get('case_lines'):
                wait = '轮询选择：不是剧情时间阶段；总开关允许时每次进入只检查本分支；非字面+1目标在账本保留DYNAMIC，不从词法case臆定下次数值'
                meaning = {
                    '0':'源码：系统检查坐骑反应；条件命中会派发下马/坐骑逃离动作并可写主步骤11；最后轮询值加1；具体原因码意义仍待核',
                    '1':'源码：系统检查伤者反应；可先写主步骤11，再按医生等条件写4，同轮后写可覆盖先写；最后轮询值加1；全部反应条件仍待核',
                    '2':'源码：系统检查医生及双方着火/演出中断等反应；可写主步骤4并停后续监听；最后轮询值归0；辅助谓词真实含义仍待核',
                }.get(node['id'],'待核：轮询分支未有人工语义')
            elif key=='023' and m['var']=='sLocal_163.f_51.f_4' and node.get('case_lines'):
                wait, meaning = '选择器映射：不是时间阶段，等待谓词不适用；外部输入来源仍待核', '源码：位置索引0..7保留自身，8归一为0；另一个出参区分索引8的变体；不把自环解释为等待/重试'
            elif node['id'] == 'INIT':
                wait, meaning = '初值：声明装载，不是玩家等待步骤', '解析：系统设置初值'
            elif node['id'] == 'EXT':
                wait, meaning = '外部：其他函数写入入口，不是独立剧情步骤', '解析：外部写入者单独保留'
            elif node['id'] == 'RETURN_TRUE':
                wait, meaning = '返回：子函数报告完成，等待父调用者处理', '解析：返回true，不是线程END'
            elif node['id'] == 'DYNAMIC':
                wait, meaning = '待核：账本按外部类记录的表达式目标值未恢复；DYNAMIC只是分析占位，不是源码数值/case，也不等于外部写入者', '解析：保留原始++/--/复合或其他表达式；不能从词法case入口猜当前值，也不为凑图伪造数值目标'
            elif node['id'] == 'default':
                wait, meaning = '默认分支：不是数值case；等待谓词不适用，其他数值未匹配时执行', '待核：默认分支实际动作按来源语句核实，不自动判终止'
            elif not node.get('case_lines'):
                wait, meaning = '外部目标：源码未见对应case；运行时行为待核', '待核：只证明目标/表达式，不认定终止'
            else:
                wait = '待核：等待本状态全部条件满足；精确谓词见各出边及源码，尚未逐函数解释'
                meaning = '待核：' + node['title'] + '；' + '；'.join(node.get('details', []))
                known_wait = {
                    ('023','iLocal_647','0'): '源码：等待主行凶场景载入完成；L2228–2235启动后转1',
                    ('023','iLocal_647','1'): '源码：等待接近判定通过；左右演出按玩家相对位置选择；L2240–2294；接近函数的复合距离/可见语义仍待核',
                    ('023','iLocal_647','3'): '源码：等待计时>4秒且场景点可见，激活动作并转4；>2秒可见只记已看见；L2326–2336',
                    ('023','iLocal_647','4'): '源码：变体0等待凶手动画事件811542464；变体1等待另一动作判定通过；两者各写14；L2353–2399；0/1不直接等于首访/复访',
                    ('050','iLocal_886','0'): '源码：无运行等待；设置伤者待机演出后无条件转1，玩家接近等待在1；L2333–2347',
                    ('050','iLocal_886','1'): '源码：伤者距玩家速度/朝向计算的预测参考点<16m、坐骑检查通过且不在水中，还需占用/接近复合判定通过；<25m呼救独立；L2351–2397/L8470–8489',
                    ('050','iLocal_886','3'): '源码：本次执行按角色预设分11或19；呼救受对白间隔闸门限制，但分流不等该闸门；L2409–2443',
                    ('050','iLocal_886','11'): '源码：等待伤者动画事件KILL_PED、倒地，或已不在马上且无对应任务；L2451；不能认定进入时已落马',
                    ('050','iLocal_886','12'): '源码：只等待0.1秒计时通过后转13；L2488–2494；不等待玩家扶起',
                    ('050','iLocal_886','13'): '源码：按携带/放下/距离/计时条件分别检查；不是一直扛着；L2498–2589；诊所后续条件仍待逐项核实',
                }
                wait = known_wait.get((key,m['var'],node['id']),wait)
                if key=='023' and m['var']=='iLocal_647' and node['id']=='4':
                    meaning='源码：变体0使用main资源，按凶手动画事件处理行凶/逃离并写14；变体1使用disarm资源，另一动作完成后写14；变体选择还受地区记录值/任务进度条件影响，不能简写首次/复访；L754–796/L1017–1028/L2353–2399；完整动作判定仍待核'
                elif key=='050' and m['var']=='iLocal_886' and node['id']=='0':
                    meaning='源码：系统为伤者选择两种待机演出之一，随后转1；人物起初在马上。其他布置/交互函数副作用仍待核，不把1的接近等待塞进0'
                elif key=='050' and m['var']=='iLocal_886' and node['id']=='3':
                    meaning='源码：按角色预设派发下马相关动作后进11，另一预设清目标进19；对白间隔只约束本步骤呼救/相关记号，不约束此分流；其余调用副作用待核'
            lines.append(row(ep, wait, meaning, '; '.join(outgoing) or '无出边（账本范围内；不证明终止/孤立）', node.get('source','').replace('case default','default') or '解析辅助端点；实际依据见入边/出边'))
        lines.append('')
    lines += ['## 边全表（逐edgeID，未经合并）', '',
              '条件列中的表达式是源码依据，不是已审玩法解释；词法if列表不替代完整else/短路/返回路径。每行源码行保留source中全部L（含helper写入和调用行）。', '']
    for m in graph['machines'] + [{'id':'CROSS', 'edges':graph['cross_edges']}]:
        lines += ['### ' + m['id'] + ' 边全表', '']
        table(lines, ['edgeID', '源', '目标', '条件 / 含义', '证据等级 / 类型', '源码行', '写入ID/备注'])
        for e in m['edges']:
            grade = '待核：Jump缺损，重建来源' if e.get('source_case_status') == 'reconstructed_missing_case' else '解析（结构已回源，语义待核）'
            if e.get('target_status')=='symbolic_expression_no_cfg_proof':
                grade += '；待核：表达式目标值未证，DYNAMIC非源码数值'
            lines.append(row(e['id'], endpoint(e['from'],m['id']), endpoint(e['to'],m['id']), evidence(e,ledger,blocks), grade+' / '+e.get('kind','')+' / '+e.get('style',''), e['source'], '; '.join(e.get('write_ids',[])) or '非写入：调用/返回关系'))
        lines.append('')
    lines += ['## 全部switch库存（未自动提升为玩法机也不静默丢失）', '']
    table(lines, ['选择器', '作用域', '来源', 'case及行号', '直接写入/口径'])
    for sw in graph['source_ledger']['switches']:
        lines.append(row(sw['var'], sw['function'], 'L'+str(sw['line']), '; '.join(c['value']+' L'+str(c['line']) for c in sw['cases']), sw['status']+'；'+sw['reason']+'；写入 '+str(len(sw.get('scoped_writes',[])))))
    lines += ['', '### helper / 指针外部证据', '', '以下原样保留各类借址库存。native/Stack.Invoke、Vector3展开实参错位及转发别名须分别列债；入/出方向未核不等于0写入，也不能把所有借址都伪计为已知状态迁移。', '']
    table(lines,['状态变量','调用行','函数/别名','结果/欠账'])
    for escape in graph['source_ledger'].get('pointer_escapes',[]):
        lines.append(row(escape['var'], 'L'+str(escape['line']), escape['function']+' '+escape.get('alias','（入/出方向或实参布局待核；不得当已核写入）'), str(escape)))
    lines += ['', '### 真实线程终止库存（不是RETURN_TRUE）', '']
    table(lines,['线程终止证据','原始库存'])
    for item in graph['source_ledger'].get('thread_exits',[]):
        lines.append(row('解析：实际终止语句 L'+str(item['line'])+'；调用路径仍需按父机追踪', str(item)))
    lines += ['', '## 主流程 / 异常 / 全部图覆盖及索引', '',
              '**拆图草案，不是已验收图**。这里“机”仅指同一选择器的读写账本分组，不全是时序FSM；尤其023 M8是位置索引归一化，自环不表示等待/重试。以下每组按普通记录与初值/外部/Jump缺损拆开，跨组关系独立；所有箭头仅承载edgeID，逐条回边全表。全变体总索引不是同一局流程，互斥变体尚待人工分图。', '',
              '图例：实线=本机写入/函数返回记录；虚线=外部/初值写入；点划线=跨机控制调用（单独计数）；点线=Jump来源缺损重建（不是确定迁移）。颜色和矩形中点端口、无重叠/主轴、标签及浏览器渲染均未验，图形质量pending，不能声称合格成品。', '']
    graph_index=[]
    for m in graph['machines']:
        for category in ('主流程','异常及外部'):
            selected=[e for e in m['edges'] if (e['from'] not in ('INIT','EXT') and e.get('source_case_status')!='reconstructed_missing_case') == (category=='主流程')]
            graph_index += [e['id'] for e in selected]
            category_title = '位置索引映射（非时序FSM）' if key=='023' and m['var']=='sLocal_163.f_51.f_4' and category=='主流程' else '监听分支轮询（非剧情时间阶段）' if key=='050' and m['var']=='iLocal_659' and category=='主流程' else category
            lines += [f'### 拆图 {m["id"]} {category_title}（{len(selected)}记录）', '', '```mermaid', 'flowchart TD']
            ids = sorted({v for e in selected for v in (e['from'],e['to'])})
            for value in ids:
                lines.append(f'  {m["id"]}_{value}["{m["id"]}.{value}"]')
            for e in selected:
                arrow = '-.->' if e['from'] in ('INIT','EXT') or e.get('source_case_status')=='reconstructed_missing_case' else '-->'
                lines.append(f'  {m["id"]}_{e["from"]} {arrow}|{e["id"]}| {m["id"]}_{e["to"]}')
            lines += ['```', '', '覆盖：'+(', '.join(e['id'] for e in selected) or '无')+'。不覆盖其他分图；不保证单局可达。', '']
    lines += ['### 跨机图索引（控制调用与跨机写入分列）', '']
    table(lines,['关系ID（非边全表重复行）','关系','依据'])
    for e in graph['cross_edges']:
        graph_index.append(e['id'])
        lines.append(row('索引 '+e['id'],endpoint(e['from'])+' → '+endpoint(e['to'])+'；'+e.get('style',''),e['source']))
    for style in sorted({e.get('style','unknown') for e in graph['cross_edges']}):
        selected=[e for e in graph['cross_edges'] if e.get('style','unknown')==style]
        title='控制调用（不算状态写入）' if style=='call' else '外部写入' if style=='write' else '其他关系（语义待核）'
        lines += ['', f'### 拆图 跨组{title}（{len(selected)}记录）', '', '```mermaid', 'flowchart TD']
        eps=sorted({endpoint(e[side]) for e in selected for side in ('from','to')})
        for ep in eps:
            lines.append('  '+ep.replace('.','_')+'["'+ep+'"]')
        for e in selected:
            lines.append('  '+endpoint(e['from']).replace('.','_')+' -.->|'+e['id']+'| '+endpoint(e['to']).replace('.','_'))
        lines += ['```', '', '仅覆盖上述关系ID；write与call不是同一类边。Mermaid草案暂用虚线，正式图的点划线控制图例、颜色/端口/几何仍未验。', '']
    unique_pairs={(endpoint(e['from'],mid),endpoint(e['to'],mid)) for mid,e in edges}
    lines += ['', '### 三次计数对账', '',
              f'- 原始写入：{len(ledger.writes)}；机内/跨机边记录：{len(edges)}（含返回与控制调用，不能混算为写入）。',
              f'- 全部记录按端点对去重：{len(unique_pairs)}；重复写入仍独占边表记录，未合并。',
              f'- 拆图/跨机索引：{len(graph_index)}条ID；表中{len(edges)}条ID；ID集合完全一致={set(graph_index)=={e["id"] for _,e in edges}}。正式check另扫描Mermaid代码里的真实箭头ID并检漏/重复，不只信这句计数；控制关系独立计数，图视觉验收仍pending。', '',
              '## 外部 / 异常与收尾', '',
              '初值、外部写入、跨机写入与子函数返回已分别进入全表。无case的数值不是终点；RETURN_TRUE后必须追父调用者与真实清理/线程终止，不能直接画END。helper转写若尚有转发别名欠账，保留上表，不以结构提取冒充闭环语义。', '']
    if key == '023':
        lines += ['## 已回源的主行为纠错（源码证据，不继承旧视频叙事）', '',
                  '- 两个角色是男性凶手与男性被害者。模型及声线见L3946–3988，男性受害者模型名包含MALES；0号演员行凶后执行逃离玩家的任务，见L2355–2387。',
                  '- 仅显式case 0/1/3/4/7：0加载并启动主行凶场景；1按玩家相对位置选择左右逼迫演出；3等待计时及场景点可见；4处理行凶/解除武装相关演出；7处理受干预后双方的条件分流。8–14是写入目标，不是伪造出来的case。',
                  '- 4、7不能标终止/孤立：4有写14，7及Jump后仍有多项写入。Jump后的源归属只属词法重建，不保证运行时4/7到各目标可达。',
                  '- 变体0/1不是简单首访/复访：L759/L778要求地区记录查询值为0且另一进度条件不成立才选0；该进度条件成立时，记录值为0也可选1。L3408–3414读取任务槽58进度并受角色判断影响；不猜具体任务名。L1019–1027分别使用main/disarm资源。', '',
                  '### 视频/OCR隔离（原材料保留）', '']
        table(lines,['材料','处置','原因'])
        lines += [row('P128 偷窥3','隔离：不属于本事件证据','错误映射；不能给暗巷行凶添窥视洗澡剧情'),
                  row('P129 瓦伦丁妓女杀手','隔离：不属于本事件证据','错误映射：女人求助、楼上尸体处理及其付钱叙事不属于本章；暗巷被害者另有真实交接/现金函数路径，须按本章源码独立审查；实际归属 025 beat_dead_john（瓦伦丁女杀手）'),
                  '', '原始视频标题映射与reference_subtitles等历史材料只读保留。本章不转抄其对白；错误映射留作失败证据，不能当剧情补丁。', '']
        interaction_ranges=[(1243,1252),(2227,2236),(2326,2337),(2353,2399)]
    else:
        lines += ['## 已回源的主行为纠错（源码证据）', '',
                  '- 0不是伤者倒地：L1282先把伤者放上坐骑；主步骤L2339/L2343播待机。',
                  '- 11不是确认已落马：L2451等待动画事件、倒地，或不在马上且无对应任务；进入时可以仍在马上。',
                  '- 12不是玩家扶起：L2488只等0.1秒；L2494转13。',
                  '- 13不是全时扛着：L2498–2589同时覆盖尚未背起、携带状态与走远放弃。L2507–2514是伤者距诊所大于起点距诊所且伤者距起点>150米的合取，不是“玩家距医生150米”。L22397–22404把送医计时减20秒（最低0）并刷新起点；补偿触发调用上下文仍需联查，不作固定不可变六分钟结论。',
                  '- 外部写18的L8060不是连续遮挡25秒：当前计时>25秒、伤者未发声且当前被遮挡才触发；L8056–8058携带等条件重置计时，可见本身不重置。不能把静置25秒后只遮挡一帧排除在外。', '']
        interaction_ranges=[(2451,2484),(2487,2495),(2501,2536),(2553,2584)]
    result_decisions(lines,key)
    lines += ['', '### 交互原文取证（源码级；解释未穷尽）', '']
    for start,end in interaction_ranges:
        source_extract(lines,ledger,start,end)
    banks, subtitles, calls, bank_info = dialogue_data(root,key,ledger.text)
    lines += ['## 对白：真实key / 文本 / offset与未绑定项', '',
              '语音库表是库级库存，不是本次事件逐句台本。不得因bank或中文相同就绑定到状态。中文候选offset来自现有转储，多个匹配全部保留；另列通过原始中文库key/指针/原文联合核验的真实定位。英文先按既有key索引收录，再单列是否已通过英文原始库key/UTF-8原文联合核验；未核不伪造。', '',
              '库：'+', '.join(banks)+f'；实际收录{len(subtitles)}条。空字幕也保留。', '']
    table(lines,['库','中文库原始字节SHA256','英文库原始字节SHA256/来源','读取/绑定口径'])
    for info in bank_info:
        lines.append(row(info['bank'],info['sha256'],info['en_sha256']+' / '+info['en_source'],info['status']))
    verified=sum(record['offset_verified'] for record in subtitles)
    en_verified=sum(record['en_verified'] for record in subtitles)
    lines += ['', f'按key/节点指针/中文原文/已有转储offset联合核验通过：{verified}/{len(subtitles)}条库记录；英文key/原文核验：{en_verified}/{len(subtitles)}条。此分母是所列库库存，不是本事件台本覆盖率；未通过者保留候选地址与原因。', '',
              '偏移口径：中文转储offset不含16字节RSC8头；联合核验要求原始库的key→node→string链真实指向该中文原文且与现有转储offset一致。相同中文的其他key不能借首条text.find串位；不猜不存在的地址。', '']
    table(lines,['库','key','中文原文','英文原文','英文key/原文核验','按key核验offset（库定位）','文本候选offset（非key唯一绑定）','状态绑定/等级'])
    for record in subtitles:
        lines.append(row(record['bank'],record['key'],record['zh'],record['en'],'英文原始库核验通过' if record['en_verified'] else '待核：英文原始库/文本未联合确认',record['key_offsets'],record['offsets'],'事件状态未绑定；中文库定位联合核验通过' if record['offset_verified'] else '事件状态未绑定；中文库定位仍待核'))
    lines += ['', '### 实际语音名构造与字幕键的边界', '']
    table(lines,['范围','源码构造规则','证据 / 未决'])
    if key=='050':
        lines.append(row('IR语音前缀','启动模式值0取V1、1取V2；1仅启动时变体0/2且查询两记录值之和<1，其他变体强制0，0不能泛指非首次；变体分类1固定RE_IR_LWL_V1_短词，分类2为RE_IR_FTH_V版本_短词，分类3为RE_IR_LWL_V版本_短词；其他分类返回INVALID','L4653–4673/L12743–12756/L2100–2123/L7146–7200；源码；记录字段不未经写入者核验称完成次数；LWL/FTH不按撞名GXT随意翻译，调用点是否可达/实际字幕键绑定仍待核'))
    else:
        lines.append(row('DAS语音前缀','变体值0取V1、1取V2；全局地区选择值0用NBX、4用BLW，构成RE_DAS_地区_V版本_短词；其他地区选择值返回INVALID','L7015–7036 / L13133–13159；源码；这是实际语音名构造，不是short词自身的字幕key'))
    lines += ['', '短词的joaat撞上global.yldb的UI词条不能证明语音字幕。当前尚未找到覆盖这些实际事件语音名前缀的跨资源桥接证据；已有通用对白音频索引未命中这些目标前缀，不据此宣称游戏无对白。库级中英/key/offset核验与调用/状态字幕绑定是两个不同问题。', '']
    lines += ['', '### 源码语音调用库存（旧提取器线索，逐项回源验证）', '',
              '短词hash不保证字幕key；例如HELP可能误连全局UI“帮助”，不能把它当角色只说“帮助”。下表一律保留未绑定，不复制旧提取器的可疑中英链接。', '']
    table(lines,['源码位置','当前说话对象（源码）','当前语音key表达式（非字幕）','旧提取线索（隔离）','当前源码原文','绑定/offset'])
    for call in calls:
        ln=int(call['line'])
        actual=ledger.lines[ln-1] if 0<ln<=len(ledger.lines) else '越界：旧提取需重扫'
        checked=current_speech_call(key,actual)
        old='speaker='+call['speaker']+'; speech='+call['speech_name']
        if checked:
            speaker=checked['speaker']
            expression=checked['expression']
            state='未绑定；本行实际wrapper位置已复核，不按短词hash造字幕/offset'
        else:
            speaker='待核：本行不是本beat已核顶层发声wrapper，旧条目隔离'
            expression='未解析：不能拿条件行/内层key构造函数冒充发声语句'
            state='隔离旧库存误提取或未知wrapper；原文保留，不宣称实际发声'
        lines.append(row('L'+str(ln),speaker,expression,old,actual,state))
    lines += ['', '本表逐行纠正旧库存的说话对象/语音表达式；不等于所有动态发声调用与字幕绑定已全覆盖。023 L577的声线覆盖不是speech名，真正speech为GENERIC_SHOCKED_HIGH；函数内层短词也不是说话对象。' if key=='023' else '本表不把内层key构造函数当说话对象；未知wrapper仍隔离，不据旧CSV宣称动态调用与字幕已全覆盖。', '']
    lines += ['', '## 至少三条关键边（本次只核源码动作，语义不扩张）', '']
    primary='iLocal_886' if key=='050' else 'iLocal_647'
    main=next(m for m in graph['machines'] if m['var']==primary)
    targets=[('11','12'),('12','13'),('13','18')] if key=='050' else [('0','1'),('1','3'),('3','4')]
    for frm,to in targets:
        selected=[e for e in main['edges'] if e['from']==frm and e['to']==to]
        for e in selected:
            lines += [f'### {main["id"]}.{frm} → {main["id"]}.{to}（{e["id"]}）', '', '源码行：'+e['source'], '', evidence(e,ledger,blocks), '',
                      '为什么重要：此写入实际改变后续检查步骤，不应由事件常识补动作。若条件未满足，本写入不发生；同帧其他外部写入/短路返回仍须联查，不能保证无限停留。', '']
    lines += ['## 未决项 / 验收状态', '',
              '- ['+('x' if subtitles and verified==len(subtitles) and en_verified==len(subtitles) else ' ')+f'] 本章所列{len(subtitles)}条库记录的中文key/原文/offset与英文key/原文联合核验；原库字节SHA已列。仅关闭库定位真实性，不关闭事件台词/状态绑定。',
              '- [ ] 所有pending及curated_unreviewed节点：逐case解释等待对象、可见动作、条件单位/极性、输入输出与全部后果；表格齐不等于语义已核。',
              '- [ ] Jump缺损的运行时控制流与外部目标行为；不伪造case、不把无case当终点。',
              '- [ ] helper转发别名、参数/全局/函数返回选择器：库存已列，是否可提升为状态机需证据。',
              '- [ ] 互斥变体分别绘图、主/异常完整图几何、页面渲染及10秒冷读验收；当前草图pending。',
              '- [ ] 尚未穷尽的交互/荣誉/奖励组合与真实判定顺序（只列源码证明的先后/互斥，不编造统一优先级链）；实际语音名到字幕key/事件状态绑定仍待跨资源证据。',
              '- [ ] 独立监督最终PASS；质量闸门必须持续FAIL至上述语义/图形债项消除，不能改标题假过。', '',
              '## 正式重建 / 发布闸门 / 旧生成链隔离', '',
              '正式入口：`D:\\BrainMaker\\大镖客2解包分析\\tools\\rdr2_event_chapters.py`。只写已存在目录；两个docs真身与D盘镜像同时生成。', '',
              '```powershell',
              'cmd /c \'tools\\run.cmd _logs\\event_chapters_build.log python -X utf8 tools\\rdr2_event_chapters.py --write\'',
              'cmd /c \'tools\\run.cmd _logs\\event_chapters_check.log python -X utf8 tools\\rdr2_event_chapters.py --check\'',
              '```', '',
              '历史链只读取证：02_解析过程/scripts/gen_entries.py L13–19会创建src并删旧章，L108–110把023错误绑定另一事件，L435重写章节；build_all.py L26–29默认读_scratch/book_all/src，L1228–1230不经质量闸门直接装书。两者及恢复包副本不是正式入口，原材料保留而不修改外部脚本。', '',
              '真实拦截边界：正式--check逐字重算正文，并同时比对docs和镜像；旧生成器覆写任一正式副本立即失败。--publish在检查后仍对语义/图形欠账失败关闭，禁止产生新成品。本工具不能禁止绕开入口直接执行任意历史Python文件，不能谎称OS级封禁。旧成品或_scratch副本不获得新验收。', '']
    return '\n'.join(lines)+'\n',graph


def diagram_violations(text, graph):
    """Count actual Mermaid arrow labels, not the producer's own coverage captions.

    This is structural only: it deliberately does not certify rendering, routing,
    ports, colors, standalone readability, or mutual-exclusion variants.
    """
    from collections import Counter
    ids=[eid for block in re.findall(r'```mermaid\n([\s\S]*?)```',text)
         for eid in re.findall(r'[.\-]+>\|([SC]\d+)\|',block)]
    expected={edge['id'] for _,edge in all_edges(graph)}
    seen=Counter(ids)
    return [f'diagram edge {eid}: actual arrow count {seen[eid]}, expected 1'
            for eid in sorted(expected) if seen[eid]!=1] + [f'diagram unknown edge {eid}' for eid in seen if eid not in expected]


def check(root=ROOT, _rendered=None):
    failures=[]
    for key in CHAPTER_KEYS:
        expected,graph=(_rendered[key] if _rendered is not None else render(key,root))
        for template in (FORMAL,MIRROR):
            path=root/template.format(key=key)
            if not path.is_file():
                failures.append(str(path)+': missing')
            else:
                actual=path.read_text(encoding='utf-8')
                if actual != expected:
                    failures.append(str(path)+': content drift / legacy overwrite / stale source ledger')
                    import difflib
                    diagnostic=list(difflib.unified_diff(actual.splitlines(),expected.splitlines(),fromfile='current',tofile='rebuild',n=1))
                    for change in diagnostic[:12]:
                        print('DRIFT',str(path),change[:300])
        # Check full semantic inventory too, not just a checksum banner.
        from _check_event_docs import chapter_violations
        failures += [key+': '+err for err in chapter_violations(expected,graph,graph['meta']['source_sha256'])]
        failures += [key+': '+err for err in diagram_violations(expected,graph)]
    for error in failures:
        print('CHAPTER FAIL',error)
    print('CHAPTER REBUILD/MIRROR', 'FAIL' if failures else 'PASS', '(structural only; quality remains pending)')
    return 1 if failures else 0


def self_test():
    """In-memory negative regressions; never mutate delivered chapters."""
    from _check_event_docs import chapter_violations
    failures=[]
    rendered={}
    for key in CHAPTER_KEYS:
        text,graph=render(key)
        rendered[key]=(text,graph)
        sha=graph['meta']['source_sha256']
        if chapter_violations(text,graph,sha) or diagram_violations(text,graph):
            failures.append(key+': baseline rejected')
        edge=all_edges(graph)[0][1]
        arrow='|'+edge['id']+'|'
        if not diagram_violations(text.replace(arrow,'|MISSING|',1),graph):
            failures.append(key+': diagram checker missed missing actual arrow')
        if not diagram_violations(text.replace(arrow,arrow+'\n  XX -->'+arrow+' YY',1),graph):
            failures.append(key+': diagram checker missed duplicate actual arrow')
        needle=next(line for line in text.splitlines() if re.match(r'^\| '+re.escape(edge['id'])+r' \|',line))
        for label,changed in [('missing edge',text.replace(needle,'')),('duplicate edge',text+'\n'+needle),('wrong endpoints',text.replace(needle,needle.replace('| '+endpoint(edge['to'],all_edges(graph)[0][0])+' |','| M99.99 |'))),('stale SHA',text.replace(sha,'0'*64))]:
            if not chapter_violations(changed,graph,sha):
                failures.append(key+': checker missed '+label)
        if text == text.replace(needle,'legacy 5-state template'):
            failures.append(key+': overwrite test did not change content')
        node=graph['machines'][0]['nodes'][0]
        node_key=graph['machines'][0]['id']+'.'+node['id']
        node_row=next(line for line in text.splitlines() if line.startswith('| '+node_key+' |'))
        if not chapter_violations(text.replace(node_row,''),graph,sha):
            failures.append(key+': checker missed missing state')
        old='旧模板5态3边；P129错误剧情'
        if not chapter_violations(old,graph,sha) or old==text:
            failures.append(key+': checker missed legacy template')
        print('REGRESSION',key,'baseline/missing-edge/duplicate-edge/wrong-endpoint/stale-SHA/missing-state/legacy-template/actual-arrow-missing-duplicate checked',flush=True)
    class MemoryPath:
        def __init__(self, files, name=''):
            self.files,self.name=files,name
        def __truediv__(self, name):
            return MemoryPath(self.files,str(name))
        def is_file(self):
            return self.name in self.files
        def read_text(self, encoding):
            return self.files[self.name]
        def __str__(self):
            return self.name
    files={template.format(key=key): rendered[key][0] for key in CHAPTER_KEYS for template in (FORMAL,MIRROR)}
    if check(MemoryPath(files),_rendered=rendered)!=0:
        failures.append('mirror baseline rejected')
    for template in (FORMAL,MIRROR):
        corrupted=dict(files)
        corrupted[template.format(key='023')]='legacy 5-state template'
        if check(MemoryPath(corrupted),_rendered=rendered)!=1:
            failures.append('mirror gate missed overwritten '+template)
    if main(['--legacy-run','gen_entries.py']) != 4:
        failures.append('obsolete entry not refused')
    print('CHAPTER NEGATIVE REGRESSIONS', 'FAIL' if failures else 'PASS', failures)
    return 1 if failures else 0


def _main(argv=None):
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--write',action='store_true')
    ap.add_argument('--check',action='store_true')
    ap.add_argument('--self-test',action='store_true')
    ap.add_argument('--facts-check',action='store_true',help='read-only exact-source factual anchors and negative drift test')
    ap.add_argument('--dialogue-check',action='store_true',help='read-only real yldb key/text/offset joint validation')
    ap.add_argument('--publish',action='store_true')
    ap.add_argument('--legacy-run',help='retired external entry; always rejected')
    args=ap.parse_args(argv)
    if args.legacy_run:
        print('REFUSED: obsolete generator/build entry has no quality contract; use formal entry')
        return 4
    if args.dialogue_check:
        return check_dialogue()
    if args.facts_check:
        return check_claims()
    if args.self_test:
        return check_claims() or self_test()
    rendered=None
    if args.write:
        outputs=[]
        rendered={}
        for key in CHAPTER_KEYS:
            text,graph=render(key)
            rendered[key]=(text,graph)
            for template in (FORMAL,MIRROR):
                path=ROOT/template.format(key=key)
                if not path.parent.is_dir():
                    raise ValueError('existing approved directory required: '+str(path.parent))
                outputs.append((path,text))
        for path,text in outputs:
            path.write_text(text,encoding='utf-8')
            print('WROTE',path)
    rc=check(_rendered=rendered)
    if args.publish:
        print('PUBLISH REFUSED: semantic/diagram/binding/independent-supervision debt remains; no book generated')
        return rc or 4
    return rc


def main(argv=None):
    """CLI progress includes the real Python PID and a bounded log heartbeat."""
    stop=threading.Event(); started=time.monotonic()
    print('[chapter process] pid='+str(os.getpid())+' args='+str(sys.argv[1:] if argv is None else argv),flush=True)
    def heartbeat():
        while not stop.wait(30):
            print('[chapter heartbeat] '+time.strftime('%H:%M:%S')+' pid='+str(os.getpid())+' elapsed='+str(round(time.monotonic()-started))+'s',flush=True)
    worker=threading.Thread(target=heartbeat,daemon=True)
    worker.start()
    try:
        return _main(argv)
    finally:
        stop.set()


if __name__=='__main__':
    sys.exit(main())
