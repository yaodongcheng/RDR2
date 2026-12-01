#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""把 beat 脚本翻成"玩法策划能读懂的人话"。

不是把代码翻成中文，而是回答三件事：
    ① 这里在判断/触发什么玩法条件；
    ② 对玩家意味着什么（看得见/听得到/能不能动）；
    ③ 策划要改这个玩法，改的就是这一行。

实现：把「原语 + 上下文」映射成一句人话；无法判断语义时宁可不写。
术语黑名单：置位/测位/判标志/原语/句柄/参数/构造/投射 —— 一律不出现在输出里。

用法：
    python -X utf8 tools/rdr2_beat_storyteller.py --beat beat_injured_rider --from 2331 --to 2445
    python -X utf8 tools/rdr2_beat_storyteller.py --beat beat_injured_rider --stats
"""
import argparse
import os
import re
import sys
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rdr2_input_names import control_cn, scenario_cn, ped_flag_cn  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BEATS = os.path.join(ROOT, '大镖客2随机事件分析', '01_原材料', '01_游戏脚本')

STATE_ASSIGN = re.compile(r'^\s*([iu]Local_\d+)\s*=\s*(-?\d+)\s*;')
CASE = re.compile(r'^\s*case\s+(-?\d+)\s*:')
FLAG_SET = re.compile(r'func_16\(&?([iu]Local_\d+),\s*\(?1\s*<<\s*(\d+)\)?\)')
FLAG_SET1 = re.compile(r'func_16\(&?([iu]Local_\d+),\s*(\d+)\)')
FLAG_TEST = re.compile(r'func_21\(([iu]Local_\d+),\s*\(?1\s*<<\s*(\d+)\)?\)')
FLAG_TEST1 = re.compile(r'func_21\(([iu]Local_\d+),\s*(\d+)\)')
SPEECH = re.compile(r'func_3[01]\([^;]*?func_30\("([A-Z0-9_]+)"\)')
SPEECH_ARGS = re.compile(r'func_3[01]\(\s*([^,]+),\s*([^,]+),\s*(?:func_30\("([A-Z0-9_]+)"\)|"([A-Z0-9_]+)")')
PROMPT = re.compile(r'func_211\("([A-Z0-9_]+)"')
DIST = re.compile(r'func_(?:186|26)\(([^,]+),\s*([^,]+),[^)]*\)\s*([<>]=?)\s*(\d+(?:\.\d+)?)f')
TIMER = re.compile(r'func_33\(&([iu]Local_\d+)\)\s*([<>]=?)\s*(\d+(?:\.\d+)?)f')

# 语音标签 → 策划语言（截肢男/通用救命类）
BARK = {
    'CRY_OUT': '喊救命（"求你……帮帮我"）',
    'CRY_OUT_A': '喊救命（第一次）',
    'DOCTOR': '跟医生搭话',
    'LOITER_A': '催促玩家（等太久了）',
    'DONT_LEAVE': '哀求玩家别丢下他',
    'DONT_LEAVE_B': '哀求玩家别丢下他（第二次）',
    'RIDER_DIES': '伤者咽气（死亡念白）',
    'AGGRO': '转为敌对（开骂/威胁）',
    'RIDER_FALLS': '摔倒时的痛呼',
    'LET_HIM_REST': '说"让他安息"',
    'YOUVE_DONE': '收尾道别',
    'THANKS': '道谢',
    'WHAT_HAPPENED': '问"出什么事了"',
    'WHAT_DID_I_DO': '问"我做了什么"',
    'GROANS_A': '呻吟（A）',
    'GROANS_B': '呻吟（B）',
    'HORSE_POS': '对马说（正向）',
    'HORSE_NEG': '对马说（负向）',
    'CALLOUT_POS': '喊话（正向）',
    'CALLOUT_NEG': '喊话（负向）',
    'TOO_SLOW': '嫌玩家太慢',
    'MY_ARM': '提到自己的胳膊（截肢线）',
    'DOC_BUSY': '医生说"正忙"',
    'BROUGHT_RIDER': '把伤者送到时的招呼',
    'RIDING_C': '骑乘时的话（C）',
}

# 屏幕提示/目标文本 → 策划语言
PROMPT_CN = {
    'RE_IR_OBJ_CHAIR': '屏幕目标：把他放到椅子上',
    'RE_IR_OBJ_GO_TO_DOC': '屏幕目标：送他去圣丹尼斯的医生那里',
    'RE_IR_OBJ_DOCTOR': '地图标记名："医生"',
    'RE_INTER_STRANGER': '地图标记名："陌生人"',
    'RE_HONOR_REFUSED_HELP': '荣誉提示："拒绝帮助"（扣荣誉）',
}


# 语音 → (已经发生的说法, 还没发生的说法)
BARK_STATE = {
    'CRY_OUT': ('喊过救命', '还没喊过救命'), 'CRY_OUT_A': ('喊过救命', '还没喊过救命'),
    'DOCTOR': ('跟医生搭过话', '还没跟医生搭上话'),
    'LOITER_A': ('催过玩家', '还没催过玩家'),
    'DONT_LEAVE': ('求过玩家别丢下他', '还没求过玩家'),
    'DONT_LEAVE_B': ('再求过一次', '还没再求'),
    'RIDER_DIES': ('伤者已经死了', '伤者还活着'),
    'AGGRO': ('已经翻脸', '还没翻脸'),
    'RIDER_FALLS': ('摔过一次', '还没摔过'),
    'LET_HIM_REST': ('说过让他安息', '还没说让他安息'),
    'YOUVE_DONE': ('道过别', '还没道别'),
    'THANKS': ('道过谢', '还没道谢'),
    'MY_ARM': ('提过自己的胳膊', '还没提胳膊'),
}


def bark_state(tag):
    return BARK_STATE.get(tag, ('说过「%s」' % tag, '还没说过「%s」' % tag))


def bark_cn(tag):
    return BARK.get(tag) or ('一句念白（%s）' % tag)


def prompt_cn(tag):
    return PROMPT_CN.get(tag) or ('屏幕提示（%s）' % tag)


PBL_SHORT = {3: 'DIA_01', 4: 'DIA_02', 5: 'DIA_03', 6: 'DIA_04', 7: 'DIA_05', 8: 'DIA_06',
             9: 'SURGERY_DROPOFF', 13: 'BRKOUT_STOOL', 17: 'BRKOUT_SAW', 18: 'BRKOUT_BANDAGE',
             20: 'BRKOUT_DEAD'}


def _near_action(lines, i, span=12):
    """在置位行 ±span 内找"最具体的那件事"，返回 (标签, 距离)。"""
    best = None
    for k in range(0, span + 1):
        for j in (i - k, i + k) if k else (i,):
            if j < 0 or j >= len(lines):
                continue
            w = lines[j]
            m = re.search(r'SET_ANIM_SCENE_PLAY_LIST\([^,]+,\s*sLocal_311\[(\d+)\]', w)
            if m:
                n = int(m.group(1))
                lab = '演出段 %s 已播' % PBL_SHORT.get(n, '#%d' % n)
                return (lab, '演出段 %s 还没播' % PBL_SHORT.get(n, '#%d' % n)), k
            if 'CREATE_OBJECT' in w or 'func_219(' in w:
                return ('道具已经摆出来', '道具还没摆出来'), k
            if 'RE_HONOR' in w or 'HONOR' in w:
                return ('已经扣过荣誉', '还没扣荣誉'), k
            m2 = SPEECH.search(w)
            if m2:
                return bark_state(m2.group(1)), k
            if PROMPT.search(w):
                return ('已经给过目标提示', '还没给目标提示'), k
            if 'TASK_CARRIABLE' in w:
                return ('已经能把他背起来', '还不能背起他'), k
            if 'BLIP_ADD' in w or 'func_212(' in w:
                return ('已经加过地图标记', '还没加地图标记'), k
            if 'IS_MAP_ENTITY_PINNED' in w:
                return ('演出场景已经就绪', '演出场景还没就绪'), k
            if 'SET_PLAYER_CONTROL' in w:
                return ('已经交还操作', '还没交还操作'), k
    return None, None


def build_flag_meanings(lines):
    out = {}
    for i, ln in enumerate(lines):
        m = FLAG_SET.search(ln) or FLAG_SET1.search(ln)
        if not m:
            continue
        key = (m.group(1), int(m.group(2)))
        if key in out:
            continue
        pair, _d = _near_action(lines, i)
        out[key] = pair
    return out


def build_entity_kinds(lines):
    """变量 → 'object' / 'ped' / None：看它是被 CREATE_OBJECT 还是 CREATE_PED 写出来的。"""
    kinds = {}
    for ln in lines:
        for m in re.finditer(r'([iufbs]Local_\d+)\s*=\s*func_219\(', ln):
            kinds[m.group(1)] = 'object'
        for m in re.finditer(r'CREATE_OBJECT\([^;]*?&([iufbs]Local_\d+)', ln):
            kinds[m.group(1)] = 'object'
        for m in re.finditer(r'CREATE_PED\([^;]*?&([iufbs]Local_\d+)', ln):
            kinds[m.group(1)] = 'ped'
    return kinds


def map_case_switches(lines):
    """返回 {行号: 它直属的 switch 表达式}；按花括号深度判断，嵌套 switch 不会串。"""
    out = {}
    stack = []           # [[expr, body_depth or None]]
    depth = 0
    for i, ln in enumerate(lines):
        code = ln.strip()
        delta = code.count('{') - code.count('}')
        m = re.search(r'switch\s*\((.+?)\)\s*$', code)
        if m:
            stack.append([m.group(1).strip(), None])
            depth += delta
            if delta > 0:
                stack[-1][1] = depth
            continue
        depth += delta
        while stack and stack[-1][1] is not None and depth < stack[-1][1]:
            stack.pop()
        if stack and stack[-1][1] is None and depth > 0:
            stack[-1][1] = depth
        if stack and CASE.match(code) and depth == stack[-1][1]:
            out[i + 1] = stack[-1][0]
    return out


def build_state_names(lines, state_var, cases):
    """给每个状态一句"在等/在做什么"：取该 case 里最显眼的一句。"""
    names = {}
    if not cases:
        return names
    for k, (ln, num) in enumerate(cases):
        end = cases[k + 1][0] - 1 if k + 1 < len(cases) else len(lines)
        chunk = '\n'.join(lines[ln - 1:end])
        bits = []
        sp = SPEECH.search(chunk)
        if sp:
            bits.append(bark_cn(sp.group(1)))
        pr = PROMPT.search(chunk)
        if pr:
            bits.append(prompt_cn(pr.group(1)))
        d = DIST.search(chunk)
        if d:
            bits.append('玩家进入 %s 米' % d.group(4).rstrip('0').rstrip('.'))
        if 'TASK_CARRIABLE' in chunk:
            bits.append('把他转成可背起')
        if 'ANIMSCENE::SET_ANIM_SCENE_PLAY_LIST' in chunk:
            m = re.search(r'sLocal_311\[(\d+)\]', chunk)
            bits.append('切演出段%s' % (' %d' % int(m.group(1)) if m else ''))
        if 'SET_PLAYER_CONTROL' in chunk:
            bits.append('交还/夺走操作')
        if 'TASK_PLAY_ANIM' in chunk:
            bits.append('播动画')
        if 'HAS_ANIM_EVENT_FIRED' in chunk:
            bits.append('等关键动作')
        jumps = set(re.findall(r'\b%s\s*=\s*(-?\d+)\s*;' % (state_var or 'iLocal_0'), chunk))
        if len(jumps) >= 2:
            bits.insert(0, '分叉（%d 条后续）' % len(jumps))
        if not bits:
            if 'TASK_PLACE_CARRIED' in chunk or 'DETACH_CARRIABLE' in chunk:
                bits = ['把他放下/让他倒地']
            elif 'func_203(' in chunk:
                bits = ['短暂等待（过场节拍）']
            else:
                bits = ['过渡']
        if k == len(cases) - 1 and re.search(r'REMOVE_ANIM_SCENE_ENTITY|DELETE_OBJECT|FREEZE_ENTITY_POSITION', chunk):
            bits = ['收尾：说完最后几句、拆演出、清标记']
            names[num] = '；'.join(bits)
            continue
        if re.search(r'\.f_4[0-9]\s*=', chunk):
            bits.append('写结局')
        names[num] = '；'.join(bits[:3])
    return names




NATIVE_VERB = [
    ('ANIMSCENE::SET_ANIM_SCENE_PLAY_LIST', '切一段演出'),
    ('ANIMSCENE::SET_ANIM_SCENE_ENTITY', '把角色/道具绑到演出位'),
    ('CREATE_OBJECT', '摆出道具'),
    ('CREATE_PED', '生成人物'),
    ('SET_ENTITY_COORDS', '把人/物摆到指定位置'),
    ('TASK_CARRIABLE', '把他变成可背起'),
    ('SET_PLAYER_CONTROL', '接管或交还玩家操作'),
    ('BLIP_ADD_FOR_ENTITY|BLIP_ADD_FOR_COORDS|BLIP_ADD_FOR_RADIUS', '加地图标记（样式见括号里的名字）'),
    ('BLIP_ADD', '加地图标记'),
    ('func_211', '设屏幕目标'),
    ('func_31', '让他说一句话'),
    ('func_34(', '清掉屏幕提示'),
    ('AUDIO::', '处理声音'),
    ('TASK_PLAY_ANIM', '播动画'),
    ('FREEZE_ENTITY_POSITION', '把人定住/放开'),
    ('DELETE_OBJECT', '删掉道具'),
]


def build_func_verbs(lines, funcs):
    """每个本地函数一句话：它（或它调用的东西）主要在做什么。递归深度 ≤3。"""
    ranges = {name: (a, b) for name, a, b in funcs}
    bodies = {name: '\n'.join(lines[a - 1:b]) for name, a, b in funcs}

    def own_verb(name):
        body = bodies.get(name, '')
        for pat, verb in NATIVE_VERB:
            if pat in body:
                return verb
        return None

    memo = {}

    def resolve(name, depth=0):
        if name in memo:
            return memo[name]
        v = own_verb(name)
        if v or depth >= 3:
            memo[name] = v
            return v
        for callee in re.findall(r'\b(func_\d+)\s*\(', bodies.get(name, '')):
            if callee == name or callee not in bodies:
                continue
            v2 = resolve(callee, depth + 1)
            if v2:
                memo[name] = v2
                return v2
        memo[name] = None
        return None

    return {name: resolve(name) for name in bodies}



# 条件类原语 → (成立时怎么说, 不成立时怎么说)；{S} = 主语
ASK2 = [
    ('DOES_ENTITY_EXIST', '{S}已经在场', '{S}还没出现'),
    ('IS_ENTITY_DEAD', '{S}已经死了', '{S}还活着'),
    ('IS_PED_INJURED', '{S}受了伤', '{S}没受伤'),
    ('IS_PED_RAGDOLL', '{S}倒在地上', '{S}站着'),
    ('IS_PED_HUMAN', '{S}是人', '{S}不是人'),
    ('IS_ENTITY_A_PED', '{S}是个人', '{S}是个物'),
    ('IS_BIT_SET', '这个开关开着', '这个开关没开'),
    ('IS_STRING_NULL_OR_EMPTY', '文本是空的', '文本有内容'),
    ('DECOR_EXIST_ON', '这个标记存在', '这个标记不存在'),
    ('HAS_ENTITY_CLEAR_LOS', '能直接看见{S}', '看不见{S}'),
    ('IS_TARGET_PED_IN_PERCEPTION_AREA', '{S}发现了玩家', '{S}没发现玩家'),
    ('DOES_BLIP_EXIST', '地图标记还在', '地图标记已经没了'),
    ('DOES_VOLUME_EXIST', '这片区域还在', '这片区域没了'),
    ('IS_PED_ON_MOUNT', '{S}在马上', '{S}没在马上'),
    ('IS_PED_IN_ANY_VEHICLE', '{S}在车里', '{S}没在车里'),
    ('IS_ENTITY_IN_WATER', '{S}在水里', '{S}不在水里'),
    ('IS_ENTITY_ON_FIRE', '{S}身上着火', '{S}没着火'),
    ('IS_ANY_SPEECH_PLAYING', '还有话没说完', '已经没人在说话'),
    ('IS_ANIM_SCENE_RUNNING', '演出正在跑', '演出没在跑'),
    ('IS_ANIM_SCENE_LOADED', '演出已经加载好', '演出还没加载好'),
    ('IS_ENTITY_PLAYING_ANIM', '{S}正在播这段动画', '{S}没在播这段动画'),
    ('IS_ENTITY_PLAYING_ANIM_SCENE', '{S}正在这段演出里', '{S}不在演出里'),
    ('IS_PED_USING_SCENARIO', '{S}正在用这个场景点', '{S}没在用场景点'),
    ('GET_DISTANCE_BETWEEN_COORDS', '两点之间量了距离', '量不出距离'),
]

# 动作类原语 → 策划能懂的"做什么"
ACT = [
    ('SET_PED_CONFIG_FLAG', '改他的行为开关（比如能不能被打、会不会跑）'),
    ('SET_PED_RESET_FLAG', '临时改他的行为（每帧重置的那种）'),
    ('DISABLE_CONTROL_ACTION[^;]*false', '恢复玩家的这个操作'),
    ('DISABLE_CONTROL_ACTION', '暂时屏蔽玩家的某个操作'),
    ('GET_ENTITY_COORDS', '取他的位置'),
    ('GET_GAME_TIMER', '取当前时间（做冷却用）'),
    ('PLAY_PED_AMBIENT_SPEECH', '说一句话'),
    ('STOP_PED_SPEAKING', '打断正在说的话'),
    ('CREATE_OBJECT', '摆出道具'),
    ('CREATE_PED', '生成人物'),
    ('DELETE_OBJECT', '删掉道具'),
    ('DELETE_PED', '删掉人物'),
    ('SET_ENTITY_COORDS', '把人/物摆到指定位置'),
    ('SET_ENTITY_HEADING', '让人/物面向某个方向'),
    ('FREEZE_ENTITY_POSITION', '把人定住 / 放开'),
    ('SET_ENTITY_NO_COLLISION_ENTITY', '让两个东西不互相撞'),
    ('SET_BIT|CLEAR_BIT', '把某件事记成已完成 / 未完成（世界状态位）'),
    ('IS_BIT_SET', '查某件事是不是已经完成（世界状态位）'),
    ('ACTIVATE_PHYSICS', '让物体按物理掉/滚动'),
    ('BLIP_ADD', '加地图标记'),
    ('REMOVE_BLIP', '删地图标记'),
    ('SET_ANIM_SCENE_PLAY_LIST', '切一段演出'),
    ('SET_ANIM_SCENE_ENTITY', '把角色/道具绑到演出位'),
    ('REQUEST_ANIM_SCENE_PLAY_LIST', '预加载演出段（防卡顿）'),
    ('HAS_ANIM_EVENT_FIRED', '等动作做到关键那一下'),
    ('TASK_PLAY_ANIM', '播一段动画'),
    ('TASK_CARRIABLE', '把他变成可以背起'),
    ('TASK_PLACE_CARRIED_ENTITY_AT_COORD', '把背着的人放下'),
    ('TASK_FOLLOW_NAV_MESH_TO_COORD', '让他走到某个点'),
    ('TASK_FLEE', '让他逃跑'),
    ('SET_PLAYER_CONTROL', '接管 / 交还玩家操作'),
    ('GIVE_WEAPON', '给他武器'),
    ('SET_MODEL_AS_NO_LONGER_NEEDED', '释放模型占用'),
    ('SET_BLOCKING_OF_NON_TEMPORARY_EVENTS', '让路人别来打扰'),
    ('STOP_CURRENT_PLAYING', '停掉正在放的声音'),
    ('ADD_ARMOUR', '加护甲'),
    ('SET_PED_KEEP_TASK', '让他保持当前行为'),
    ('CLEAR_PED_TASKS', '清掉他身上的行为'),
    ('SET_PED_SHOULD_PLAY_FLEE_SCENARIO_EXIT', '让他做出"要逃"的收场'),
]


def match_table(code, table):
    for pat, text in table:
        if pat in code:
            return text
    return None


PLAYER_SPEECH = {
    'TOO_SLOW': '对伤者说「你太慢了」',
    'DOCTOR': '喊「医生在那边」',
    'CALLOUT_POS': '正向喊话（让伤者知道位置）',
    'CALLOUT_NEG': '负向喊话（不太客气）',
}


def actor_name(x, ctx):
    """变量 → 人话里的角色；roles 来自 rdr2_beat_roles。"""
    roles = ctx.get('roles') or {}
    key = x.strip()
    for k in (key, re.sub(r'\[\d+\]$', '', key), key.split('.')[0]):
        if k in roles:
            return roles[k][0]
    if 'Global_35' in x:
        return '玩家'
    if x.startswith('vLocal_'):
        return '事件点'
    if re.match(r'[iufbs]Local_', x):
        return '他'
    return '对方'


def storytell_line(code, ctx):
    """返回一句人话，或 None。ctx: {flag, state_var, states, cases, is_case}"""
    # 状态跳转
    m = STATE_ASSIGN.match(code)
    if m and m.group(1) == ctx.get('state_var'):
        num = m.group(2)
        nm = ctx['states'].get(int(num))
        return '把下一步的分支号记成 %s%s（后面按第 %s 段走）' % (num, '：%s' % nm if nm else '', num)
    # case：先看它属于哪个 switch
    m = CASE.match(code)
    if m:
        num = int(m.group(1))
        owner = ctx.get('case_switch', {}).get(ctx.get('lineno'))
        if owner and owner != ctx.get('state_var'):
            if 'func_15' in owner:
                return '摆放点/变体 %d%s' % (num, '（另一条支线）' if num else '')
            return '分支 %d（按 %s 分）' % (num, owner)
        nm = ctx['states'].get(num)
        return '状态 %d%s' % (num, '：%s' % nm if nm else '')
    # 说话
    m = SPEECH.search(code)
    if m:
        tag = m.group(1)
        txt = bark_cn(tag)
        ma = SPEECH_ARGS.search(code)
        if ma:
            spk = actor_name(ma.group(1), ctx)
            if spk == '玩家':
                return '玩家%s（没有字幕）' % PLAYER_SPEECH.get(tag, '说「%s」' % tag)
            return '%s%s（没有字幕）' % (spk, txt)
        pre = '' if txt[0] in '伤对玩' else '他'
        return '%s%s（没有字幕）' % (pre, txt)
    # 说话（字面语音名，没有 func_30 包装）——别再走到下面当"屏幕提示"
    m = re.search(r'func_31\(\s*([^,]+),\s*([^,]+),\s*"([A-Z0-9_]+)"', code)
    if m:
        who = actor_name(m.group(1), ctx)
        return '%s说「%s」（语音名，无字幕）' % (who, m.group(3))
    mre_ = re.search(r'"(RE_[A-Z0-9_]+)"', code)
    if mre_ and 'func_211' not in code and 'func_31(' not in code:
        return prompt_cn(mre_.group(1))
    # 屏幕提示
    m = PROMPT.search(code)
    if m:
        return prompt_cn(m.group(1))
    # 旗标
    tests = list(FLAG_TEST.finditer(code)) + list(FLAG_TEST1.finditer(code))
    if tests:
        parts = []
        for m in tests[:3]:
            key = (m.group(1), int(m.group(2)))
            pair = ctx['flags'].get(key)
            before = code[max(0, m.start() - 3):m.start()]
            neg = '!' in before
            if pair:
                parts.append(pair[1] if neg else pair[0])
        parts = list(dict.fromkeys(parts))
        if not parts:
            return None
        if len(parts) == 1:
            return '如果' + parts[0]
        return '如果' + '，而且'.join(parts)
    sets = list(FLAG_SET.finditer(code)) + list(FLAG_SET1.finditer(code))
    if sets:
        m = sets[0]
        pair = ctx['flags'].get((m.group(1), int(m.group(2))))
        return ('记下：' + pair[0]) if pair else None

    # 人物配置开关：把 PCF_* 名字说清楚，别只写"改行为"
    m = re.match(r'(SET_PED_CONFIG_FLAG|SET_PED_RESET_FLAG)\(([^,]+),\s*(\d+)\s*/\*\s*([A-Z0-9_]+)\s*\*/,?\s*(true|false)\)', code)
    if m:
        fn, ped, num, flag, val = m.groups()
        pre = '这一帧给' if fn == 'SET_PED_RESET_FLAG' else '给'
        return '%s%s%s「%s」' % (pre, actor_name(ped, ctx),
                                '打开' if val == 'true' else '关闭', ped_flag_cn(flag))
    # 屏蔽/恢复玩家的某个按键：把 INPUT_* 说清楚，别只写"某个操作"
    m = re.match(r'PAD::(DISABLE|ENABLE)_CONTROL_ACTION\(\s*\d+\s*,\s*joaat\("([A-Z0-9_]+)"\)'
                 r'(?:\s*/\*\s*GXT:\s*([^*]+?)\s*\*/)?\s*,\s*(true|false)\)', code)
    if m:
        fn, tag, gxt, val = m.groups()
        disabled = (fn == 'DISABLE' and val == 'true') or (fn == 'ENABLE' and val == 'false')
        return '%s玩家的「%s」操作' % ('屏蔽' if disabled else '恢复', control_cn(tag, gxt or ''))
    # 场景点开关：把 RANSACK_* / 道具名说清楚
    m = re.match(r'TASK::SET_SCENARIO_TYPE_ENABLED\("([^"]+)",\s*(true|false)\)', code)
    if m:
        return '%s场景点「%s」' % ('开启' if m.group(2) == 'true' else '关闭', scenario_cn(m.group(1)))
    # 距离
    m = DIST.search(code)
    if m:
        a, b = m.group(1).strip(), m.group(2).strip()
        op, val = m.group(3), m.group(4)
        v = val.rstrip('0').rstrip('.') if '.' in val else val

        return '%s离%s %s %s 米' % (actor_name(a, ctx), actor_name(b, ctx),
                                    '不到' if op == '<' else '超过', v)
    # 计时
    m = TIMER.search(code)
    if m:
        return '已经等了 %s %s 秒' % ('超过' if m.group(2) == '>' else '不到', m.group(3))
    # 条件：这一行在问什么
    if re.match(r'^(?:else\s+)?if\s*\(', code):
        neg = bool(re.search(r'!\s*[A-Z][A-Z0-9_]*::', code))
        subj = '他'
        mv = re.search(r'\((\w+)', code)
        if mv:
            kind = (ctx.get('kinds') or {}).get(mv.group(1))
            if kind == 'object':
                subj = '这件道具'
            elif '860[1]' in code:
                subj = '他的马'
        hit = None
        for pat, yes, no in ASK2:
            if pat in code:
                # 取反要按“这个谓词自己”判断：同一行里别的 `!` 不能把本谓词的极性带反。
                neg_pat = bool(re.search(r'!\s*(?:[A-Z][A-Z0-9_]*::)?' + re.escape(pat) + r'\s*\(', code))
                hit = (yes, no, neg_pat)
                break
        if hit:
            return '如果' + (hit[1] if hit[2] else hit[0]).replace('{S}', subj)
    act = match_table(code, ACT)
    if act:
        return act
    # 交互/任务
    mtask = re.search(r'\bTASK::(TASK_[A-Z0-9_]+|OPEN_SEQUENCE_TASK|CLOSE_SEQUENCE_TASK|CLEAR_SEQUENCE_TASK)', code)
    if mtask:
        from rdr2_beat_funcs import VERB
        for rx, phrase in VERB:
            if re.search(rx, code):
                return phrase
        return None
    if 'TASK_CARRIABLE' in code:
        return '把他变成"可以背起"（玩家能扛走）'
    if 'TASK_PLACE_CARRIED_ENTITY_AT_COORD' in code:
        return '把背着的人放下'
    if 'SET_PLAYER_CONTROL' in code:
        return '夺走玩家操作（放演出）' if 'false' in code else '把操作还给玩家'
    if 'SET_PED_RESET_FLAG' in code and ', 12' in code:
        return '别让他被撞飞（关掉刚体推挤）'
    if 'ANIMSCENE::SET_ANIM_SCENE_PLAY_LIST' in code:
        m = re.search(r'sLocal_311\[(\d+)\]', code)
        return '切到演出段%s' % (' %d' % int(m.group(1)) if m else '')
    if 'ANIMSCENE::SET_ANIM_SCENE_ENTITY' in code:
        m = re.search(r'"([^"]+)"', code)
        return '把%s绑到演出位%s' % ('角色' if 'uLocal_860' in code else '道具', ('「%s」' % m.group(1)) if m else '')
    if 'HAS_ANIM_EVENT_FIRED' in code:
        return '等动画里的关键帧（动作做到那一下）'
    if 'IS_PED_RAGDOLL' in code:
        return '他是否被打倒在地'
    if 'FREEZE_ENTITY_POSITION' in code:
        return '把他定住/放开'
    if 'BLIP_ADD' in code:
        return '给他加地图标记'
    if 'BLIP' in code and ('REMOVE' in code or 'func_29' in code):
        return '把地图标记删掉'
    if 'IS_ANY_SPEECH_PLAYING' in code:
        return '等他把这句话说完'
    if 'STOP_PED_SPEAKING' in code:
        return '打断正在说的话'
    if 'func_22(' in code:
        m22b = re.search(r'func_22\(\s*([\w\[\]\.]+)', code)
        argb = m22b.group(1) if m22b else ''
        if argb.endswith('_860[0]') or argb.endswith('_860[1]') or argb in (ctx.get('kinds') or {}):
            return '他还在场（没消失）' if not argb.endswith('_860[1]') else '他的马还在'
        return None
    if 'func_34(0)' in code:
        return '清掉屏幕上的提示'
    if 'CREATE_PED' in code:
        return '生成人物'
    if 'CREATE_OBJECT' in code:
        return '摆出道具'
    if 'TASK_PLAY_ANIM' in code:
        return '让他播一段动画（倒地/待机这类）'
    if 'func_195(' in code:
        return '让他做一个动作/表情反应'
    if re.search(r'func_36\(&', code):
        return '开始计时（冷却/延迟）'
    if re.search(r'func_33\(&', code):
        return '看看时间到了没有'
    m22 = re.search(r'!?\s*func_22\(\s*([\w\[\]\.]+)', code)
    if m22:
        arg = m22.group(1)
        known = arg.endswith('_860[0]') or arg.endswith('_860[1]') or (arg in (ctx.get('kinds') or {}))
        if not known:
            return None            # 不知道这个参数是谁，就别硬说"他还在场"
        neg = '!' in code[max(0, m22.start() - 2):m22.start() + 1]
        if arg.endswith('_860[1]'):
            return '他的马已经不在了' if neg else '他的马还在'
        return '他已经不在了' if neg else '他还在场（没消失）'
    mde = re.search(r'DOES_ENTITY_EXIST\(([iufbs]Local_\d+)', code)
    if mde:
        kind = (ctx.get('kinds') or {}).get(mde.group(1))
        if kind == 'object':
            return '这件道具还没摆出来' if '!' in code else '道具已经摆好'
        return '他已经不在了' if '!' in code else '他还在场'
    m = re.match(r'^(?:[\w\[\]\.]+\s*=\s*)?(func_\d+)\s*\((.*)\)\s*;?$', code)
    if m:
        from rdr2_beat_funcs import describe
        txt = describe(ctx.get('funcinfo') or {}, m.group(1), m.group(2))
        if txt and '还在不在' in txt:
            alias = ((ctx.get('names') or {}).get('funcs') or {}).get(m.group(1))
            if alias:
                return '系统' + alias
        if txt:
            return txt
        verb = ctx.get('func_verbs', {}).get(m.group(1))
        if verb:
            return '这一步在' + verb
        n = ctx.get('lineno', 0)
        starts = [ln for ln, _num in (ctx.get('cases') or [])]
        if any(0 <= n - ln <= 2 for ln in starts):
            return '这一状态的开场准备（摆位置 / 初始化）'
        return None
    return None


def make_ctx(lines):
    """把"状态变量 / 旗标含义 / 状态名 / case 归属"算好，供逐行翻译使用。"""
    text = '\n'.join(lines)
    sw = Counter(re.findall(r'switch\s*\(\s*([iu]Local_\d+)\s*\)', text))
    state_var = max(sw, key=lambda v: len(re.findall(r'\b%s\s*=\s*\d+\s*;' % v, text))) if sw else None
    cases = []
    if state_var:
        started = depth = 0
        for i, ln in enumerate(lines):
            if not started:
                if re.search(r'switch\s*\(\s*%s\s*\)' % state_var, ln):
                    started, depth = 1, 0
                continue
            m = CASE.match(ln)
            if m and depth == 1:
                cases.append((i + 1, int(m.group(1))))
            depth += ln.count('{') - ln.count('}')
            if depth <= 0 and '}' in ln:
                break
    funcs = []
    for _i, _ln in enumerate(lines):
        _m = re.match(r'^\s*(?:[\w\*\s]+?)\b(func_\d+)\s*\([^;]*\)\s*$', _ln.strip())
        if _m:
            funcs.append((_m.group(1), _i + 1, 0))
    for _k in range(len(funcs) - 1):
        funcs[_k] = (funcs[_k][0], funcs[_k][1], funcs[_k + 1][1] - 1)
    if funcs:
        funcs[-1] = (funcs[-1][0], funcs[-1][1], len(lines))
    ctx = {'state_var': state_var,
           'flags': build_flag_meanings(lines),
           'kinds': build_entity_kinds(lines),
           'case_switch': map_case_switches(lines),
           'states': build_state_names(lines, state_var, cases), 'cases': cases}

    return ctx


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--beat', required=True)
    ap.add_argument('--from', dest='frm', type=int, default=0)
    ap.add_argument('--to', dest='to', type=int, default=0)
    ap.add_argument('--stats', action='store_true')
    a = ap.parse_args(argv)
    lines = open(os.path.join(BEATS, a.beat + '.c'), encoding='utf-8', errors='replace').read().split('\n')
    text = '\n'.join(lines)

    ctx = make_ctx(lines)

    hit = Counter()
    out = []
    for i, ln in enumerate(lines, 1):
        if a.frm and not (a.frm <= i <= a.to):
            continue
        code = ln.strip()
        if not code:
            continue
        ctx['lineno'] = i
        s = storytell_line(code, ctx)
        if s:
            hit['ok'] += 1
            out.append('%5d  %-70s  → %s' % (i, code[:68], s))
        else:
            hit['miss'] += 1
    if a.stats:
        print('人话覆盖：%d / %d 行（%.0f%%）' % (hit['ok'], hit['ok'] + hit['miss'],
                                         100.0 * hit['ok'] / max(1, hit['ok'] + hit['miss'])))
        return 0
    print('\n'.join(out))
    return 0


if __name__ == '__main__':
    sys.exit(main())
