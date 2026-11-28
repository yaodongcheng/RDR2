#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""给 beat 脚本里的每个本地函数写一句"这一步在干什么"，并推断参数含义。

思路：不猜语义，只做归纳——
    · 函数体里调用哪类原语 → 一句话动词（演出 / 标记 / 声音 / 任务 / 玩家操作 …）；
    · 参数被传给谁 → 参数含义（房间号 / 对象 / 位置 / 台词 / 进度位 …）；
    · 只调用别的本地函数 → 递归取第一个有说法的（深度 ≤3）。

用法：
    python -X utf8 tools/rdr2_beat_funcs.py --beat beat_injured_rider --show 20
"""
import argparse
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BEATS = os.path.join(ROOT, '大镖客2随机事件分析', '01_原材料', '01_游戏脚本')

# 原语 → 一句话（按优先级从上到下：先具体动作，再泛化的"记下/检查"）
VERB = [
    (r'ANIMSCENE::SET_ANIM_SCENE_PLAY_LIST', '切一段演出'),
    (r'ANIMSCENE::REQUEST_ANIM_SCENE_PLAY_LIST', '预加载演出段'),
    (r'ANIMSCENE::SET_ANIM_SCENE_(ENTITY|BOOL|FLOAT|INT)', '调演出的站位/开关'),
    (r'ANIMSCENE::', '操作演出'),
    (r'func_31\s*\(', '让某人说一句话'),
    (r'func_211\s*\(', '设屏幕目标'),
    (r'func_34\s*\(', '清屏幕提示'),
    (r'func_212\s*\(|BLIP_ADD|SET_BLIP', '加地图标记'),
    (r'func_29\s*\(', '删地图标记'),
    (r'REMOVE_SHOCKING_EVENT', '清掉之前的"震撼事件"（让围观路人散去）'),
    (r'ADD_SHOCKING_EVENT', '制造一个"震撼事件"（把路人吸引过来）'),
    (r'EVENT::', '制造一个"震撼事件"（把路人吸引过来）'),
    (r'ENABLE_CONTROL_ACTION', '恢复玩家的某些按键'),
    (r'PAD::DISABLE_CONTROL_ACTION', '屏蔽玩家的某些按键'),
    (r'SET_PLAYER_CONTROL', '接管/交还玩家操作'),
    (r'func_36\s*\(', '开始一个计时'),
    (r'func_173\s*\(', '把计时清零'),
    (r'CREATE_PED', '生成人物'),
    (r'CREATE_OBJECT', '摆出道具'),
    (r'DELETE_OBJECT|DELETE_PED', '删掉道具/人物'),
    (r'TASK::TASK_CARRIABLE', '把伤者变成可背起'),
    (r'TASK::TASK_PLACE_CARRIED', '把背着的人放下'),
    (r'TASK::TASK_FLEE|SCRIPT_TASK_FLEE', '让人逃跑'),
    (r'TASK::TASK_FOLLOW|TASK_GO_STRAIGHT', '让人走到某处'),
    (r'TASK::TASK_PLAY_ANIM', '播一段动画'),
    (r'TASK::TASK_USE_NEAREST_SCENARIO|SET_SCENARIO_TYPE', '安排场景点动作'),
    (r'TASK::OPEN_SEQUENCE_TASK', '开始排一串动作'),
    (r'TASK::CLOSE_SEQUENCE_TASK|CLEAR_SEQUENCE_TASK', '结束这串动作'),
    (r'TASK::TASK_GO_TO_ENTITY|TASK_GO_TO_COORD|TASK_FOLLOW_NAV_MESH', '让他走向目标'),
    (r'TASK::TASK_COMBAT_PED|TASK_COMBAT', '让他打起来'),
    (r'TASK::TASK_SWAP_WEAPON|SET_CURRENT_PED_WEAPON', '换武器'),
    (r'TASK::TASK_ENTER_VEHICLE', '上车'),
    (r'TASK::TASK_LEAVE_VEHICLE', '下车'),
    (r'TASK::TASK_MOUNT', '上马'),
    (r'TASK::TASK_DISMOUNT', '下马'),
    (r'TASK::TASK_WANDER', '四处游荡'),
    (r'TASK::TASK_PATROL', '巡逻'),
    (r'TASK::TASK_STAND_GUARD', '站岗'),
    (r'TASK::TASK_HANDS_UP', '举手投降'),
    (r'TASK::TASK_CUFF|TASK::TASK_HOGTIE', '被铐上/绑起来'),
    (r'TASK::TASK_KNOCK|TASK::TASK_MELEE|TASK::TASK_ANIMAL', '近身打斗'),
    (r'TASK::TASK_PERFORM_SEQUENCE', '执行这串动作'),
    (r'TASK::TASK_SMART_FLEE|TASK::TASK_FLEE', '让他逃跑'),
    (r'TASK::TASK_TURN_TO', '让他转身朝向'),
    (r'TASK::TASK_ACHIEVE_HEADING', '让他面向某个方向'),
    (r'TASK::TASK_USE_MOBILE_PHONE', '用手机/望远镜这类道具'),
    (r'TASK::TASK_LOOK_AT', '让他看向某处'),
    (r'TASK::', '给 NPC 下指令'),
    (r'SET_BLOCKING_OF_NON_TEMPORARY_EVENTS', '让人/动物是否理会周边事件'),
    (r'SET_ENTITY_HEALTH\([^;]*,\s*0(?:\.0f)?\s*,', '把人/动物弄死'),
    (r'SET_PED_RESET_FLAG|SET_PED_CONFIG_FLAG|SET_PED_CAN_PLAY|SET_BLOCKING_OF_NON_TEMPORARY', '改人物的行为开关'),
    (r'SET_PED_COMBAT_ATTRIBUTES|SET_PED_COMBAT_ABILITY|SET_PED_COMBAT_RANGE|SET_PED_COMBAT_MOVEMENT', '调他的战斗习惯（凶不凶/会不会走位）'),
    (r'SET_PED_ACCURACY|SET_PED_SHOOT_RATE|SET_ENTITY_HEALTH|SET_PED_ARMOUR', '调他的数值（枪法/血量/护甲）'),
    (r'SET_PED_FLEE_ATTRIBUTES|SET_PED_FLEE', '调他逃跑时的反应'),
    (r'TASK_CUFF|SET_PED_CUFFED|_SET_PED_CUFFED', '铐上/解开'),
    (r'VEHICLE::|SET_VEHICLE_DENSITY', '处理车辆/交通'),
    (r'ADD_SHOCKING_EVENT_FOR_ENTITY', '制造一个"震撼事件"（把路人吸引过来）'),
    (r'FREEZE_ENTITY_POSITION', '定住/放开物体'),
    (r'SET_ENTITY_NO_COLLISION', '让两个东西不互相撞'),
    (r'ACTIVATE_PHYSICS', '让物体按物理动起来'),
    (r'PIN_CLOSEST_MAP_ENTITY|IS_MAP_ENTITY_PINNED', '把地图物件钉住/检查'),
    (r'_GET_ENTITY_BY_DOORHASH|GET_ENTITY_BY_DOOR|_GET_DOOR', '按门名找到那扇门'),
    (r'SET_PED_CAN_PLAY_AMBIENT_ANIMS|SET_PED_CAN_PLAY', '开关人物的动画能力'),
    (r'CLEAR_PED_TASKS|TASK::CLEAR', '清掉身上的行为'),
    (r'FORCE_PED_AI_AND_ANIMATION_UPDATE', '立刻刷新他的动作'),
    (r'PED::_SET_PED_BLACKBOARD', '给人物设黑板参数'),
    (r'STREAMING::', '加载资源'),
    (r'AUDIO::', '处理声音'),
    (r'CAMERA::', '处理镜头'),
    (r'GRAPHICS::_SET_PROXY_INTERIOR|INTERIOR::', '设置室内灯光'),
    (r'REMOVE_DECALS_FROM_OBJECT|ADD_DECAL', '加/擦血迹贴花'),
    (r'DISABLE_CONTROL_ACTION', '屏蔽/恢复玩家的按键'),
    (r'GRAPHICS::', '处理画面效果'),
    (r'PLAYER::', '读玩家状态'),
    (r'ENTITY::SET_ENTITY_COORDS|_SET_ENTITY_COORDS', '把人/物摆到位置'),
    (r'WEAPON::', '处理武器'),
    (r'DECORATOR::', '读写一个标记'),
    (r'func_16\s*\(', '记下某件事发生过'),
    (r'func_21\s*\(', '检查某件事是否发生过'),
]

# 参数含义：看这个参数被传给了什么
PARAM_ROLE = [
    (r'joaat\s*\([^)]*\)', '名字/哈希'),
    (r'INTERIOR::|GET_INTERIOR_AT_COORDS', '房间编号'),
    (r'func_31\s*\(', '台词'),
    (r'SET_ANIM_SCENE_ENTITY|SET_ANIM_SCENE_BOOL', '演出位名'),
    (r'func_16\s*\(|func_21\s*\(|<<', '进度位'),
    (r'PLAYER::PLAYER_ID|PLAYER::GET_PLAYER', '玩家'),
    (r'GET_ENTITY_COORDS|SET_ENTITY_COORDS|func_186|func_26\b', '位置'),
    (r'CREATE_PED|CREATE_OBJECT|DOES_ENTITY_EXIST|IS_ENTITY', '对象'),
    (r'BLIP', '标记'),
    (r'TASK::', '任务参数'),
    (r'func_\d+\s*\(', '转发给子函数'),
]

CALL = r'\b(func_\d+)\s*\(([^;]*)\)'


def build(lines):
    """返回 {func: {verb, params:[...], line, nargs, callees}}"""
    defs = []
    for i, ln in enumerate(lines):
        m = re.match(r'^\s*(void|int|float|bool|char\*|char|Vector3|var)\s+(func_\d+)\s*\(([^)]*)\)', ln)
        if m:
            defs.append((m.group(2), i + 1, m.group(3), m.group(1)))
    info = {}
    for k, (name, start, sig, ret) in enumerate(defs):
        end = defs[k + 1][1] - 1 if k + 1 < len(defs) else len(lines)
        body = lines[start - 1:end]
        sig_text = body[0] if body else ''
        # 函数签名不参与动词/调用计数：否则 func_31 这类"函数名恰好也是规则"的会把定义行算成一次调用
        text = '\n'.join(body[1:])
        nargs = len([x for x in sig.split(',') if x.strip()])
        # 命名空间兜底类规则降权：它们只说明"大概属于哪一类"，不如具体原语准
        GENERIC = ('GRAPHICS::', 'TASK::', 'PED::_SET_PED_BLACKBOARD', 'CAMERA::', 'AUDIO::',
                   'STREAMING::', 'PLAYER::', 'WEAPON::', 'DECORATOR::', 'VEHICLE::|SET_VEHICLE_DENSITY')
        verb = None
        best = 0.0
        for rx, phrase in VERB:
            n = len(re.findall(rx, text))
            if n <= 0:
                continue
            w = 1.0 if rx in GENERIC else 5.0
            score = n * w
            if score > best:
                best = score
                verb = phrase
        # 说话类函数：再说清"谁在说"和"是不是按动画事件说"（否则 func_176/177 会撞成同一句）
        if verb == '让某人说一句话':
            # 去掉函数签名那一行，否则 func_31 会把自己的定义也算成一次"NPC 说话"
            bodytext = '\n'.join(body[1:])
            n_ply = len(re.findall(r'func_31\(\s*Global_35\s*,', bodytext))
            n_npc = len(re.findall(r'func_31\(\s*(?!Global_35\s*,)', bodytext))
            n_anim = len(re.findall(r'\bHAS_ANIM_EVENT_FIRED\b', bodytext))
            n_all = n_ply + n_npc
            if n_all:
                if n_anim >= 5:
                    verb = '按动画事件说台词（%d 句）' % n_all
                elif n_ply > n_npc:
                    verb = '让玩家说一句话（%d 句）' % n_ply
                elif n_npc > n_ply:
                    verb = '让 NPC 说一句话（%d 句）' % n_npc
        # func_31 只是反编译器编号，不是固定语义：只有"bool + ≥10 参数 + 单层转发"的
        # 那个才是共用的"说话"包装（内部转 func_165）；其它 beat 的 func_31 可能是演出/标记
        if (name == 'func_31' and ret == 'bool' and nargs >= 10
                and re.search(r'return func_\d+\(', '\n'.join(body[1:]))):
            verb = '让某人说一句话（语音包装）'
        params = []
        for p in range(min(nargs, 6)):
            pname = re.search(r'\b([iufbsv]Param%d)\b' % p, sig_text + '\n' + text)
            if not pname:
                params.append(None)
                continue
            cand = []
            for ln in body:
                if pname.group(1) not in ln:
                    continue
                for rx, r in PARAM_ROLE:
                    if re.search(rx, ln):
                        cand.append(r)
            order = ['名字/哈希', '房间编号', '台词', '演出位名', '进度位', '玩家',
                     '位置', '对象', '标记', '任务参数', '转发给子函数']
            role = None
            for want in order:
                if want in cand:
                    role = want
                    break
            params.append(role)
        callees = re.findall(CALL, text)
        info[name] = {'verb': verb, 'params': params, 'line': start, 'end': end, 'ret': ret,
                      'nargs': nargs, 'callees': [c[0] for c in callees]}
    # 二阶兜底：按函数体形态判断（不做语义猜测，只描述它做了什么类型的事）
    for name, d in info.items():
        if d['verb']:
            continue
        body = '\n'.join(lines[d['line'] - 1:d.get('end', d['line'] + 40) - 1])
        if d.get('ret') == 'bool' and re.search(r'return\s*\([^;]*&[^;]*\)\s*!=\s*0', body):
            d['verb'] = '判断某个整数里指定位是不是 1'
        elif d.get('ret') == 'bool' and re.search(r'return\s*\([^;]*&[^;]*\)\s*==\s*0', body):
            d['verb'] = '判断某个整数里指定位是不是 0'
        elif d.get('ret') != 'void' and re.search(r'return\s+[a-zA-Z_]\w*\s*;', body) \
                and body.count('\n') <= 12 and not re.search(r'[A-Z][A-Z0-9_]*::', body):
            d['verb'] = '原样返回传入的值'
        elif d.get('ret', 'void') != 'void' and re.search(r'func_22\(|DOES_ENTITY_EXIST|IS_ENTITY_DEAD', body):
            d['verb'] = '检查人物/物体还在不在'
        elif d.get('ret', 'void') != 'void' and re.search(r'GET_ENTITY_COORDS|func_186|func_26\(', body):
            d['verb'] = '量距离/取位置'
        elif re.search(r'switch\s*\(', body):
            ncase = len(re.findall(r'case\s+-?\d+', body))
            d['verb'] = '按条件分成 %d 种情况' % ncase if ncase >= 2 else '按条件分几种情况'
        elif re.search(r'\b[iufs]Local_\d+\s*=', body):
            d['verb'] = '更新几个状态数值'
        elif re.search(r'func_\d+\(', body):
            d['verb'] = None   # 交给递归
    # 递归补：没说法的，取第一个有说法的子函数
    def resolve(name, depth=0, seen=None):
        seen = seen or set()
        if depth > 3 or name in seen or name not in info:
            return None
        seen.add(name)
        v = info[name]['verb']
        if v:
            return v
        for c in info[name]['callees']:
            v2 = resolve(c, depth + 1, seen)
            if v2:
                return v2
        return None
    for name in info:
        if not info[name]['verb']:
            info[name]['verb'] = resolve(name)
    return info


def describe(info, name, argtext):
    """给调用点写一句：动词 +（参数：…）"""
    d = info.get(name)
    if not d or not d['verb']:
        return None
    txt = d['verb']
    args = [a.strip() for a in argtext.split(',')] if argtext.strip() else []
    parts = []
    for k, a in enumerate(args[:4]):
        role = (d['params'][k] if k < len(d['params']) else None) or None
        if role == '转发给子函数':      # 这个"含义"没信息量，不能进注释
            role = None
        if a in ('0', '1') and role in ('进度位', None):
            continue
        if re.fullmatch(r'-?\d+(\.\d+)?f?', a):
            parts.append('%s %s' % (role or '数值', a.rstrip('f')))
        elif role:
            parts.append(role)
    if parts:
        seen = []
        for p in parts:
            if p not in seen:
                seen.append(p)
        txt += '（%s）' % '，'.join(seen[:3])
    return txt


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--beat', required=True)
    ap.add_argument('--show', type=int, default=0)
    a = ap.parse_args(argv)
    lines = open(os.path.join(BEATS, a.beat + '.c'), encoding='utf-8', errors='replace').read().split('\n')
    info = build(lines)
    known = sum(1 for d in info.values() if d['verb'])
    print('%s：本地函数 %d 个，能说清楚 %d 个（%.0f%%）' % (a.beat, len(info), known, 100.0 * known / max(1, len(info))))
    if a.show:
        for name, d in list(info.items())[:a.show]:
            print('  %-10s %-22s params=%s' % (name, d['verb'] or '—', d['params']))
    return 0


if __name__ == '__main__':
    sys.exit(main())
