# -*- coding: utf-8 -*-
"""把 `INPUT_*` 控制名和 `RANSACK_*` 场景点翻译成人话。

- `PAD::DISABLE_CONTROL_ACTION(0, joaat("INPUT_LOOT"), true)` → 屏蔽玩家的「搜刮/拾取」操作
- `TASK::SET_SCENARIO_TYPE_ENABLED("RANSACK_ATTACHED_P_WALNUTHUTCH01X", false)`
  → 关闭场景点「翻找：胡桃木柜（P_WALNUTHUTCH01X）」

只做"名字 → 中文"的查表；查不到就保留原名，不猜。
"""

# 常见控制（按 RDR2 的 INPUT_* 命名；查不到就显示原名）
CONTROL_CN = {
    'INPUT_LOOT': '搜刮/拾取',
    'INPUT_LOOT2': '搜刮/拾取（第二套按键）',
    'INPUT_LOOT3': '搜刮/拾取（第三套按键）',
    'INPUT_PICKUP': '拾取物品',
    'INPUT_PICKUP_CARRIABLE': '扛起/背起',
    'INPUT_PICKUP_CARRIABLE2': '扛起/背起（第二套按键）',
    'INPUT_ATTACK': '攻击',
    'INPUT_AIM': '瞄准',
    'INPUT_MELEE_ATTACK': '近战攻击',
    'INPUT_MELEE_BLOCK': '格挡',
    'INPUT_JUMP': '跳跃',
    'INPUT_SPRINT': '冲刺',
    'INPUT_COVER': '掩体',
    'INPUT_RELOAD': '装弹',
    'INPUT_ENTER': '上马/上车',
    'INPUT_EXIT': '下马/下车',
    'INPUT_HORSE_JUMP': '骑马跳跃',
    'INPUT_HORSE_SPRINT': '策马冲刺',
    'INPUT_LOOK_LR': '左右转视角',
    'INPUT_LOOK_UD': '上下转视角',
    'INPUT_MOVE_LR': '左右移动',
    'INPUT_MOVE_UD': '前后移动',
    'INPUT_OPEN_JOURNAL': '打开日志',
    'INPUT_OPEN_SATCHEL': '打开背包',
    'INPUT_OPEN_WHEEL_MENU': '打开武器轮盘',
    'INPUT_CELLPHONE_UP': '打开相机',
    'INPUT_DYNAMIC_SCENARIO': '使用场景点',
    'INPUT_DYNAMIC_SCENARIO2': '使用场景点（第二套按键）',
}

# 场景点里常见的道具名（`RANSACK_ATTACHED_P_*` 的后半段）
SCENARIO_PROP_CN = {
    'WALNUTHUTCH01X': '胡桃木柜',
    'STERILECABINET01X': '无菌柜',
    'MEDBED01X': '医疗床',
    'DRMEDCABINET01X': '医生药柜',
}


# 常见 ped 配置标志（`SET_PED_CONFIG_FLAG` 的注释名）
PED_FLAG_CN = {
    'PCF_DisableLadderClimbing': '禁止爬梯子',
    'PCF_DontInfluenceWantedLevel': '不会让玩家被通缉',
    'PCF_DisableFriendlyAmbientAnimalFollowing': '友善的野生动物不再跟随玩家',
    'PCF_ForceInteractionLockonOnTargetPed': '强制把准星锁定在这个人身上',
    'PCF_CanBeTargetted': '可以被瞄准',
    'PCF_DisableEvasiveDives': '不再做闪避扑倒',
}


def ped_flag_cn(name):
    """PCF_* → 中文；查不到就去掉 PCF_ 原样给。"""
    if name in PED_FLAG_CN:
        return PED_FLAG_CN[name]
    return name[4:] if name.startswith('PCF_') else name


def control_cn(tag, gxt=''):
    """INPUT_* → 中文动作；GXT 注释优先（如 Pick up item）。"""
    if tag in CONTROL_CN:
        return CONTROL_CN[tag]
    if gxt:
        return gxt.strip()
    return tag


def scenario_cn(name):
    """RANSACK_ATTACHED_P_WALNUTHUTCH01X → 翻找：胡桃木柜（P_WALNUTHUTCH01X）。"""
    raw = name
    action = '场景点'
    if raw.startswith('RANSACK_'):
        action = '翻找'
        raw = raw[len('RANSACK_'):]
    if raw.startswith('ATTACHED_'):
        action += '（依附物件）'
        raw = raw[len('ATTACHED_'):]
    prop = raw[2:] if raw.startswith('P_') else raw
    label = SCENARIO_PROP_CN.get(prop)
    if label:
        return '%s：%s（%s）' % (action, label, raw)
    return '%s：%s' % (action, raw)
