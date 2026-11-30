# -*- coding: utf-8 -*-
"""阅读器静态体检：116 个事件的编号/中文名、manifest.js、data/*.js、index.html 是否一致。

只读，不生成、不改文件。改完 `rdr2_event_names.py` / 阅读器外壳后跑一遍：

    python -X utf8 tools/_check_script_viewer.py

退出码 0 = 全过；1 = 有硬错误（打印在哪一条）。
"""
import argparse
import json
import os
import sys

ROOT = os.environ.get('RDR2_ROOT') or r'D:/BrainMaker/大镖客2解包分析'
TOOLS = os.path.join(ROOT, 'tools')
BEATS = os.path.join(ROOT, '大镖客2随机事件分析', '01_原材料', '01_游戏脚本')
OUT = os.path.join(ROOT, 'export', 'script_viewer')
sys.path.insert(0, TOOLS)

from rdr2_event_names import EVENTS, BY_BEAT, TOTAL  # noqa: E402

FAIL = []


def check(cond, msg):
    if cond:
        print('  ok   ' + msg)
    else:
        print('  FAIL ' + msg)
        FAIL.append(msg)


def load_manifest(path):
    txt = open(path, encoding='utf-8').read()
    return json.loads(txt[txt.index('['):txt.rindex(']') + 1])


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', default=OUT)
    a = ap.parse_args(argv)
    out = a.out

    print('[1] 事件名表 rdr2_event_names.py')
    nos = [e['no'] for e in EVENTS]
    check(TOTAL == 116, '事件数 = 116（实际 %d）' % TOTAL)
    check(sorted(nos) == list(range(1, 117)), '编号是 1–116 且不重不漏')
    check(all(e['cn'].strip() for e in EVENTS), '每个事件都有中文名')
    check(all(e['beat'].startswith('beat_') for e in EVENTS), '脚本名都以 beat_ 开头')
    dup = sorted({e['beat'] for e in EVENTS if sum(1 for x in EVENTS if x['beat'] == e['beat']) > 1})
    check(not dup, '脚本名不重复%s' % ('（重复：%s）' % dup if dup else ''))
    missing = [e['beat'] + '.c' for e in EVENTS if not os.path.exists(os.path.join(BEATS, e['beat'] + '.c'))]
    check(not missing, '116 个 .c 都在原材料目录%s' % ('（缺：%s）' % missing[:3] if missing else ''))

    print('[2] 清单 export/script_viewer/manifest.js')
    mp = os.path.join(out, 'manifest.js')
    if not os.path.exists(mp):
        check(False, 'manifest.js 存在（先跑 tools/rdr2_script_viewer.py --all）')
        return 1
    man = load_manifest(mp)
    ids = [m['id'] for m in man]
    ev = [m for m in man if m.get('no')]
    tools = [m for m in man if not m.get('no')]
    check(len(man) == 119, '清单 119 条（实际 %d）' % len(man))
    check(len(ev) == 116, '事件 116 条（实际 %d）' % len(ev))
    check(len(tools) == 3, '工具脚本 3 条（实际 %d）' % len(tools))
    check(len(set(ids)) == len(ids), '清单 id 不重复')
    check([m['no'] for m in ev] == list(range(1, 117)), '清单顺序 = 001–116')
    bad = [m['id'] for m in ev if not (m.get('cn') and m.get('type') and m.get('en'))]
    check(not bad, '事件都带 中文名/类型/英文名%s' % ('（缺：%s）' % bad[:3] if bad else ''))
    mismatch = [m['id'] for m in ev
                if m['no'] != BY_BEAT[m['id']]['no'] or m['cn'] != BY_BEAT[m['id']]['cn']]
    check(not mismatch, '清单与事件名表一致%s' % ('（不一致：%s）' % mismatch[:3] if mismatch else ''))
    missdata = [m['id'] for m in man if not os.path.exists(os.path.join(out, 'data', m['id'] + '.js'))]
    check(not missdata, '每个脚本都有 data/<beat>.js%s' % ('（缺：%s）' % missdata[:3] if missdata else ''))

    print('[3] 外壳 export/script_viewer/index.html')
    ip = os.path.join(out, 'index.html')
    html = open(ip, encoding='utf-8').read() if os.path.exists(ip) else ''
    check(bool(html), 'index.html 存在')
    for token in ('id="pk"', 'id="pklist"', 'id="pkq"', 'id="pick"', 'id="prev"', 'id="next"', 'id="back"'):
        check(token in html, '外壳含 %s' % token)
    for fn in ('function renderPkList', 'function stepEvent', 'function statText', 'function setPick', 'function back'):
        check(fn in html, '外壳含 %s' % fn)
    check('.note.R' in html and '结果字段' in html, '外壳有 R（结果字段）类型与侧栏')

    print('[4] 注释类型 / 悬浮表（抽 beat_injured_rider）')
    dp = os.path.join(out, 'data', 'beat_injured_rider.js')
    if not os.path.exists(dp):
        check(False, 'beat_injured_rider.js 存在')
        return 1
    txt = open(dp, encoding='utf-8').read()
    d = json.loads(txt[txt.index('{'):txt.rindex('}') + 1])
    types = {}
    for v in d['notes'].values():
        types[v[0]] = types.get(v[0], 0) + 1
    check(types.get('X', 0) >= 10, '状态迁移 X ≥10（实际 %d）' % types.get('X', 0))
    check(types.get('R', 1) >= 1, '结果字段 R ≥1（实际 %d）' % types.get('R', 0))
    gv = (d.get('meta') or {}).get('vars') or {}
    check('Global_35' in gv and gv['Global_35'].get('g') == 1, '悬浮表收录 Global_35（玩家）')
    check('Global_36' in gv and gv['Global_36'].get('g') == 1, '悬浮表收录 Global_36（玩家坐标）')
    funcs = (d.get('meta') or {}).get('funcs') or {}
    v176 = (funcs.get('func_176') or {}).get('v', '')
    v177 = (funcs.get('func_177') or {}).get('v', '')
    check(v176 != v177 and '动画事件' in v176 and '玩家' in v177,
          'func_176/177 的话术已区分（%s / %s）' % (v176, v177))
    v31 = (funcs.get('func_31') or {}).get('v', '')
    check('说一句话' in v31 and 'NPC 说 1 句' not in v31, 'func_31按已登记用途描述发声包装，不把原语计数当解释（%s）' % v31)
    v178 = (funcs.get('func_178') or {}).get('v', '')
    check('回应' in v178, 'func_178 的人工覆盖生效（%s）' % v178)
    vv = gv.get('vLocal_969') or {}
    check('诊所参考' in str(vv.get('l', '')), 'vLocal_969明确为诊所参考坐标，不混同随机生成点（%s）' % vv.get('l'))
    check('2731.156' in str(vv.get('v', '')) and vv.get('al') == 368,
          'vLocal_969 带赋值内容与赋值行（%s @ %s）' % (vv.get('v'), vv.get('al')))
    rows2 = d.get('rows') or []
    ln_dist = next((i + 1 for i, r in enumerate(rows2)
                    if 'func_186(uLocal_860[0], vLocal_969' in r), 0)
    note_dist = ((d['notes'].get(str(ln_dist)) or ['', ''])[1] if ln_dist else '')
    check(ln_dist > 0 and '伤者' in note_dist and '诊所' in note_dist,
          '距离注释点名双方（第 %d 行：%s）' % (ln_dist, note_dist))
    ln_ctrl = next((i + 1 for i, r in enumerate(rows2) if 'joaat("INPUT_LOOT")' in r), 0)
    note_ctrl = ((d['notes'].get(str(ln_ctrl)) or ['', ''])[1] if ln_ctrl else '')
    check('搜刮' in note_ctrl, '控制行写清具体动作（第 %d 行：%s）' % (ln_ctrl, note_ctrl))
    ln_scen = next((i + 1 for i, r in enumerate(rows2)
                    if 'RANSACK_ATTACHED_P_WALNUTHUTCH01X' in r), 0)
    note_scen = ((d['notes'].get(str(ln_scen)) or ['', ''])[1] if ln_scen else '')
    check('场景点' in note_scen and '胡桃木' in note_scen,
          '场景点行写清具体物件（第 %d 行：%s）' % (ln_scen, note_scen))
    rows = d.get('rows') or []
    check(len(rows) > 2280 and 'func_176()' in rows[2277] and 'func_177()' in rows[2278]
          and 'func_178()' in rows[2279], 'HINTS 行号没漂（2278/2279/2280）')

    print('[5] 050/023真源函数索引与命名/外壳快照')
    from rdr2_var_audit import source_functions, source_violations, load_names
    names = load_names()
    source_shell = open(os.path.join(TOOLS, 'rdr2_script_viewer_shell.html'), encoding='utf-8').read()
    check(html == source_shell, '已发布外壳逐字匹配当前真身，不遗留旧高亮/悬浮逻辑')
    for beat in ('beat_injured_rider', 'beat_dark_alley_stabber'):
        text = open(os.path.join(out, 'data', beat + '.js'), encoding='utf-8').read()
        snapshot = json.loads(text[text.index('=') + 1:].strip().rstrip(';'))
        bad = source_violations(beat, snapshot)
        check(not bad, beat + '源码/函数索引逐行对齐（含struct尺寸注释返回型）' + (str(bad[:3]) if bad else ''))
        expected = {fn: line for line, fn in source_functions(snapshot)}
        check(snapshot.get('funcs') == expected, beat + '函数索引含__SCRIPT且不漏函数')
        check(snapshot.get('names') == names.get(beat, {}), beat + '命名/字段/精确证据快照与当前真身一致')

    print()
    if FAIL:
        print('结论：FAIL（%d 条）' % len(FAIL))
        return 1
    print('结论：PASS —— 116 个事件 / 119 个脚本 / 清单、外壳与注释类型一致')
    return 0


if __name__ == '__main__':
    sys.exit(main())
