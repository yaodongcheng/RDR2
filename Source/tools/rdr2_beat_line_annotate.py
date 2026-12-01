#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""逐行注释生成器：把 beat 脚本的某段代码渲染成「行号 + 代码 + 中文注释」的 markdown。

注释来自一张规则表（原语 → 人话）+ 几项结构识别（位标志、计时器、演出段名、语音标签、状态迁移）。
不猜未识别的调用：认不出就留空，保证"没有编的注释"。

用法：
    python -X utf8 tools/rdr2_beat_annotate.py beat_injured_rider --range 2278:2330 --md
    python -X utf8 tools/rdr2_beat_annotate.py beat_injured_rider --range 2331:3510 --md --out export/story/x.md
"""
import argparse
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BEATS = os.path.join(ROOT, '大镖客2随机事件分析', '01_原材料', '01_游戏脚本')

# 已知的演出段表（beat_injured_rider.c:1454-1474）
PBL = {
    0: 'PBL_START_BACK', 1: 'PBL_START_FRONT', 2: 'PBL_START_NORTH',
    3: 'PBL_DIA_01', 4: 'PBL_DIA_02', 5: 'PBL_DIA_03', 6: 'PBL_DIA_04',
    7: 'PBL_DIA_05', 8: 'PBL_DIA_06', 9: 'PBL_SURGERY_DROPOFF',
    10: 'PBL_SURGERY_IDLE_VAR_01', 11: 'PBL_SURGERY_IDLE_VAR_02', 12: 'PBL_SURGERY_EXIT',
    13: 'PBL_BRKOUT_STOOL', 14: 'PBL_BRKOUT_SYRINGE_01', 15: 'PBL_BRKOUT_SYRINGE_02',
    16: 'PBL_BRKOUT_PREPARE', 17: 'PBL_BRKOUT_SAW', 18: 'PBL_BRKOUT_BANDAGE',
    19: 'PBL_BRKOUT_HAND', 20: 'PBL_BRKOUT_DEAD',
}

RULES = [
    (r'func_16\(&iLocal_654,\s*\(?1\s*<<\s*(\d+)\)?', '置位标志 iLocal_654 bit\\1'),
    (r'func_16\(&iLocal_655,\s*\(?1\s*<<\s*(\d+)\)?', '置位标志 iLocal_655 bit\\1'),
    (r'func_16\(&iLocal_654,\s*(\d+)\)', '置位标志 iLocal_654 \\1'),
    (r'func_21\(iLocal_654,\s*\(?1\s*<<\s*(\d+)\)?\)', '判标志 iLocal_654 bit\\1'),
    (r'func_21\(iLocal_655,\s*\(?1\s*<<\s*(\d+)\)?\)', '判标志 iLocal_655 bit\\1'),
    (r'func_21\(iLocal_654,\s*(\d+)\)', '判标志 iLocal_654 \\1'),
    (r'func_211\("([A-Z0-9_]+)"', '提示/目标 "\\1"（GXT 注释里就是官方文案）'),
    (r'PAD::(?:DISABLE|ENABLE)_CONTROL_ACTION\([^,]+,\s*joaat\("([A-Z0-9_]+)"\)', '屏蔽/恢复控制 「\\1」'),
    (r'TASK::SET_SCENARIO_TYPE_ENABLED\("([^"]+)",\s*(true|false)\)', '开关场景点 「\\1」（\\2）'),
    (r'func_30\("([A-Z0-9_]+)"\)', '构造语音名：RE_IR_<地点>_<层级>_\\1'),
    (r'func_31\(([^,]+),\s*([^,]+),\s*func_30\("([A-Z0-9_]+)"\)', '说话：说者 \\1 → 听者 \\2，标签 \\3'),
    (r'joaat\("(SPEECH_PARAMS_[A-Z_]+)"\)', '投射参数 \\1'),
    (r'func_186\(([^,]+),\s*([^,]+),\s*1\)', '距离(\\1, \\2)'),
    (r'func_26\(([^,]+),\s*([^,]+),\s*1,\s*1\)', '距离(\\1, \\2)'),
    (r'func_36\(&(\w+),\s*0\)', '计时器 \\1 开始'),
    (r'func_33\(&(\w+)\)', '计时器 \\1 已过秒数'),
    (r'func_168\(&(\w+)\)', '计时器 \\1 是否在跑'),
    (r'func_173\(&(\w+)\)', '计时器 \\1 复位'),
    (r'func_29\(&?\(?(\w+(?:\[\d+\])?)\)?\)', '删除标记 \\1'),
    (r'func_34\(0\)', '清提示 + 清通知栏'),
    (r'func_22\(([^,]+),\s*0,\s*1\)', '实体 \\1 存在且有效'),
    (r'func_199\(([-\d.]+)f', '对白可用检查：全局对白空闲，冷却时长为 7.5 秒加上 \\1 秒；不是角度'),
    (r'func_203\(&(\w+),\s*([\d.]+)f\)', '等待 \\2 秒（\\1）'),
    (r'func_209\(&(\w+),\s*([\d.]+)f\)', '系统在计时超过 \\2 秒后停表并通过；是否重新启动由使用方决定'),
    (r'ANIMSCENE::SET_ANIM_SCENE_PLAY_LIST\(sLocal_126\.f_0,\s*sLocal_311\[(\d+)\]', '切演出段 → PBL\\1'),
    (r'ANIMSCENE::REQUEST_ANIM_SCENE_PLAY_LIST\(sLocal_126\.f_0,\s*sLocal_311\[(\d+)\]', '预载演出段 → PBL\\1'),
    (r'ANIMSCENE::_IS_ANIM_SCENE_PLAYBACK_LIST_PHASE_LOADED\(sLocal_126\.f_0,\s*sLocal_311\[(\d+)\]\)', '演出段 PBL\\1 是否加载好'),
    (r'ANIMSCENE::SET_ANIM_SCENE_BOOL\(sLocal_126\.f_0,\s*"([^"]+)"', '演出参数 \\1'),
    (r'ANIMSCENE::SET_ANIM_SCENE_ENTITY\(sLocal_126\.f_0,\s*"([^"]+)"', '绑定槽位 \\1'),
    (r'ENTITY::HAS_ANIM_EVENT_FIRED\(([^,]+),\s*(\d+)\)', '动画事件 \\2 是否触发（\\1）'),
    (r'ENTITY::IS_ENTITY_PLAYING_ANIM\(([^,]+),\s*"([^"]+)",\s*"([^"]+)"', '是否在播 \\2 / \\3'),
    (r'TASK::TASK_CARRIABLE\(([^,]+),\s*joaat\("([A-Z0-9_]+)"\)', '转成可搬运 \\2（\\1）'),
    (r'TASK::TASK_PLACE_CARRIED_ENTITY_AT_COORD\(([^,]+),\s*([^,]+)', '放下背的人（\\1 放 \\2）'),
    (r'TASK::TASK_PLAY_ANIM\(([^,]+),\s*([^,]+),\s*([^,]+)', '播动画（\\1：字典 \\2 / 片段 \\3）'),
    (r'iLocal_886 = (\d+)', '状态迁移 → \\1'),
    (r'MAP::BLIP_ADD_FOR_COORDS\(joaat\("([A-Z0-9_]+)"', '加坐标标记 \\1'),
    (r'MAP::BLIP_ADD_FOR_ENTITY\(joaat\("([A-Z0-9_]+)"', '加实体标记 \\1'),
    (r'MAP::SET_BLIP_SPRITE\([^,]+,\s*joaat\("([A-Z0-9_]+)"', '标记图标 \\1'),
    (r'MAP::BLIP_ADD_MODIFIER\([^,]+,\s*joaat\("([A-Z0-9_]+)"', '标记修饰 \\1'),
    (r'PED::SET_PED_RESET_FLAG\(([^,]+),\s*(\d+)', '每帧重置 ped 标志 \\2（\\1）'),
    (r'PED::SET_PED_CONFIG_FLAG\(([^,]+),\s*(\d+)', 'ped 配置标志 \\2（\\1）'),
    (r'PED::_SET_PED_BLACKBOARD_BOOL\(([^,]+),\s*"([^"]+)"', 'ped 黑板 \\2(bool)'),
    (r'PED::_SET_PED_BLACKBOARD_FLOAT\(([^,]+),\s*"([^"]+)"', 'ped 黑板 \\2(float)'),
    (r'PLAYER::SET_PLAYER_CONTROL\(', '切玩家控制权'),
    (r'CAMERA::SET_GAMEPLAY_CAM_IGNORE_ENTITY_COLLISION_THIS_UPDATE', '本帧镜头忽略该实体碰撞'),
    (r'CAMERA::DISABLE_CAM_COLLISION_FOR_OBJECT', '关闭该对象的镜头碰撞'),
    (r'ENTITY::FREEZE_ENTITY_POSITION\(([^,]+),\s*(true|false)\)', '冻结/解冻位置（\\1 → \\2）'),
    (r'ENTITY::GET_CARRIABLE_ENTITY_STATE\(([^)]+)\)', '系统读取目标实体的搬运状态数值；这里不擅自把编号译成背起或扛起'),
    (r'AUDIO::STOP_PED_SPEAKING', '停止说话'),
    (r'AUDIO::IS_ANY_SPEECH_PLAYING', '是否有人在说话'),
    (r'UIFEED::UI_FEED_CLEAR_CHANNEL', '清通知栏频道'),
    (r'func_195\((\d+),', '演出/表情事件 \\1'),
    (r'func_198\(&(\w+),\s*([\d.]+)f', '入口条件组（\\1，半径 \\2）'),
    (r'func_200\(([^,]+),\s*joaat\("([A-Z0-9_]+)"\)\)', '是否在执行任务 \\2'),
    (r'func_205\(([^,]+),\s*([^)]+)\)', '系统检查目标是否由指定人物搬运，且搬运状态为 5 或 7；不是只看一个姿势编号'),
    (r'func_214\(([^,]+),\s*1,\s*1\)', '与玩家的距离（\\1）'),
]


def annotate_line(s, beat=None):
    """返回 (注释, 具体化后的补充)。"""
    notes = []
    extra = []
    for rx, tpl in RULES:
        # The original helper-number rule table was researched only for 050.
        # Native names are global; func_N numbers are not.
        if rx.startswith('func_') and beat != 'beat_injured_rider':
            continue
        m = re.search(rx, s)
        if not m:
            continue
        note = tpl
        for i, g in enumerate(m.groups(), 1):
            note = note.replace('\\%d' % i, g if g else '')
        notes.append(note)
    # 演出段具体名字
    for m in re.finditer(r'sLocal_311\[(\d+)\]', s):
        n = int(m.group(1))
        if n in PBL:
            extra.append('PBL[%d]=%s' % (n, PBL[n]))
    # 具体函数调用的通用兜底（只标"干什么"最粗的那层）
    return notes, extra


NS_FALLBACK = [
    ('HUD::_UI_PROMPT_', '系统设置屏幕提示（文字/按键/显示/模式）'),
    ('HUD::_ENABLE_HUD_CONTEXT', '系统打开这个界面状态'),
    ('HUD::_DISABLE_HUD_CONTEXT', '系统关掉这个界面状态'),
    ('DATABINDING::_DATABINDING_WRITE_DATA_', '系统把一项界面数据写进 UI'),
    ('DATABINDING::', '系统写一项界面数据'),
    ('OBJECT::DOOR_SYSTEM', '系统设置这扇门（开/关/速度）'),
    ('OBJECT::_DOOR_SYSTEM', '系统设置这扇门（开/关/速度）'),
    ('PERSCHAR::', '系统处理一个常驻人物'),
    ('UNLOCK::', '系统解锁或锁定这个内容'),
    ('TELEMETRY::', '系统上报一项统计'),
    ('STATS::', '系统写一项统计'),
    ('MONEY::', '系统增加或扣除现金'),
    ('ITEMSETS::', '系统清理这组道具'),
    ('DATAFILE::', '系统从数据文件里读一项'),
    ('WEAPON::', '系统处理武器或弹药'),
    ('VEHICLE::', '系统处理这辆车'),
    ('LAW::', '系统处理通缉或赏金'),
    ('AUDIO::', '系统处理一段语音'),
    ('GRAPHICS::', '系统处理画面或灯光'),
    ('PLAYER::', '系统设置玩家的状态'),
    ('MISC::', '系统做一项杂项处理'),
    ('PED::', '系统调整这个人物的原版参数'),
]


# Source-named read/compute operations: these must never be labelled "hash only".
# Notes describe the native operation, not an invented identity for its input/output.
NAMED_NATIVE_ACTIONS = {
    'NETWORK::GET_NETWORK_TIME_ACCURATE': '系统读取精确网络时间，单位为毫秒',
    'NETWORK::GET_CLOUD_TIME_AS_INT': '系统读取云端时间的整数表示',
    'MAP::GET_BLIP_FROM_ENTITY': '系统取得指定实体已有的地图标记',
    'UIFEED::_UI_FEED_POST_OBJECTIVE': '系统发布屏幕目标通知',
    'UIFEED::_UI_FEED_POST_SAMPLE_TOAST_RIGHT': '系统发布屏幕右侧的提示通知',
    'BUILTIN::TO_FLOAT': '系统将指定整数转换成小数供本行计算',
    'BUILTIN::VDIST': '系统计算两个位置之间的直线距离',
    'BUILTIN::VDIST2': '系统计算两个位置之间的直线距离平方',
    'BUILTIN::VMAG': '系统计算给定三维向量的长度',
    'BUILTIN::SHIFT_RIGHT': '系统将给定整数按本行指定的位数右移',
    'ENTITY::DOES_ENTITY_EXIST': '系统检查指定实体是否存在',
    'ENTITY::_IS_TRACKED_ENTITY_VISIBLE': '系统检查所追踪实体当前是否可见',
    'ENTITY::GET_ENTITY_HEADING': '系统读取指定实体的朝向',
    'ENTITY::_GET_ENTITIES_IN_VOLUME': '系统收集指定区域内的实体并取得数量',
    'ENTITY::GET_ENTITY_ATTACHED_TO': '系统取得指定实体所附着的对象',
    'ENTITY::PIN_CLOSEST_MAP_ENTITY': '系统固定附近指定模型的地图实体，供事件继续使用',
    'ENTITY::_GET_ENTITY_BY_DOORHASH': '系统按门的识别编号查出对应的门实体',
    'ENTITY::GET_OBJECT_INDEX_FROM_ENTITY_INDEX': '系统取得该实体对应的物体编号，供后续物体操作使用',
    'TASK::_GET_SCENARIO_POINT_TYPE_PED_IS_USING': '系统读取指定角色正在使用的场景点类型',
    'INTERIOR::GET_INTERIOR_FROM_ENTITY': '系统查询指定实体所在的室内场景',
    'GRAPHICS::_GET_PROXY_INTERIOR_INDEX': '系统取得指定室内场景对应的代理编号',
    'WEAPON::_GET_AMMO_TYPE_FOR_WEAPON': '系统读取指定武器使用的弹药类型',
    'INVENTORY::_INVENTORY_GET_INVENTORY_ITEM_COUNT_WITH_ITEMID': '系统按物品编号查询库存中的物品数量',
    'INVENTORY::_INVENTORY_GET_INVENTORY_ITEM_COUNT_WITH_GUID': '系统按物品的唯一记录查询库存数量',
    'ITEMDATABASE::_ITEMDATABASE_GET_FITS_SLOT_COUNT': '系统读取该物品可放入的槽位数量',
    'HUD::GET_HUD_SCREEN_POSITION_FROM_WORLD_POSITION': '系统将世界位置换算成屏幕位置，并取得换算结果',
    'SCRIPT::GET_NUMBER_OF_EVENTS': '系统读取指定事件组中待处理事件的数量',
    'EVENT::_SET_EVENT_TRACKER_FOR_PED': '系统给指定角色登记事件跟踪器',
    'LAW::_LAW_WITNESS_RESPONSE_TASK': '系统让执法系统记录目击者对案件的回应，并按指控罪名立案',
    'DECORATOR::DECOR_SET_FLOAT': '系统给这个实体写一个浮点装饰值',
    'PED::FORCE_PED_AI_AND_ANIMATION_UPDATE': '系统立刻刷新这个人物的动作与 AI 状态',
    'PED::CLEAR_PED_ENV_DIRT': '系统清掉人物身上的环境脏污',
    'PED::SET_PED_USING_ACTION_MODE': '系统让人物进入或退出动作模式',
    'PED::SET_PED_COMBAT_ATTRIBUTES': '系统设置人物的战斗属性',
    'PED::SET_PED_SHOULD_PLAY_COMBAT_SCENARIO_EXIT': '系统让人物播放战斗待机退出动作',
    'PED::_HAS_PED_EMOTIONAL_PRESET_LOADED': '系统检查这个人物的情绪预设是否已经加载',
    'PED::_PED_CLEAR_LOCO_MOTION': '系统清掉人物当前的移动动作',
    'OBJECT::GET_CLOSEST_OBJECT_OF_TYPE': '系统在附近找出指定类型的物件',
    'ENTITY::GET_ANIM_DURATION': '系统读取这段动画的时长',
    'VOLUME::CREATE_VOLUME_AGGREGATE': '系统创建一组区域，供后面的范围判断使用',
    'TASK::_TASK_USE_NEAREST_SCENARIO_TO_COORD': '系统让人物到最近的场景点执行动作',
    'ENTITY::GET_ENTITY_SPEED': '系统读取这个实体的当前速度',
    'PATH::_ADD_NAVMESH_BLOCKING_VOLUME': '系统加一块挡住导航的区域',
    'GRAPHICS::_ADD_BLOOD_POOL': '系统在地面加一摊血',
    'VOLUME::_CREATE_ANTI_GRIEF_VOLUME': '系统创建一个防止恶意干扰的区域',
    'TASK::MAKE_OBJECT_NOT_CARRIABLE': '系统把这件道具设成不能捡起',
    'PERSCHAR::_GET_PERSCHAR_INDEX_FROM_PED_INDEX': '系统按人物查出常驻人物编号',
    'VOLUME::_ADD_CYLINDER_VOLUME_TO_VOLUME_AGGREGATE': '系统往区域组里加一个圆柱区域',
    'HUD::_JOURNAL_WRITE_ENTRY': '系统往日志里写一条记录',
    'TASK::GET_RANSACK_SCENARIO_POINT_PED_IS_USING': '系统读取人物正在翻找的场景点',
    'MAP::_BLIP_SET_STYLE': '系统设置这个地图标记的样式',
    'BUILTIN::SIN': '系统算出这个角度的正弦值',
    'BUILTIN::COS': '系统算出这个角度的余弦值',
    'UILOG::_UILOG_POST_NOTIFICATION': '系统弹一条日志通知',
    'UIFEED::_UI_FEED_POST_SAMPLE_TOAST': '系统弹一条提示条',
    'PED::GET_PED_BONE_INDEX': '系统取这个人物的骨头编号',
    'PED::SET_PED_LASSO_HOGTIE_FLAG': '系统打开或清掉这个人物的套索捆绑标记',
    'PED::SET_RAGDOLL_BLOCKING_FLAGS': '系统设置这个人物的倒地阻挡标记',
    'PED::SET_PED_SHOULD_PLAY_NORMAL_SCENARIO_EXIT': '系统让人物播放普通待机退出动作',
    'PED::DETACH_CARRIABLE_ENTITY': '系统把这个人从背负或拖拽状态解下',
    'PED::IS_TRACKED_PED_VISIBLE': '系统检查这个人物的可见性跟踪结果',
    'PED::_IS_PED_VISIBILITY_TRACKED': '系统检查是否正在跟踪这个人物的可见性',
    'PED::IS_PED_USING_SCENARIO_HASH': '系统检查人物是否正在用这个场景',
    'PED::_GET_PED_MELEE_ACTION_PHASE': '系统读取人物近战动作进行到哪一阶段',
    'PED::_PED_EMOTIONAL_PRESET_LOCO_MOTION': '系统给人物套上情绪预设的移动动作',
    'ENTITY::ATTACH_ENTITY_TO_ENTITY_PHYSICALLY': '系统把两个实体按物理方式绑在一起',
}


def named_native_actions(code):
    """Return only proven native operations; callers must preserve unknown surrounding logic."""
    names = re.findall(r'\b[A-Z][A-Z0-9_]*::[A-Za-z_][A-Za-z0-9_]*(?=\s*\()', code)
    return [(name, NAMED_NATIVE_ACTIONS[name]) for name in names if name in NAMED_NATIVE_ACTIONS]


def readable_fallback(code, core=False, beat=None):
    """给"自动层认不出、但核心区必须有一句话"的行兜底（2026-11-28）。

    只写源码能直接看到的动作，不猜剧情；认不出返回空串，宁可空也不编。
    """
    # Only native names are cross-beat. Explicitly scope every helper-number meaning.
    scoped = {
        'beat_injured_rider': {16: '打开', 49: '打开', 50: '清掉', 21: '检查'},
        'beat_dark_alley_stabber': {47: '打开', 49: '清掉', 34: '检查'},
    }.get(beat, {})
    helper = re.search(r'\bfunc_(16|21|34|47|49|50)\(\s*([^,()]+),\s*([^,()]+)\)\s*;?$', code.strip())
    if helper:
        number, value = int(helper[1]), helper[2].strip()
        if beat == 'beat_injured_rider' and number == 47:
            if value in ('true', '1'):
                return '系统打开 256 号进度记号'
            if value in ('false', '0'):
                return '系统清掉 256 号进度记号'
            return '系统按本次条件打开或清掉 256 号进度记号'
        if number in scoped:
            return '系统%s指定的进度记号' % scoped[number]
        if beat not in ('beat_injured_rider', 'beat_dark_alley_stabber'):
            return ''
    wanted = re.search(r'PED::SET_PED_CONFIG_FLAG\([^,]+,\s*6\s*(?:/\*.*?\*/)?\s*,\s*([^,)]+)', code)
    if wanted:
        enabled = wanted[1].strip()
        if enabled == 'true':
            return '系统让指定人物不再影响通缉等级；作用不限于人物死亡'
        if enabled == 'false':
            return '系统恢复指定人物对通缉等级的影响；作用不限于人物死亡'
        return '系统按本次条件决定指定人物是否影响通缉等级；作用不限于人物死亡'
    collision = re.search(r'ENTITY::SET_ENTITY_COLLISION\([^,]+,\s*([^,]+),', code)
    if collision:
        enabled = collision[1].strip()
        if enabled == 'true':
            return '系统打开指定实体的碰撞'
        if enabled == 'false':
            return '系统关闭指定实体的碰撞'
        return '系统按本次条件打开或关闭指定实体的碰撞'
    carry = re.search(r'ENTITY::_SET_ENTITY_CARRYING_FLAG\(\s*[^,]+,\s*(\d+)\s*,\s*(true|false)\s*\)', code)
    if carry:
        return '系统把指定角色身上第 %s 号搬运标记%s' % (carry.group(1), '打开' if carry.group(2) == 'true' else '清掉')
    for rx, txt in FALLBACK:
        if rx.startswith('func_'):
            continue  # Viewer LOCAL_PURPOSE is already beat-scoped; never reuse this mixed legacy table.
        if re.search(rx, code):
            return txt
    # 具名原生函数先按已核动作表回答，避免被“源码只给哈希 / 只改内部值”误判成未知。
    for _name, _text in named_native_actions(code):
        return _text
    for token, txt in NS_FALLBACK:
        if token in code:
            return txt
    # 兜底：只保留能落到具体值的规则；条件/局部调用交给 viewer 的上下文填充层
    if not core:
        return ''
    # 谓词直接返回：写清"检查条件、把真假交给调用方"，不冒充已知剧情后果。
    if re.match(r'^return\b', code) and re.search(r'[A-Z][A-Z0-9_]*::[A-Za-z_]\w*\s*\(', code):
        return '系统检查这个条件，把真假交给调用方'
    if re.search(r'\b(?:MISC|TASK)::_0x[0-9A-Fa-f]+', code):
        return '系统执行一个原版任务设置'
    # 局部量赋值的措辞交给 viewer 的上下文层：那里能查命名真身与状态图，
    # 可写成「把阶段记成 N：<该阶段后果>」，比这里的“临时数”兜底更准。
    if re.match(r'^\s*(?:[iufbsv]Local_\d+|iVar\d+)\s*=\s*(.+?);?\s*$', code):
        return ''
    return ''


FALLBACK = [
    (r'EVENT::REMOVE_SHOCKING_EVENT\(', '系统移除指定的惊扰事件，停止它对周围路人的影响'),
    (r'TASK::ADD_FLEE_TARGET_PED\(', '系统让逃跑者也避开指定人物，而不是跑向那个人'),
    (r'TASK::_ADD_FLEE_TARGET_COORDS\(', '系统再给逃跑者增加一个要远离的威胁坐标'),
    (r'TASK::TASK_FLEE_COORD\(', '系统让执行任务的人远离指定威胁坐标，而不是前往该坐标'),
    (r'TASK::CLEAR_PED_SECONDARY_TASK\(', '系统清掉他的次要动作'),
    (r'TASK::SET_ANIM_RATE\(', '系统调整他的动作速度'),
    (r'ANIMSCENE::REQUEST_ANIM_SCENE_PLAY_LIST\(', '系统请求预载这场演出的播放列表'),
    (r'TASK::UNCUFF_PED\(', '系统给他解开绳子'),
    (r'PATH::_REMOVE_NAVMESH_BLOCKING_VOLUME\(', '系统撤掉这块挡路的区域'),
    (r'ENTITY::SET_ENTITY_COLLISION\(', '系统按本次条件打开或关闭指定实体的碰撞'),
    (r'ENTITY::SET_ENTITY_ROTATION\(', '系统把这件道具转到指定角度'),
    (r'ENTITY::APPLY_FORCE_TO_ENTITY\(', '系统把这件道具推出去'),
    (r'PED::_SET_REMOVE_PED_NETWORKED\(', '系统把这个人从网络同步里移除'),
    (r'ENTITY::_UNPIN_MAP_ENTITY\(', '系统把地图上的这件东西解除固定'),
    (r'TASK::_REQUEST_CARRIABLE_CONFIG\(', '系统请求加载「可背起的人」配置'),
    (r'PED::_REQUEST_META_PED_ASSET_BUNDLE\(', '系统请求加载人物元数据包'),
    (r'PED::GET_PED_BONE_COORDS\(', '系统取他手骨的位置，用来摆道具'),
    (r'TASK::_MAKE_OBJECT_CARRIABLE\(', '系统把这件道具设成可以捡起'),
    (r'MAP::_TRIGGER_SONAR_BLIP_ON_ENTITY\(', '系统在他身上闪一下声呐标记'),
    (r'UILOG::_UILOG_SET_CACHED_OBJECTIVE\(', '系统把目标写进屏幕上的任务栏'),
    (r'UILOG::_UILOG_CLEAR_CACHED_OBJECTIVE\(', '系统清掉屏幕上的任务目标'),
    (r'AUDIO::DISABLE_PED_PAIN_AUDIO\(', '系统关掉他的疼痛叫声'),
    (r'INTERIOR::ACTIVATE_INTERIOR_ENTITY_SET\(', '系统打开室内这组道具'),
    (r'INTERIOR::DEACTIVATE_INTERIOR_ENTITY_SET\(', '系统关掉室内这组道具'),
    (r'INTERIOR::UNPIN_INTERIOR\(', '系统把室内这组东西解除固定'),
    (r'PED::_SET_PED_CROUCH_MOVEMENT\(', '系统让他蹲下或站起来'),
    (r'MISC::_INT_TO_STRING\(', '系统把一个数字转成文字'),
    (r'PED::_RESERVE_AMBIENT_PEDS\(', '系统预留几个路人位置'),
    (r'DECORATOR::DECOR_SET_BOOL\(', '系统给他打一个「是/否」装饰标记'),
    (r'DECORATOR::DECOR_SET_INT\(', '系统给他打一个「数值」装饰标记'),
    (r'ENTITY::SCRIPT_OVERRIDE_ENTITY_LOOT_TABLE_PERMANENT\(', '系统把他身上的搜刮表换成指定的'),
    (r'VOLUME::_ADD_BOX_VOLUME_TO_VOLUME_AGGREGATE\(', '系统往这一组区域里加一个方形区域'),
    (r'VOLUME::_REMOVE_AMBIENT_(?:AVOIDANCE|SPAWN)_RESTRICTION\(', '系统解除这一带的刷怪限制'),
    (r'GRAPHICS::DESTROY_TRACKED_POINT\(', '系统删掉这个跟踪点'),
    (r'TASK::TASK_REACT\(', '系统让他做一个受惊反应'),
    (r'SCRIPT::TERMINATE_THIS_THREAD\(', '系统结束这一局的脚本线程'),
    (r'PERSISTENCE::PERSISTENCE_REMOVE_ALL_ENTITIES_IN_AREA\(', '系统清掉这一片区域里所有持久化实体'),
    (r'ENTITY::_REQUEST_ENTITY_LOOT_LIST\(', '系统请求指定实体的搜刮清单'),
    (r'POPULATION::_ADD_AMBIENT_(?:AVOIDANCE|SPAWN)_RESTRICTION\(', '系统限制这一带的路人/动物刷新'),
    (r'PED::IS_PED_INJURED\(', '系统检查他是不是受伤'),
    (r'PED::IS_PED_GROUP_MEMBER\(', '系统检查他是不是这一组的成员'),
    (r'PED::_SET_RANDOM_OUTFIT_VARIATION\(', '系统给他随机换一套外观'),
    (r'PED::_EQUIP_META_PED_OUTFIT_PRESET\(', '系统给他套一套预设外观'),
    (r'PED::_APPLY_PED_META_PED_OUTFIT\(', '系统把外观套到他身上'),
    (r'PED::_SET_PED_DIRT_CLEANED\(', '系统把他身上的脏污清掉'),
    (r'PED::CLEAR_PED_DAMAGE_DECAL_BY_ZONE\(', '系统清掉他身上一块伤'),
    (r'PED::REMOVE_TAG_FROM_META_PED\(', '系统把他头上的帽子或标签去掉'),
    (r'PED::_REFRESH_CARRY_STATE_FOR_PED\(', '系统刷新他的搬运状态'),
    (r'PED::_DOES_META_PED_OUTFIT_EXIST_FOR_PED_MODEL\(', '系统检查这个模型有没有这套外观'),
    (r'PED::GET_MELEE_TARGET_FOR_PED\(', '系统取正在和他近战的人'),
    (r'PED::_CREATE_META_PED_OUTFIT_PED\(', '系统按这套外观生成一个人'),
    (r'PED::_RELEASE_META_PED_OUTFIT_REQUEST\(', '系统释放这套外观请求'),
    (r'PED::SET_PED_CAN_RAGDOLL\(', '系统设置他能不能倒地'),
    (r'PED::REQUEST_PED_VISIBILITY_TRACKING\(', '系统开始跟踪他是否可见'),
    (r'PED::GET_PED_RESET_FLAG\(', '系统读取他的一个每帧标记'),
    (r'PED::IS_PED_ON_FOOT\(', '系统检查玩家是不是步行'),
    (r'PED::GET_PED_NEARBY_PEDS\(', '系统找附近的其他人'),
    (r'PED::_0x(?:AAC0EE3B4999ABB5|CB1A3864C524F784|9851DE7AEC10B4E1|0FB1BA7FF73B41E1)\(', '系统设置这个人的一项原版参数'),
    (r'PED::_0x4B19F171450E0D4F\(', '系统读取这个人的一项原版参数'),
    (r'WEAPON::GET_WEAPONTYPE_GROUP\(', '系统取这把武器的类型组'),
    (r'WEAPON::_GET_WEAPON_FROM_DEFAULT_PED_WEAPON_COLLECTION\(', '系统从默认武器表里取一把'),
    (r'WEAPON::GET_MAX_AMMO\(', '系统取这种武器的最大备弹'),
    (r'WEAPON::GET_WEAPON_CLIP_SIZE\(', '系统取这把武器的弹匣容量'),
    (r'WEAPON::SET_PED_INFINITE_AMMO\(', '系统给他开无限弹药'),
    (r'WEAPON::GET_CURRENT_PED_VEHICLE_WEAPON\(', '系统取他车上的武器'),
    (r'WEAPON::_GET_WEAPON_UNLOCK\(', '系统取这把武器的解锁条件'),
    (r'WEAPON::_ADD_AMMO_TO_PED_BY_TYPE\(', '系统按类型给他补弹药'),
    (r'WEAPON::GET_AMMO_IN_CLIP\(', '系统取弹匣里还有几发'),
    (r'WEAPON::SET_AMMO_IN_CLIP\(', '系统把弹匣补到几发'),
    (r'WEAPON::_IS_WEAPON_ONE_HANDED\(', '系统检查这把是不是单手武器'),
    (r'WEAPON::IS_WEAPON_BOW\(', '系统检查这把是不是弓'),
    (r'AUDIO::CLEAR_CONVERSATION_HISTORY\(', '系统清掉对话记录'),
    (r'AUDIO::_IS_ANY_CONVERSATION_PLAYING\(', '系统检查有没有对话在播'),
    (r'AUDIO::_CREATE_NEW_SCRIPTED_PED_AMBIENT_SPEECH\(', '系统给他创建一句环境语音'),
    (r'AUDIO::_PLAY_SOUND_FROM_SCRIPTED_PED_AMBIENT_SPEECH\(', '系统播放这句环境语音'),
    (r'PERSCHAR::_RETASK_PERSISTENT_CHARACTER\(', '系统给这个常驻人物换任务'),
    (r'PERSCHAR::_FORCE_DESPAWN_PERSCHAR\(', '系统强制让这个常驻人物消失'),
    (r'PERSCHAR::_DELETE_PERSCHAR\(', '系统删掉这个常驻人物'),
    (r'PERSCHAR::_FORCE_SPAWN_PERSCHAR\(', '系统让这个常驻人物出场'),
    (r'PERSCHAR::_CREATE_PERSISTENT_CHARACTER\(', '系统创建一个常驻人物'),
    (r'PERSCHAR::_0x6759BEE6762E140B\(', '系统处理一个常驻人物'),
    (r'PERSCHAR::_0xBB68908CD11AEBDC\(', '系统处理一个常驻人物'),
    (r'WEAPON::_HAS_ENTITY_BEEN_DAMAGED_BY_WEAPON_RECENTLY\(', '系统检查这个实体最近有没有被武器打'),
    (r'WEAPON::_0xF8204EF17410BF43\(', '系统执行一项武器操作'),
    (r'WEAPON::_GET_WEAPON_NAME\(', '系统取这把武器的名字'),
    (r'WEAPON::_0xF252A85B8F3F8C58\(', '系统比较这两把武器'),
    (r'LAW::ARE_WITNESSES_ACTIVE\(', '系统检查附近有没有目击者'),
    (r'LAW::_ARE_INVESTIGATORS_ACTIVE\(', '系统检查有没有调查员'),
    (r'LAW::_0xDAEFDFDB2AEECE37\(', '系统读取这件案子的信息'),
    (r'LAW::_0xE083BEDA81709891\(', '系统读取这件案子的信息'),
    (r'VEHICLE::GET_DRAFT_ANIMAL_COUNT\(', '系统取这辆车有几匹拉车马'),
    (r'VEHICLE::_GET_PED_IN_DRAFT_HARNESS\(', '系统取拉车马里的某个人'),
    (r'AUDIO::_STOP_ALL_SCRIPTED_CONVERSIONS\(', '系统停掉所有剧本对话'),
    (r'GRAPHICS::_NUM_PIXELS_VISIBLE_AT_TRACKED_POINT\(', '系统读这个跟踪点有多少像素可见'),
    (r'GRAPHICS::_IS_PROXY_INTERIOR_INDEX_ARTIFICIAL_LIGHTS_ENABLED\(', '系统检查室内灯光代理开没开'),
    (r'WEAPON::IS_WEAPON_VALID\(', '系统检查这把武器还有效'),
    (r'WEAPON::GET_CURRENT_PED_WEAPON\(', '系统取他现在拿的武器'),
    (r'WEAPON::HAS_PED_GOT_WEAPON\(', '系统检查他身上有没有这把武器'),
    (r'WEAPON::IS_WEAPON_MELEE_WEAPON\(', '系统检查这把是不是近战武器'),
    (r'WEAPON::_IS_WEAPON_SNIPER\(', '系统检查这把是不是狙击枪'),
    (r'WEAPON::_IS_AMMO_VALID\(', '系统检查这种弹药还有效'),
    (r'WEAPON::IS_PED_ARMED\(', '系统检查他有没有武器'),
    (r'WEAPON::_GET_AMMO_TYPE_FOR_WEAPON\(', '系统取这把武器的弹药类型'),
    (r'WEAPON::GET_PED_AMMO_BY_TYPE\(', '系统取他这种弹药还有多少'),
    (r'PERSCHAR::_IS_PERSISTENT_CHARACTER_VALID\(', '系统检查这个常驻人物还有效'),
    (r'PERSCHAR::_IS_PERSISTENT_CHARACTER_DEAD\(', '系统检查这个常驻人物死了没有'),
    (r'PERSCHAR::_REVIVE_PERSCHAR\(', '系统让这个常驻人物复活'),
    (r'PERSCHAR::_GET_PERSCHAR_PED_INDEX\(', '系统把这个常驻人物转成人物编号'),
    (r'AUDIO::IS_AMBIENT_SPEECH_PLAYING\(', '系统检查指定人物是否正在播放环境对白'),
    (r'AUDIO::IS_SCRIPTED_SPEECH_PLAYING\(', '系统检查剧本语音是不是在播'),
    (r'GRAPHICS::REMOVE_DECALS_FROM_OBJECT\(', '系统清掉这件东西上的贴花'),
    (r'LAW::_GET_CRIME_DISPATCH_TYPE_FOR_PLAYER\(', '系统取这个玩家的通缉类型'),
    (r'LAW::GET_PLAYER_REGISTERED_CRIME\(', '系统取这个玩家登记的罪名'),
    (r'GRAPHICS::CREATE_TRACKED_POINT\(', '系统创建一个画面跟踪点'),
    (r'GRAPHICS::IS_DECAL_ALIVE\(', '系统检查这个贴花还在不在'),
    (r'GRAPHICS::REMOVE_DECAL\(', '系统删掉这个贴花'),
    (r'AUDIO::STOP_CURRENT_PLAYING_SPEECH\(', '系统让他停止说话'),
    (r'AUDIO::STOP_AUDIO_SCENE\(', '系统停掉这一段环境音'),
    (r'AUDIO::START_AUDIO_SCENE\(', '系统开始播放这一段环境音'),
    (r'AUDIO::SET_AMBIENT_VOICE_NAME\(', '系统给指定人物设置环境对白使用的声线'),
    (r'ANIMSCENE::_CREATE_ANIM_SCENE\(', '系统创建一段演出场景，供后续绑定人物、加载和播放'),
    (r'WEAPON::REMOVE_ALL_PED_WEAPONS\(', '系统收走他身上的武器'),
    (r'WEAPON::SET_CURRENT_PED_WEAPON\(', '系统给他换上这把武器'),
    (r'LAW::IS_LAW_INCIDENT_ACTIVE\(', '系统检查这个通缉事件还在不在'),
    (r'LAW::_0xCBFB4951F2E3934C\(', '系统读取这个通缉事件的信息'),
    (r'BUILTIN::ROUND\(', '系统把这个数四舍五入'),
    (r'BUILTIN::CEIL\(', '系统把这个数向上取整'),
    (r'BUILTIN::FLOOR\(', '系统把这个数向下取整'),
    (r'INTERIOR::GET_INTERIOR_AT_COORDS\(', '系统按坐标找到这个室内空间'),
    (r'ENTITY::GET_ENTITY_MODEL\(', '系统取这个实体的模型编号'),
    (r'DECORATOR::DECOR_EXIST_ON\(', '系统检查这个装饰标记在不在'),
    (r'DECORATOR::DECOR_GET_INT\(', '系统读取这个装饰标记的数值'),
    (r'ENTITY::IS_ENTITY_IN_VOLUME\(', '系统检查这个实体在不在区域里'),
    (r'VOLUME::_CREATE_VOLUME_', '系统创建一个区域'),
    (r'EVENT::_EVENT_GET_RECENT_EVENT\(', '系统取最近发生的事件'),
    (r'EVENT::_EVENT_GET_SOURCE_ENTITY_FROM_EVENT\(', '系统取事件的发起者'),
    (r'EVENT::_EVENT_GET_TARGET_ENTITY_FROM_EVENT\(', '系统取事件的目标'),
    (r'ENTITY::_GET_ENTITY_ANIM_CURRENT_TIME\(', '系统读取这段动画从 0 到 1 的播放进度，不是已经播放的秒数'),
    (r'ANIMSCENE::GET_ANIM_SCENE_PHASE\(', '系统读出演出进度'),
    (r'EVENT::ADD_SHOCKING_EVENT_FOR_ENTITY\(', '系统制造一个让路人围过来的事件'),
    (r'PED::_IS_META_PED_OUTFIT_REQUEST_VALID\(', '系统检查这套外观请求还有效'),
    (r'PED::_HAS_META_PED_OUTFIT_LOADED\(', '系统检查这套外观加载好没有'),
    (r'PED::_REQUEST_META_PED_OUTFIT\(', '系统请求加载这套外观'),
    (r'PED::_CREATE_META_PED_ASSET\(', '系统创建一个人物外观模型'),
    (r'PED::_SET_PED_DESIRED_LOCO_FOR_MODEL\(', '系统设置他该用哪套移动动作'),
    (r'PED::GET_PED_RELATIONSHIP_GROUP_HASH\(', '系统取这个人属于哪个阵营'),
    (r'PED::GET_PED_RELATIONSHIP_GROUP_DEFAULT_HASH\(', '系统取这个人默认属于哪个阵营'),
    (r'PED::_GET_FIRST_ENTITY_PED_IS_CARRYING\(', '系统取玩家手里扛着的第一个东西'),
    (r'PED::_GET_CARRIER_AS_PED\(', '系统取扛着他的那个人'),
    (r'PED::_GET_LAST_MOUNT\(', '系统取玩家最后骑的那匹马'),
    (r'PED::IS_PED_LASSOED\(', '系统检查他是不是被套索套住'),
    (r'PED::IS_PED_PLANTING_BOMB\(', '系统检查玩家是不是在放炸弹'),
    (r'PED::IS_PED_IN_COMBAT\(', '系统检查玩家是不是在战斗'),
    (r'PED::CAN_PED_SEE_ENTITY\(', '系统检查这个人能不能看见目标'),
    (r'PED::GET_PED_STEALTH_MOVEMENT\(', '系统检查他是不是在潜行'),
    (r'PED::SET_PED_STEALTH_MOVEMENT\(', '系统让他进入或退出潜行'),
    (r'PED::GET_PED_CROUCH_MOVEMENT\(', '系统检查他是不是蹲着'),
    (r'PED::_GET_NUM_RESERVED_AMBIENT_PEDS_READY\(', '系统读已经准备好的路人数量'),
    (r'PED::IS_PED_FATALLY_INJURED\(', '系统检查他是不是受了致命伤'),
    (r'PED::IS_PED_INCAPACITATED\(', '系统检查他是不是失去行动能力'),
    (r'PED::IS_PED_READY_TO_RENDER\(', '系统检查他能不能开始渲染'),
    (r'PED::IS_PED_BEING_JACKED\(', '系统检查他是不是正在被抢'),
    (r'PED::GET_PEDS_JACKER\(', '系统取正在抢他的人'),
    (r'PED::GET_VEHICLE_PED_IS_USING\(', '系统取玩家正在用的车'),
    (r'PED::GET_VEHICLE_PED_IS_IN\(', '系统取玩家坐着的车'),
    (r'PED::GET_JACK_TARGET\(', '系统取玩家抢的目标'),
    (r'PED::GET_PED_SOURCE_OF_DEATH\(', '系统取是谁杀了他'),
    (r'PED::IS_PED_A_PLAYER\(', '系统检查这个人是不是玩家'),
    (r'PED::CLEAR_RAGDOLL_BLOCKING_FLAGS\(', '系统清掉他身上的倒地保护'),
    (r'PED::GET_GROUP_SIZE\(', '系统取这一组有多少人'),
    (r'PED::GET_PED_AS_GROUP_MEMBER\(', '系统取这一组里的某个成员'),
    (r'PED::IS_PED_USING_ANY_SCENARIO\(', '系统检查他是不是在用场景点'),
    (r'PED::_GET_ACTIVE_DYNAMIC_SCENARIO_2\(', '系统取他正在用的动态场景点'),
    (r'PED::IS_PED_SHOOTING\(', '系统检查玩家是不是在开枪'),
    (r'PED::CAN_PED_BE_MOUNTED\(', '系统检查这个人能不能被骑'),
    (r'PED::IS_PED_FLEEING\(', '系统检查他是不是在逃跑'),
    (r'PED::SET_PED_MIN_MOVE_BLEND_RATIO\(', '系统设置他的最低移动速度'),
    (r'PED::_ADD_SCENARIO_BLOCKING_VOLUME\(', '系统加一块禁止场景点的区域'),
    (r'PED::_IS_SCENARIO_BLOCKING_AREA_VALID\(', '系统检查这块禁场景区域还有效'),
    (r'PED::REMOVE_SCENARIO_BLOCKING_AREA\(', '系统删掉这块禁场景区域'),
    (r'PED::_0xD355E2F1BB41087E\(', '系统设置这个人的一项外观参数'),
    (r'PED::_0x900CA00CE703E1E2\(', '系统读一个原版人物参数'),
    (r'PED::_0x2BA9D7BF629F920C\(', '系统读一个原版人物参数'),
    (r'PED::GET_PED_CONFIG_FLAG\(', '系统读取这个人的一个行为开关'),
    (r'PED::IS_PED_CARRYING_SOMETHING\(', '系统检查玩家手里有没有拿着东西'),
    (r'PED::_IS_THIS_MODEL_A_HORSE\(', '系统检查这个模型是不是马'),
    (r'PED::CLEAR_PED_BLOOD_DAMAGE_BY_ZONE\(', '系统清掉这个人身上的一块血迹'),
    (r'PED::GET_MOUNT\(', '系统取玩家骑的马'),
    (r'PED::_GET_LASSO_TARGET\(', '系统取玩家套索套住的人'),
    (r'PED::IS_PED_PERFORMING_MELEE_ACTION\(', '系统检查他是不是在近战'),
    (r'PED::IS_PED_HOGTIED\(', '系统检查他是不是被绑'),
    (r'PED::TIME_SINCE_PED_LAST_SHOT\(', '系统取他上次开枪到现在多久'),
    (r'PED::_HAS_PED_BEEN_SHOVED_RECENTLY\(', '系统检查他最近有没有被推'),
    (r'PED::IS_PED_ON_MOUNT\(', '系统检查玩家是不是在马上'),
    (r'PED::IS_PED_DEAD_OR_DYING\(', '系统检查他是不是死了或快死'),
    (r'PED::IS_PED_FACING_PED\(', '系统检查他有没有面向玩家'),
    (r'PED::IS_PED_MALE\(', '系统检查他是不是男性'),
    (r'PED::_GET_RIDER_OF_MOUNT\(', '系统取这匹马的骑手'),
    (r'PED::SET_LOOTING_FLAG\(', '系统设置他能不能被搜刮'),
    (r'PED::SET_PED_ONTO_MOUNT\(', '系统把他放上马'),
    (r'PED::SET_PED_CAN_BE_TARGETTED\(', '系统设置他能不能被瞄准'),
    (r'PED::_UPDATE_PED_VARIATION\(', '系统刷新这个人的外观'),
    (r'VOLUME::_ADD_BOUNDS_TO_AGGREGATE_VOLUME\(', '系统把一块范围加进这一组区域'),
    (r'VOLUME::_RELEASE_LOCK_VOLUME\(', '系统放开这个锁定的区域'),
    (r'MAP::FORCE_SONAR_BLIPS_THIS_FRAME\(', '系统这一帧强制显示声呐标记'),
    (r'TASK::TASK_SMART_FLEE_PED\(', '系统让他聪明地逃跑'),
    (r'ENTITY::_SET_ENTITY_FADE_IN\(', '系统让这件东西淡入'),
    (r'ANIMSCENE::_DELETE_ANIM_SCENE\(', '系统删掉这段演出'),
    (r'PED::_SET_CHAR_EXPRESSION\(', '系统设置他的表情'),
    (r'PED::_REQUEST_PED_EMOTIONAL_PRESET\(', '系统给他加载一套情绪'),
    (r'PED::_SET_PED_INTERACTION_PERSONALITY\(', '系统设置他的交互性格'),
    (r'UNLOCK::UNLOCK_SET_UNLOCKED\(', '系统解锁或锁定这个内容'),
    (r'DATAFILE::PARSEDDATA_RQ_FILLOUT_HASH\(', '系统从数据文件里取出一个编号'),
    (r'MISC::COPY_SCRIPT_STRUCT\(', '系统复制一组数据'),
    (r'MISC::_SET_WEATHER_TYPE_FROZEN\(', '系统锁住当前天气'),
    (r'MISC::_LOOT_TABLES_GET_INFO\(', '系统读取这张搜刮表的信息'),
    (r'WEAPON::_GET_WEAPON_OBJECT_FROM_PED\(', '系统取出他手上的武器'),
    (r'VEHICLE::BRING_VEHICLE_TO_HALT\(', '系统让这辆车停下'),
    (r'LAW::_PAUSE_BOUNTY_HUNTER_COOLDOWN\(', '系统暂停赏金猎人的冷却'),
    (r'PLAYER::_SET_PLAYER_AIM_WEAPON\(', '系统让玩家瞄准这把武器'),
    (r'PLAYER::FORCE_CLEANUP_FOR_THREAD_WITH_THIS_ID\(', '系统强制清理这个线程'),
    (r'MONEY::_MONEY_INCREMENT_CASH_BALANCE\(', '系统给玩家加一笔现金'),
    (r'MONEY::_MONEY_DECREMENT_CASH_BALANCE\(', '系统从玩家身上扣一笔现金'),
    (r'STATS::_STAT_ID_INCREMENT_INT\(', '系统把一项统计加 1'),
    (r'STATS::_STAT_ID_DECREMENT_INT\(', '系统把一项统计减 1'),
    (r'STATS::CHAL_ADD_GOAL_PROGRESS_INT\(', '系统推进一项挑战进度'),
    (r'STATS::_STATSTRACKER_DEED_STATUS\(', '系统记录一项行为的完成状态'),
    (r'TELEMETRY::_TELEMETRY_HONOR\(', '系统上报一次荣誉变化'),
    (r'ITEMSETS::(?:DESTROY_ITEMSET|_CLEAR_ITEMSET|CLEAN_ITEMSET)\(', '系统清理这组道具'),
    (r'PERSCHAR::', '系统处理一个常驻人物'),
    (r'DATABINDING::', '系统把一项界面数据写进 UI'),
    (r'OBJECT::DOOR_SYSTEM', '系统设置这扇门（开/关/速度）'),
    (r'OBJECT::_DOOR_SYSTEM', '系统设置这扇门（开/关/速度）'),
    (r'GRAPHICS::_SET_PROXY_INTERIOR_INDEX_ARTIFICIAL_LIGHTS_STATE\(', '系统切换室内灯光的代理状态'),
    (r'HUD::_ENABLE_HUD_CONTEXT\(', '系统打开这个界面状态'),
    (r'HUD::_DISABLE_HUD_CONTEXT\(', '系统关掉这个界面状态'),
    (r'OBJECT::DOOR_SYSTEM_SET_DOOR_STATE\(', '系统设置这扇门是开是关'),
    (r'HUD::_UI_PROMPT_SET_ATTRIBUTE\(', '系统设置屏幕提示的属性'),
    (r'MISC::UNREGISTER_INTERACTION_LOCKON_PROMPT\(', '系统注销这个交互提示'),
    (r'DECORATOR::DECOR_REMOVE\(', '系统删掉这个装饰标记'),
    (r'ITEMSETS::DESTROY_ITEMSET\(', '系统销毁这组道具'),
    (r'PED::_EQUIP_META_PED_OUTFIT\(', '系统给他换一套外观'),
    (r'OBJECT::_ADD_DOOR_TO_SYSTEM_NEW\(', '系统把这扇门登记进门的系统'),
    (r'HUD::_UI_PROMPT_CONTEXT_SET_RADIUS\(', '系统设置这个提示的作用半径'),
    (r'PED::_SET_PED_PROMPT_NAME_FROM_GXT_ENTRY\(', '系统用字幕名给这个交互提示命名'),
    (r'GRAPHICS::ANIMPOSTFX_PLAY\(', '系统播放一个画面特效'),
    (r'STATS::STAT_ID_SET_INT\(', '系统写一项统计数值'),
    (r'IK::_INVERSE_KINEMATICS_REQUEST_LOOK_AT\(', '系统让他转头看向目标'),
    (r'ENTITY::_SET_ENTITY_ANIM_SPEED\(', '系统调整这件东西的动画速度'),
    (r'ANIMSCENE::LOAD_ANIM_SCENE\(', '系统加载这段演出'),
    (r'TASK::_TASK_PERFORM_SEQUENCE_2\(', '系统让他执行这串动作'),
    (r'(?:VOLUME|POPULATION)::_REMOVE_AMBIENT_(?:AVOIDANCE|SPAWN)_RESTRICTION\(', '系统解除这一带的刷怪限制'),
    (r'PED::_ATTACH_VOLUME_TO_ENTITY\(', '系统把一个区域挂到他身上'),
    (r'PED::_APPLY_PED_DAMAGE_PACK_TO_BONE\(', '系统在他身上加一处伤口'),
    (r'PED::APPLY_PED_DAMAGE_PACK\(', '系统给他套一套伤情外观'),
    (r'BUILTIN::WAIT\(', '系统等一帧再继续（把这一帧让给游戏）'),
    (r'MAP::ALLOW_SONAR_BLIPS\(', '系统允许或禁止地图显示声呐标记'),
    (r'PED::DELETE_PED\(', '系统把这个人删掉'),
    (r'ENTITY::SET_PED_AS_NO_LONGER_NEEDED\(', '系统把这个人标记成不再需要'),
    (r'MISC::SET_BIT\(', '系统打开这一位记号'),
    (r'MISC::GET_GAME_TIMER\(', '系统取当前游戏时间'),
    (r'PAD::DISABLE_CONTROL_ACTION\(', '系统屏蔽玩家的这个操作'),
    (r'TASK::OPEN_SEQUENCE_TASK\(', '系统开始排一串动作'),
    (r'TASK::CLEAR_SEQUENCE_TASK\(', '系统结束这串动作'),
    (r'ENTITY::GET_ENTITY_COORDS\(', '系统取这个实体的坐标'),
    (r'ENTITY::GET_CARRIABLE_ENTITY_STATE\(', '系统读出他的搬运状态'),
    (r'TASK::SET_SCENARIO_TYPE_ENABLED\(', '系统打开或关掉这类场景点'),
    (r'PED::SET_PED_CONFIG_FLAG\(', '系统改他的一项行为开关'),
    (r'PED::SET_PED_MAX_MOVE_BLEND_RATIO\(', '系统调整他的移动速度'),
    (r'MISC::VAR_STRING\(', '系统拼一段文字'),
    (r'PLAYER::PLAYER_ID\(', '系统取玩家的编号'),
    (r'ENTITY::GET_PED_INDEX_FROM_ENTITY_INDEX\(', '系统把实体编号转成人编号'),
    (r'TASK::TASK_FLEE_PED\(', '系统让他逃跑'),
    (r'TASK::TASK_FOLLOW_NAV_MESH_TO_COORD\(', '系统让他沿导航点走到目标位置'),
    (r'TASK::TASK_SWAP_WEAPON\(', '系统让他换武器'),
    (r'TASK::TASK_PLAY_ANIM\(', '系统让他播一段动作'),
    (r'TASK::TASK_PLAY_UPPER_ANIM_FACING_ENTITY\(', '系统让他对着玩家做上身动作'),
    (r'TASK::TASK_TURN_PED_TO_FACE_ENTITY\(', '系统让他转身面向玩家'),
    (r'TASK::TASK_PERFORM_SEQUENCE\(', '系统让他执行这串动作'),
    (r'TASK::TASK_CLEAR_PED_TASKS_IMMEDIATELY\(', '系统立刻清掉他身上的动作'),
    (r'WEAPON::_HOLSTER_PED_WEAPONS\(', '系统让他收起武器'),
    (r'PED::SET_PED_KEEP_TASK\(', '系统让他保持当前行为'),
    (r'PED::SET_BLOCKING_OF_NON_TEMPORARY_EVENTS\(', '系统让他不被临时事件打断'),
    (r'PED::FORCE_PED_MOTION_STATE\(', '系统让他跑起来'),
    (r'PED::SET_PED_CAN_PLAY_GESTURE_ANIMS\(', '系统允许他做手势动作'),
    (r'PED::SET_PED_TO_RAGDOLL\(', '系统让他倒地'),
    (r'PED::SET_PED_CONFIG_FLAG\(', '系统调整他的行为设置'),
    (r'PED::SET_PED_RESET_FLAG\(', '系统给他加一条演出保护'),
    (r'PED::SET_PED_RELATIONSHIP_GROUP_HASH\(', '系统设置他和谁是一伙的'),
    (r'ENTITY::SET_ENTITY_VISIBLE\(', '系统让他显形或隐藏'),
    (r'ENTITY::ATTACH_ENTITY_TO_ENTITY\(', '系统把道具挂到他身上'),
    (r'ENTITY::DETACH_ENTITY\(', '系统把道具从他身上取下'),
    (r'ENTITY::FREEZE_ENTITY_POSITION\(', '系统定住或放开这件道具'),
    (r'ENTITY::SET_ENTITY_NO_COLLISION_ENTITY\(', '系统关掉两件东西之间的碰撞'),
    (r'OBJECT::DELETE_OBJECT\(', '系统删掉这件道具'),
    (r'PHYSICS::ACTIVATE_PHYSICS\(', '系统让这件道具按物理掉下去'),
    (r'ANIMSCENE::START_ANIM_SCENE\(', '系统开始播放这段演出'),
    (r'ANIMSCENE::SET_ANIM_SCENE_PLAY_LIST\(', '系统切到这一段演出'),
    (r'ANIMSCENE::REQUEST_ANIM_SCENE_PLAY_LIST\(', '系统预加载这一段演出'),
    (r'ANIMSCENE::_IS_ANIM_SCENE_PLAYBACK_LIST_PHASE_LOADED\(', '系统检查这一段演出有没有加载好'),
    (r'ANIMSCENE::_IS_ANIM_SCENE_PLAYBACK_LIST_PHASE_LOADING\(', '系统检查这一段演出是不是正在加载'),
    (r'ANIMSCENE::_IS_ANIM_SCENE_PLAYBACK_LIST_PHASE_ACTIVE\(', '系统检查这一段演出是不是正在播'),
    (r'ANIMSCENE::SET_ANIM_SCENE_BOOL\(', '系统设置演出开关'),
    (r'ANIMSCENE::SET_ANIM_SCENE_ENTITY\(', '系统把道具绑到演出位'),
    (r'ANIMSCENE::REMOVE_ANIM_SCENE_ENTITY\(', '系统把道具从演出位解绑'),
    (r'ANIMSCENE::GET_ANIM_SCENE_PHASE\(', '系统读出演出进度'),
    (r'ANIMSCENE::IS_ANIM_SCENE_RUNNING\(', '系统检查演出是不是在播'),
    (r'ANIMSCENE::DOES_ANIM_SCENE_EXIST\(', '系统检查这段演出还在不在'),
    (r'ANIMSCENE::IS_ENTITY_EXITING_ANIM_SCENE_THIS_FRAME\(', '系统检查他是不是正在退出演出'),
    (r'GRAPHICS::SET_TRACKED_POINT_INFO\(', '系统设置玩家要看的跟踪点'),
    (r'GRAPHICS::IS_TRACKED_POINT_VISIBLE\(', '系统检查这个跟踪点玩家能不能看到'),
    (r'EVENT::ADD_SHOCKING_EVENT_FOR_ENTITY\(', '系统制造一个让路人围过来的事件'),
    (r'MAP::DOES_BLIP_EXIST\(', '系统检查地图标记还在不在'),
    (r'MAP::BLIP_ADD_FOR_COORDS\(', '系统在目标位置加一个地图标记'),
    (r'MAP::BLIP_ADD_FOR_ENTITY\(', '系统在他身上加一个地图标记'),
    (r'MAP::SET_BLIP_SPRITE\(', '系统换地图标记的图标'),
    (r'MAP::BLIP_ADD_MODIFIER\(', '系统给地图标记加一个修饰'),
    (r'MAP::SET_BLIP_ROUTE\(', '系统给地图标记画导航线'),
    (r'MAP::DISPLAY_RADAR\(', '系统打开或关掉小地图'),
    (r'CAMERA::SET_GAMEPLAY_CAM_IGNORE_ENTITY_COLLISION_THIS_UPDATE\(', '系统让镜头这一帧忽略他的身体'),
    (r'CAMERA::DISABLE_CAM_COLLISION_FOR_OBJECT\(', '系统关掉这件东西的镜头碰撞'),
    (r'PLAYER::SET_PLAYER_CONTROL\(', '系统把操作权还给玩家或收走'),
    (r'AUDIO::STOP_PED_SPEAKING\(', '系统让他停止说话'),
    (r'AUDIO::IS_ANY_SPEECH_PLAYING\(', '系统检查有没有人正在说话'),
    # Local helpers are resolved by beat-specific LOCAL_PURPOSE, never this native table.
]


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('beat')
    ap.add_argument('--range', help='A:B（1 基，含端点）')
    ap.add_argument('--md', action='store_true')
    ap.add_argument('--out')
    a = ap.parse_args(argv)

    path = os.path.join(BEATS, a.beat + '.c')
    lines = open(path, encoding='utf-8', errors='replace').read().split('\n')
    if a.range:
        s, e = a.range.split(':')
        s, e = int(s), int(e)
    else:
        s, e = 1, len(lines)

    out = []
    for i in range(s - 1, min(e, len(lines))):
        raw = lines[i]
        code = raw.strip()
        if not code or code in ('{', '}', '};'):
            continue
        if code.startswith('case ') or code.startswith('switch '):
            out.append('')
            out.append('**%s**　（行 %d）' % (code, i + 1))
            continue
        notes, extra = annotate_line(raw, beat=a.beat)
        tag = ''
        if notes:
            tag += '　// ' + '；'.join(notes)
        if extra:
            tag += '　/* ' + ' '.join(extra) + ' */'
        out.append('%5d  %s%s' % (i + 1, raw.rstrip(), tag))

    text = '\n'.join(out)
    text = re.sub(r'\n{3,}', '\n\n', text).strip()
    if a.out:
        with open(a.out, 'w', encoding='utf-8', newline='\n') as f:
            f.write(text + '\n')
        print('wrote %s (%d lines)' % (a.out, text.count('\n') + 1))
    else:
        print(text)
    return 0


if __name__ == '__main__':
    sys.exit(main())
