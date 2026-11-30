#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""beat 脚本「玩法分块」分析：不教语法，只回答三个问题——
   ① 脚本分成哪几块（固定 8 个语义桶），每块管什么；
   ② 哪些块是玩法逻辑（必看）、哪些改表现才看、哪些可以直接跳过；
   ③ 主驱动状态机每个（顶层）状态在等什么、干什么。

产出（export/story/）：
    beat_gameplay_map.json   每个 beat：8 个桶 + 桶内函数 + 状态卡片 + 必看/可跳清单
    beat_gameplay_map.csv    一行一个桶
    beat_gameplay_<beat>.md  单个 beat 的导读（--md）

用法：
    python -X utf8 tools/rdr2_beat_gameplay_map.py --all
    python -X utf8 tools/rdr2_beat_gameplay_map.py --beat beat_injured_rider --md
"""
import argparse
import csv
import json
import os
import re
import sys
from collections import Counter, OrderedDict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BEATS = os.path.join(ROOT, '大镖客2随机事件分析', '01_原材料', '01_游戏脚本')
OUT = os.path.join(ROOT, 'export', 'story')

FUNC_DEF = re.compile(r'^\s*(?:[\w\*\s]+?)\b(func_\d+)\s*\([^;]*\)\s*$')
NAT = re.compile(r'\b([A-Z][A-Z0-9_]{2,})::([A-Z][A-Z0-9_]+)\s*\(')

ROLE_HINT = [
    ('load', ('REQUEST_', 'HAS_MODEL_LOADED', 'HAS_CLIP_SET_LOADED', 'PREPARE_SOUNDSET',
              'REQUEST_CLIP_SET', '_REQUEST_CARRIABLE', 'REQUEST_ANIM_SCENE', 'IS_ANIM_SCENE_LOADED')),
    ('spawn', ('CREATE_PED', 'CREATE_OBJECT', 'CREATE_VEHICLE', 'CREATE_BLIP', '_CREATE_ANIM_SCENE',
               'CREATE_SCENARIO_POINT', 'CREATE_MODEL_HIDE')),
    ('cleanup', ('DELETE_OBJECT', 'DELETE_PED', 'DELETE_VEHICLE', 'REMOVE_', 'RELEASE_', 'CLEAR_',
                 'STOP_', 'RESET_', 'SET_MODEL_AS_NO_LONGER_NEEDED')),
    ('anim', ('ANIMSCENE::', 'TASK_PLAY_ANIM', 'SET_ANIM_SCENE', 'PLAY_ANIM')),
    ('audio', ('AUDIO::', 'SPEECH_PARAMS', 'PLAY_PED_AMBIENT_SPEECH', 'STOP_PED_SPEAKING')),
    ('ui', ('func_211', 'HUD::', 'UIFEED::', 'TEXT_LABEL', '_SET_TEXT', 'DISPLAY_')),
    ('blip', ('BLIP_',)),
    ('camera', ('CAMERA::',)),
    ('ai', ('TASK::',)),
    ('world', ('TIME::', 'WEATHER::', 'GET_RANDOM', 'SET_WEATHER', 'SET_CLOCK_TIME')),
]
ROLE_NAME = {
    'load': '资源装载/等待', 'spawn': '生成与摆放', 'cleanup': '收尾清理', 'anim': '演出',
    'audio': '语音/音效', 'ui': '提示与目标文本', 'blip': '地图标记', 'camera': '镜头',
    'ai': 'AI 行为', 'world': '世界状态', 'check': '判定/条件', 'state': '状态机',
    'data': '数据表/访问器', 'misc': '小工具', 'result': '结果结算',
}
# 结果/荣誉/奖励/控制权：出现即算"结算"
RESULT_PAT = [
    (r'\.f_4[0-9]\s*=', '写结果字段 .f_4x'),
    (r'RE_HONOR|HONOR_', '荣誉(善恶)变更'),
    (r'MONEY|REWARD|_ADD_REWARD|GIVE_', '钱/奖励'),
    (r'SET_PLAYER_CONTROL', '接管/归还玩家控制'),
    (r'IS_MISSION_|SET_MISSION_|END_MISSION', '任务标记'),
    (r'STAT_|_AWARD_|_INCREMENT_', '统计/成就'),
    (r'func_198\(', '事件入口条件组'),
]

BUCKETS = [
    ('globals', '全局区（变量与数据表）', 'skip',
     '系统列出脚本的全局变量与结构体初始化；只想知道"有哪些数据"时扫一眼，其余直接跳过'),
    ('load', '资源装载', 'skip',
     '系统请求并等待资源（剪辑集/模型/音效集/配置包），没就绪就返回 false；不是玩法'),
    ('spawn', '生成与摆放', 'core',
     '系统决定生成谁、放在哪、外观/变体怎么选——改"事件里出现什么"看这里'),
    ('driver', '主驱动 · 状态机', 'core',
     '系统每帧推进的主干：靠近→分叉→结局，所有玩法分支都在这里'),
    ('rule', '判定与前置条件', 'core',
     '系统检查触发距离、进入条件、失败/放弃条件：决定"什么时候会发生什么"'),
    ('result', '结局与结算', 'core',
     '系统写结果字段、荣誉(善恶)、钱/奖励、交还控制权：决定"玩家得到什么"'),
    ('show', '表现层（演出/语音/UI/AI/镜头/标记）', 'show',
     '系统播放演出段、bark、目标提示、地图标记、AI 行为、镜头；改表现才需要看'),
    ('aux', '辅助（小工具 / 清理 / 数据表）', 'skip',
     '系统做取值包装、清理样板、无原生的数据表；读逻辑时跳过'),
]
BUCKET_NAME = {k: n for k, n, _w, _d in BUCKETS}
BUCKET_WHAT = {k: d for k, _n, _w, d in BUCKETS}
BUCKET_WEIGHT = {k: w for k, _n, w, _d in BUCKETS}
WEIGHT_NAME = {'core': '🔴 玩法核心', 'show': '🟡 表现层', 'skip': '⚪ 可跳过'}


def beat_struct(text):
    """beat 主数据结构：被 func_198 / func_11 / func_12 / func_14 传址的那个 sLocal_*。"""
    for rx in (r'func_198\(&([su]Local_\d+)', r'func_11\(&([su]Local_\d+)',
               r'func_12\(&([su]Local_\d+)', r'func_14\(&([su]Local_\d+)'):
        m = re.search(rx, text)
        if m:
            return m.group(1)
    m = re.search(r'struct<\d+>[^;]*?\b([su]Local_\d+)\s*=', text)
    return m.group(1) if m else None


def read_lines(path):
    lines = open(path, encoding='utf-8', errors='replace').read().split('\n')
    # 与阅读器 rdr2_script_viewer.build_one 同口径：末尾换行不算一行
    if lines and lines[-1] == '':
        lines = lines[:-1]
    return lines


def find_funcs(lines):
    idx = []
    for i, ln in enumerate(lines):
        m = FUNC_DEF.match(ln.strip())
        if m:
            idx.append((i + 1, m.group(1)))
    out = []
    for k, (ln, name) in enumerate(idx):
        end = idx[k + 1][0] - 1 if k + 1 < len(idx) else len(lines)
        while end > ln and lines[end - 1].strip() in ('', '}'):
            end -= 1
        out.append({'name': name, 'from': ln, 'to': end, 'lines': end - ln + 1})
    return out


def detect_state_var(text):
    sw = Counter(re.findall(r'switch\s*\(\s*([iu]Local_\d+)\s*\)', text))
    if not sw:
        return None, {}
    best, score0 = None, -1
    detail = {}
    for var in sw:
        vals = re.findall(r'\b%s\s*=\s*(-?\d+)\s*;' % re.escape(var), text)
        score = len(vals) + len(set(vals)) * 2 + sw[var]
        detail[var] = {'assigns': len(vals), 'distinct': len(set(vals)), 'switches': sw[var], 'score': score}
        if score > score0:
            best, score0 = var, score
    return best, detail


def classify_role(body, state_var=None, is_driver=False):
    if is_driver:
        return 'state'
    if state_var and len(re.findall(r'\b%s\s*=\s*[-\d]+\s*;' % re.escape(state_var), body)) >= 2:
        return 'state'
    hits = Counter()
    for key, pats in ROLE_HINT:
        for p in pats:
            hits[key] += body.count(p)
    has_nat, has_case = bool(NAT.search(body)), len(re.findall(r'^\s*case\s+\d+\s*:', body, re.M))
    if not has_nat and not has_case:
        return 'data' if re.search(r'if \(iParam0\s*==', body) else 'misc'
    if hits:
        best = max(hits.items(), key=lambda kv: kv[1])
        if best[1] > 0:
            return best[0]
    if body.count('if (') >= 3 and re.search(r'^\s*bool\s+func_', body, re.M):
        return 'check'
    return 'misc'


def key_calls(body, limit=5):
    c = Counter()
    for ns, fn in NAT.findall(body):
        c['%s::%s' % (ns, fn)] += 1
    return ['%s×%d' % (k, v) for k, v in c.most_common(limit)]


def extract_points(body, limit=8, bstruct=None):
    pts = []
    for m in re.finditer(r'<\s*(\d+(?:\.\d+)?)f', body):
        pts.append('距离 %sm' % m.group(1))
    for m in re.finditer(r'func_30\("([A-Z0-9_]+)"\)', body):
        pts.append('语音 %s' % m.group(1))
    for m in re.finditer(r'func_211\("([A-Z0-9_]+)"', body):
        pts.append('提示 %s' % m.group(1))
    for rx, tag in RESULT_PAT:
        if rx == r'\.f_4[0-9]\s*=':
            if bstruct and re.search(r'\b%s\.f_4[0-9]\s*=' % re.escape(bstruct), body):
                pts.append('写 %s.f_4x（结局字段）' % bstruct)
            continue
        if re.search(rx, body):
            pts.append(tag)
    seen, out = set(), []
    for p in pts:
        if p not in seen:
            seen.add(p)
            out.append(p)
    return out[:limit]


def driver_cases(lines, driver, var):
    """只取主 switch 的顶层 case（跳过嵌套 switch 里的 case）。"""
    out = []
    started, depth = False, 0
    for idx in range(driver['from'] - 1, driver['to']):
        ln = lines[idx]
        if not started:
            if re.search(r'switch\s*\(\s*%s\s*\)' % re.escape(var), ln):
                started = True
            continue
        m = re.match(r'^\s*case\s+(-?\d+)\s*:', ln)
        if m and depth == 1:
            out.append((idx + 1, int(m.group(1))))
        depth += ln.count('{') - ln.count('}')
        if depth <= 0 and '}' in ln:
            break
    return out


def bucket_of(f, driver_name):
    role = f['role']
    if f['name'] == driver_name:
        return 'driver'
    if role == 'state':
        return 'driver'
    if f.get('result'):
        return 'result'
    if role == 'check':
        return 'rule'
    if role == 'spawn':
        return 'spawn'
    if role == 'load':
        return 'load'
    if role in ('anim', 'audio', 'ui', 'blip', 'camera', 'ai', 'world'):
        return 'show'
    return 'aux'


def build_beat(path):
    lines = read_lines(path)
    text = '\n'.join(lines)
    beat = os.path.splitext(os.path.basename(path))[0]
    funcs = find_funcs(lines)
    bstruct = beat_struct(text)
    state_var, sw_detail = detect_state_var(text)
    driver = None
    if state_var:
        for f in funcs:
            body = '\n'.join(lines[f['from'] - 1:f['to']])
            if re.search(r'switch\s*\(\s*%s\s*\)' % re.escape(state_var), body):
                if driver is None or f['lines'] > driver['lines']:
                    driver = f
    dname = driver['name'] if driver else None

    for f in funcs:
        body = '\n'.join(lines[f['from'] - 1:f['to']])
        f['role'] = classify_role(body, state_var, f['name'] == dname)
        f['result'] = bool(
            (bstruct and re.search(r'\b%s\.f_4[0-9]\s*=' % re.escape(bstruct), body))
            or re.search(r'RE_HONOR|HONOR_|MONEY|REWARD|SET_PLAYER_CONTROL', body))
        f['points'] = extract_points(body, bstruct=bstruct)
        f['calls'] = key_calls(body, 4)
        f['bucket'] = bucket_of(f, dname)

    # 桶汇总
    order = [k for k, _n, _w, _d in BUCKETS]
    buckets = OrderedDict()
    for k in order:
        buckets[k] = {'key': k, 'name': BUCKET_NAME[k], 'what': BUCKET_WHAT[k],
                      'weight': BUCKET_WEIGHT[k], 'lines': 0, 'funcs': [], 'points': []}
    if funcs and funcs[0]['from'] > 1:
        buckets['globals']['from'] = 1
        buckets['globals']['to'] = funcs[0]['from'] - 1
        buckets['globals']['lines'] = funcs[0]['from'] - 1
    for f in funcs:
        b = buckets[f['bucket']]
        b['lines'] += f['lines']
        b['points'] += f['points']
        if len(b['funcs']) < 400:
            b['funcs'].append({'name': f['name'], 'from': f['from'], 'to': f['to'],
                               'lines': f['lines'], 'role': ROLE_NAME.get(f['role'], f['role']),
                               'points': f['points'][:4]})
    for k, b in buckets.items():
        if 'from' not in b and b['funcs']:
            b['from'], b['to'] = b['funcs'][0]['from'], b['funcs'][-1]['to']
        b['points'] = list(OrderedDict.fromkeys(b['points']))[:8]
        b['n_funcs'] = len(b['funcs'])
        b['funcs'].sort(key=lambda x: -x['lines'])

    # 状态卡片（顶层 case）
    states = []
    if driver:
        marks = driver_cases(lines, driver, state_var)
        body = lines[driver['from'] - 1:driver['to']]
        for k, (ln, num) in enumerate(marks):
            end = marks[k + 1][0] - 1 if k + 1 < len(marks) else driver['to']
            chunk = '\n'.join(lines[ln - 1:end])
            states.append({'state': num, 'line': ln, 'to': end,
                           'what': '；'.join(extract_points(chunk, 5, bstruct)) or '（无显著调用）',
                           'calls': key_calls(chunk, 4),
                           'lines': end - ln + 1})

    core = [f for f in funcs if BUCKET_WEIGHT.get(f['bucket']) == 'core']
    show = [f for f in funcs if BUCKET_WEIGHT.get(f['bucket']) == 'show']
    skip = [f for f in funcs if BUCKET_WEIGHT.get(f['bucket']) == 'skip']
    return {
        'beat': beat, 'file': os.path.basename(path), 'lines': len(lines), 'funcs': len(funcs),
        'state_var': state_var, 'switch_detail': sw_detail.get(state_var, {}) if state_var else {},
        'driver': dname,
        'driver_lines': [driver['from'], driver['to']] if driver else None,
        'buckets': list(buckets.values()),
        'states': states,
        'core_lines': sum(f['lines'] for f in core),
        'show_lines': sum(f['lines'] for f in show),
        'skip_lines': sum(f['lines'] for f in skip),
        'core_funcs': [{'name': f['name'], 'from': f['from'], 'to': f['to'], 'lines': f['lines'],
                        'bucket': f['bucket'], 'role': ROLE_NAME.get(f['role'], f['role']),
                        'points': f['points']} for f in sorted(core, key=lambda x: -x['lines'])[:30]],
        'skip_funcs': [{'name': f['name'], 'from': f['from'], 'to': f['to'], 'lines': f['lines'],
                        'role': ROLE_NAME.get(f['role'], f['role'])}
                       for f in sorted(skip, key=lambda x: -x['lines'])[:20] if f['lines'] >= 150],
    }


def md_of(d):
    tot = max(1, d['lines'])
    L = ['# %s 玩法分块导读' % d['beat'], '',
         '`%s`｜%d 行｜%d 个函数｜状态变量 `%s`（赋值 %s 次 / %s 个不同状态）｜主驱动 `%s`（%s）' % (
             d['file'], d['lines'], d['funcs'], d['state_var'] or '-',
             d['switch_detail'].get('assigns', '-'), d['switch_detail'].get('distinct', '-'),
             d['driver'] or '-', '%d–%d' % tuple(d['driver_lines']) if d['driver_lines'] else '-'), '',
         '| 权重 | 行数 | 占比 | 怎么对待 |', '|---|---:|---:|---|',
         '| 🔴 玩法核心 | %d | %.1f%% | 必看：生成、状态机、判定、结算 |' % (d['core_lines'], 100.0 * d['core_lines'] / tot),
         '| 🟡 表现层 | %d | %.1f%% | 改演出/语音/UI/AI 才看 |' % (d['show_lines'], 100.0 * d['show_lines'] / tot),
         '| ⚪ 可跳过 | %d | %.1f%% | 装载/数据表/清理，读逻辑时直接跳过 |' % (d['skip_lines'], 100.0 * d['skip_lines'] / tot),
         '', '## 分块地图（固定 8 个语义桶）', '',
         '| 权重 | 块 | 行数 | 函数数 | 管什么 | 内容要点 |', '|---|---|---:|---:|---|---|']
    for b in d['buckets']:
        if not b['lines']:
            continue
        L.append('| %s | %s | %d | %d | %s | %s |' % (
            WEIGHT_NAME[b['weight']], b['name'], b['lines'], b['n_funcs'], b['what'],
            '、'.join(b['points'][:5]) or '—'))
    if d['states']:
        L += ['', '## 主驱动状态卡片（`%s`，%d 个顶层状态）' % (d['state_var'], len(d['states'])), '',
              '| 状态 | 行 | 在等什么 / 做什么 | 主要调用 |', '|---:|---|---|---|']
        for s in d['states']:
            L.append('| %d | %d–%d | %s | %s |' % (s['state'], s['line'], s['to'], s['what'], '、'.join(s['calls']) or '—'))
    if d['core_funcs']:
        L += ['', '## 🔴 必看的函数（按行数排序）', '', '| 函数 | 行范围 | 行数 | 桶 | 玩法要点 |', '|---|---|---:|---|---|']
        for f in d['core_funcs'][:22]:
            L.append('| `%s` | %d–%d | %d | %s | %s |' % (
                f['name'], f['from'], f['to'], f['lines'], BUCKET_NAME[f['bucket']], '、'.join(f['points'][:4]) or '—'))
    if d['skip_funcs']:
        L += ['', '## ⚪ 可以跳过的大函数（≥150 行）', '', '| 函数 | 行范围 | 行数 | 类型 |', '|---|---|---:|---|']
        for f in d['skip_funcs']:
            L.append('| `%s` | %d–%d | %d | %s |' % (f['name'], f['from'], f['to'], f['lines'], f['role']))
    L += ['', '## 阅读顺序', '',
          '1. **主驱动** `%s`：把状态卡片过一遍，这就是玩法主干（找 `switch (%s)`）；' % (
              d['driver'] or '?', d['state_var'] or '?'),
          '2. **判定与前置条件**：触发距离/前置/失败条件都在这，弄清"什么时候进入下一状态"；',
          '3. **结局与结算**：结果字段 `.f_4x`、荣誉、钱分别代表什么；',
          '4. **生成与摆放**：出现谁、什么外观；',
          '5. 🟡 表现层按需（改演出/语音/提示才进），⚪ 其余跳过。', '']
    return '\n'.join(L)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--all', action='store_true')
    ap.add_argument('--beat')
    ap.add_argument('--md', action='store_true')
    a = ap.parse_args(argv)
    os.makedirs(OUT, exist_ok=True)
    files = ([os.path.join(BEATS, a.beat + '.c')] if a.beat else
             [os.path.join(BEATS, f) for f in sorted(os.listdir(BEATS))
              if f.startswith('beat_') and f.endswith('.c')])

    allm, rows = {}, []
    for p in files:
        d = build_beat(p)
        allm[d['beat']] = d
        for b in d['buckets']:
            if not b['lines']:
                continue
            rows.append([d['beat'], b['key'], b['name'], b['weight'], b['lines'], b['n_funcs'],
                         (b.get('from'), b.get('to')), b['what'].replace('\n', ' '),
                         ','.join(f['name'] for f in b['funcs'][:6]), ' / '.join(b['points'][:4])])
        if a.md:
            with open(os.path.join(OUT, 'beat_gameplay_%s.md' % d['beat']), 'w', encoding='utf-8', newline='\n') as f:
                f.write(md_of(d))
            print('md  %-30s 状态 %2d  核心 %5.1f%%  块 %d' % (
                d['beat'], len(d['states']), 100.0 * d['core_lines'] / max(1, d['lines']),
                len([b for b in d['buckets'] if b['lines']])))
        else:
            print('%-30s %6d 行 %4d 函数  状态 %2d  核心 %4.1f%%  表现 %4.1f%%  跳过 %4.1f%%' % (
                d['beat'], d['lines'], d['funcs'], len(d['states']),
                100.0 * d['core_lines'] / max(1, d['lines']),
                100.0 * d['show_lines'] / max(1, d['lines']),
                100.0 * d['skip_lines'] / max(1, d['lines'])))
    if not a.beat:
        with open(os.path.join(OUT, 'beat_gameplay_map.json'), 'w', encoding='utf-8', newline='\n') as f:
            json.dump(allm, f, ensure_ascii=False, indent=1)
        with open(os.path.join(OUT, 'beat_gameplay_map.csv'), 'w', encoding='utf-8', newline='') as f:
            w = csv.writer(f)
            w.writerow(['beat', 'bucket', 'name', 'weight', 'lines', 'funcs', 'range', 'what', 'top_funcs', 'points'])
            w.writerows(rows)
        print('\n→ beat_gameplay_map.{json,csv}（%d beat / %d 桶行）' % (len(allm), len(rows)))
    return 0


if __name__ == '__main__':
    sys.exit(main())
