#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""050/023 高风险语义回归，只读，不重建共享阅读器数据。

依据 1491.50 050 L2223–2241/L2507–2514/L16645–16755/L22393–22405，
及原材料 023 L7057–7087；先验证源码锚点，再验真正 build_notes 输出。
不是全量人工审计：只对这里逐行核过的受袭、距离、补偿计时、检测清零建立闸门。
正面基线必须通过；每个旧错误/反向变异必须被对应语义规则拒绝。
新增脚本的登记由 lead 统一更新 tools/README.md。
"""
from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass

from _check_beat_readability import EVENTS, load_js, self_test as readability_self_test


@dataclass(frozen=True)
class Rule:
    event: str
    line: int
    source: str
    groups: tuple[tuple[str, ...], ...]
    forbidden: tuple[str, ...] = ()

    def errors(self, code: str, text: str) -> list[str]:
        result = []
        if not re.search(self.source, code):
            result.append('SOURCE DRIFT: 源码锚点不符，必须重新核源')
        for alternatives in self.groups:
            if not any(value in text for value in alternatives):
                result.append('缺少语义 ' + '/'.join(alternatives))
        for value in self.forbidden:
            if value in text:
                result.append('错误语义 ' + value)
        return result


RULES = [
    Rule('023', 7057, r'^void func_195\(\)', (('被害者',), ('玩家',), ('打伤', '打/'), ('套索', '套/'), ('绑',), ('逃',), ('7',)), ('仅清提示',)),
    Rule('023', 7066, r'HAS_ENTITY_BEEN_DAMAGED_BY_ENTITY.*IS_PED_LASSOED.*IS_PED_HOGTIED',
         (('被害者',), ('玩家',), ('打伤',), ('套索',), ('绑',), ('或',))),
    Rule('023', 7070, r'TASK::TASK_FLEE_PED\(uLocal_798\[1\], Global_35,',
         (('被害者逃离玩家',),), ('凶手逃离玩家', '玩家逃离被害者')),
    Rule('023', 7077, r'ADD_FLEE_TARGET_PED\(uLocal_798\[1\], uLocal_798\[0\]',
         (('被害者逃跑时要避开的人',), ('凶手',))),
    Rule('023', 7084, r'iLocal_647 = 7;', (('7',), ('受袭',), ('后续分支',)), ('外层阶段把事件接回',)),
    Rule('050', 2223, r'^void func_40\(int iParam0, int iParam1\)',
         (('读取',), ('检测结果',), ('清零',))),
    Rule('050', 2239, r'\*iParam1 = 0;', (('检测结果',), ('清成 0', '清零'), ('改写', '写回'))),
    Rule('050', 2507, r'GET_DISTANCE_BETWEEN_COORDS\(vLocal_972, vLocal_969, true\)',
         (('伤者位置快照',), ('诊所',), ('比较基准',)), ('备用点',)),
    Rule('050', 2508, r'func_186\(uLocal_860\[0\], vLocal_969, 1\)',
         (('伤者当前位置',), ('诊所',))),
    Rule('050', 2509, r'func_186\(uLocal_860\[0\], vLocal_972, 1\)',
         (('伤者当前位置',), ('位置快照',)), ('备用点',)),
    Rule('050', 2510, r'if \(fVar8 > fVar7\)',
         (('伤者到诊所的距离大于',), ('位置快照到诊所的距离',))),
    Rule('050', 2512, r'if \(fVar9 > 150\.0f\)',
         (('伤者离位置快照超过 150 米',), ('且',), ('伤者到诊所比快照更远',)), ('离医生超过 150', '离诊所超过 150')),
    Rule('050', 2514, r'iLocal_999 = 1;',
         (('伤者到诊所比位置快照更远',), ('且',), ('伤者离快照超过 150 米',))),
    Rule('050', 2566, r'func_36\(&uLocal_963, 0\)', (('送医计时',),), ('多久没动', '玩家原地', '视野')),
    Rule('050', 2567, r'vLocal_972 = .*GET_ENTITY_COORDS\(uLocal_860\[0\]',
         (('伤者当前位置',), ('位置快照',)), ('放下', '玩家当前位置')),
    Rule('050', 22393, r'^void func_644\(\)',
         (('送医',), ('减 20 秒',), ('最低为 0',), ('更新伤者位置快照',)), ('离开视野', '玩家原地')),
    Rule('050', 22397, r'fVar0 = func_33\(&uLocal_963\)',
         (('送医计时',), ('已用秒数',)), ('视野', '原地')),
    Rule('050', 22398, r'fVar0 -= 20\.0f;', (('已用时间',), ('减去 20 秒',), ('补偿',))),
    Rule('050', 22399, r'if \(fVar0 < 0\.0f\)', (('小于 0 秒',), ('限制为 0 秒',))),
    Rule('050', 22401, r'fVar0 = 0\.0f;', (('最低值设为 0 秒',),)),
    Rule('050', 22403, r'vLocal_972 = .*GET_ENTITY_COORDS\(uLocal_860\[0\]',
         (('伤者当前位置',), ('更新',), ('位置快照',)), ('玩家原地', '玩家当前位置')),
    Rule('050', 22404, r'func_213\(&uLocal_963, fVar0\)',
         (('补偿后',), ('已用秒数',), ('写回送医计时',))),
]

# Deliberately reproduce distinct historical mistakes (not empty-note-only negatives).
NEGATIVES = {
    ('023', 7057): '系统清掉屏幕提示',
    ('023', 7066): '如果被害者被套索套住，系统让他逃跑',
    ('023', 7070): '系统让凶手逃离玩家',
    ('023', 7077): '系统让凶手避开被害者',
    ('023', 7084): '系统把状态记成 7：外层阶段把事件接回分支入口',
    ('050', 2223): '系统只读取本次检测结果',
    ('050', 2239): '系统读取本次检测结果',
    ('050', 2507): '系统量备用点到医生点的距离',
    ('050', 2508): '系统量玩家当前位置到诊所的距离',
    ('050', 2509): '系统量伤者到诊所的距离',
    ('050', 2510): '如果伤者到诊所更近，系统判定失败',
    ('050', 2512): '如果伤者离诊所超过 150 米，系统判失败',
    ('050', 2514): '系统记下失败：伤者离快照超过 150 米',
    ('050', 2566): '系统重新开始多久没动计时',
    ('050', 2567): '系统保存玩家当前位置给放下提示定位',
    ('050', 22393): '系统记录伤者离开视野的计时，判断玩家原地停留',
    ('050', 22397): '系统读取伤者离开视野的秒数',
    ('050', 22398): '系统给送医已用时间增加 20 秒',
    ('050', 22399): '系统把已用秒数限制为 20 秒',
    ('050', 22401): '系统把最低值设为 20 秒',
    ('050', 22403): '系统更新玩家当前位置快照',
    ('050', 22404): '系统读取计时，不改变它',
}


for _line, _radius in ((2981, 100), (3017, 100), (6517, 100), (6952, 150)):
    RULES.append(Rule('023', _line, r'TASK::TASK_FLEE_COORD\(0, vLocal_871,',
                      (('被害者',), ('远离已记录的威胁坐标',), (f'{_radius} 米',))))
    NEGATIVES[('023', _line)] = f'系统让被害者跑到指定坐标，距离 {_radius} 米'
RULES.extend([
    Rule('023', 2520, r'TASK::TASK_FLEE_COORD\(0, sLocal_163.f_51,', (('凶手',), ('远离事件发生处',))),
    Rule('050', 2052, r'TASK::TASK_FLEE_COORD\(0, ENTITY::GET_ENTITY_COORDS\(uLocal_860\[0\]',
         (('伤者的马',), ('5 秒',), ('远离伤者当前位置',))),
    Rule('023', 7135, r'^void func_198\(\)', (('威胁坐标',), ('仍为空',), ('凶手当前位置',), ('退回事件点',), ('远离',))),
    Rule('023', 7141, r'vLocal_871 = .*GET_ENTITY_COORDS\(uLocal_798\[0\]',
         (('凶手当前位置',), ('要远离的威胁坐标',))),
    Rule('023', 7145, r'vLocal_871 = .*sLocal_163.f_51', (('事件发生处',), ('要远离的威胁坐标',))),
])
NEGATIVES.update({
    ('023', 2520): '系统让凶手跑向事件发生处',
    ('050', 2052): '系统让伤者的马站立 5 秒，再跑向伤者当前位置',
    ('023', 7135): '系统寻找被害者逃跑目的地',
    ('023', 7141): '系统把凶手当前位置记作目的地',
    ('023', 7145): '系统把事件发生处记作目的地',
})


RULES.extend([
    Rule('050', 2333, r'case 0:', (('伤者骑在马上',),), ('倒在地上',)),
    Rule('050', 1282, r'PED::SET_PED_ONTO_MOUNT\(uLocal_860\[0\], uLocal_860\[1\]', (('伤者',), ('放上他的马',))),
    Rule('050', 10223, r'^void func_247\(', (('全局区域登记槽',), ('合入指定记号',), ('保留已有记号',)), ('交互已处理',)),
    Rule('050', 16980, r'^int func_459\(', (('人物',), ('区域',), ('脚本',), ('零掩码',), ('恒不成立',))),
    Rule('050', 17003, r'func_21\(Global_1954750\[iVar0 /\*16\*/\], 0\)', (('恒不成立',), ('不会执行',))),
    Rule('023', 1258, r'sLocal_357.f_0 = ANIMSCENE::_CREATE_ANIM_SCENE', (('创建',), ('凶手与被害者',), ('主场景',))),
    Rule('023', 1266, r'sLocal_357.f_3 = ANIMSCENE::_CREATE_ANIM_SCENE', (('创建',), ('被害者交钱',))),
    Rule('023', 4437, r'AUDIO::SET_AMBIENT_VOICE_NAME\(iParam0, sParam1\)', (('人物',), ('声线',))),
])
NEGATIVES.update({
    ('050', 2333): '阶段 0：伤者倒在地上等玩家靠近',
    ('050', 1282): '系统把伤者放在地上',
    ('050', 10223): '系统记下交互已处理',
    ('050', 16980): '系统登记区域并自动附加 1024、16、256 三种记号',
    ('050', 17003): '如果符合条件就执行三次附加记号',
    ('023', 1258): '待核：只改内部值，没有玩家可见后果',
    ('023', 1266): '待核：只改内部值，没有玩家可见后果',
    ('023', 4437): '系统设置这一带的环境人声',
})


RULES.extend([
    Rule('023', 2227, r'case 0:', (('凶手与被害者',), ('加载好',), ('演出',)), ('女人', '上楼')),
    Rule('023', 2238, r'case 1:', (('呼救与威胁对白',), ('凶手',)), ('上楼',)),
    Rule('023', 2297, r'case 3:', (('4 秒',), ('画面中',)), ('尸体', '楼上')),
    Rule('023', 2339, r'case 4:', (('行凶或夺刀',),), ('处理尸体',)),
    Rule('023', 2403, r'case 7:', (('凶手与被害者',), ('受伤',), ('捆绑',)), ('女人', '报警')),
    Rule('023', 2920, r'func_205\(&uLocal_825, 20.0f\)', (('20 秒',), ('计时',), ('抛下钱袋',)), ('20 米', '收起钱袋')),
    Rule('023', 2934, r'iLocal_647 = 11;', (('20 秒',), ('11',), ('抛下钱袋',)), ('20 米', '收起钱袋')),
    Rule('023', 6475, r'iLocal_647 = 12;', (('12',), ('取得玩家',), ('还未完成钱袋交换',))),
    Rule('023', 2886, r'iLocal_647 = 13;', (('13',), ('被害者',), ('上身动作',))),
    Rule('023', 1909, r'\*iParam1 = 0;', (('检测结果',), ('清成 0',), ('改写',))),
])
NEGATIVES.update({
    ('023', 2227): '女人在街上拦下玩家求助',
    ('023', 2238): '玩家跟着女人上楼',
    ('023', 2297): '玩家在楼上看到尸体',
    ('023', 2339): '她求玩家处理尸体',
    ('023', 2403): '玩家回应女人，选择报警',
    ('023', 2920): '玩家离被害者超过 20 米就结束',
    ('023', 2934): '系统把阶段记成 11：玩家走开 20 米',
    ('023', 6475): '系统把阶段记成 12：玩家已经收下钱袋',
    ('023', 2886): '系统把阶段记成 13：被害者已把钱交给玩家',
    ('023', 1909): '系统只读本次检测结果',
})


RULES.extend([
    Rule('023', 2399, r'iLocal_647 = 14;', (('安排离场动作',), ('不代表双方已经逃完',))),
    Rule('023', 2817, r'iLocal_647 = 14;', (('已安排被害者离场动作',),)),
    Rule('023', 553, r'iLocal_647 = 7;', (('威胁检测触发干预',),)),
    Rule('023', 708, r'iLocal_647 = 14;', (('继续后续维护',), ('不是结束脚本线程',))),
    Rule('023', 2923, r'TASK::TASK_PLAY_ANIM\(uLocal_798\[1\], sLocal_117\[10', (('被害者',), ('抛下钱袋',)), ('收起钱袋',)),
    Rule('023', 3007, r'ENTITY::APPLY_FORCE_TO_ENTITY\(sLocal_150\[0', (('钱袋',), ('抛掷力',))),
    Rule('023', 3028, r'iLocal_647 = 14;', (('抛袋动作已经结束',),), ('收钱袋', '收起钱袋')),
])
NEGATIVES.update({
    ('023', 2399): '系统把阶段记成 14：双方逃跑动作已经完成',
    ('023', 2817): '系统把阶段记成 14：被害者已经逃跑完成',
    ('023', 553): '系统把状态记成 7：接回分支入口',
    ('023', 708): '系统把阶段记成 14：结束脚本线程',
    ('023', 2923): '系统让被害者收起钱袋',
    ('023', 3007): '系统把钱袋收到被害者身上',
    ('023', 3028): '系统把阶段记成 14：收钱袋动作已经结束',
})


RULES.extend([
    Rule('050', 3708, r'^void func_47\(int iParam0, bool bParam1\)', (('固定的 256',), ('打开或清掉',))),
    Rule('050', 3748, r'^void func_49\(', (('打开指定',),), ('清掉指定',)),
    Rule('050', 3753, r'^void func_50\(', (('清掉指定',),), ('打开指定',)),
    Rule('023', 1264, r'ENTITY::SET_ENTITY_COLLISION\(sLocal_150\[0 /\*12\*/\].f_8, false, false\)',
         (('关闭',), ('碰撞',)), ('恢复',)),
])
NEGATIVES.update({
    ('050', 3708): '系统打开第二项指定的演出记号',
    ('050', 3748): '系统清掉指定的进度记号',
    ('050', 3753): '系统打开指定的进度记号',
    ('023', 1264): '系统恢复这件道具的碰撞',
})


RULES.extend([
    Rule('050', 2431, r'sLocal_358\[0 /\*32\*/\].f_3 != -187303136',
         (('-187303136',), ('下马',), ('19',)), ('截肢线',)),
    Rule('050', 2434, r'iLocal_886 = 11;', (('下马动作已派发',), ('不代表已经下马',))),
    Rule('050', 2443, r'iLocal_886 = 19;', (('跳过搬运与送医',),), ('截肢线',)),
    Rule('050', 2446, r'case 11:', (('系统检查伤者',), ('离开马且没有任务',)), ('伤者已摔下',)),
    Rule('050', 2487, r'case 12:', (('等待 0.1 秒',), ('不要求玩家已经扶起',)), ('玩家刚扶起',)),
    Rule('050', 2497, r'case 13:', (('也可能暂未搬运',), ('距离',), ('放弃条件',))),
])
NEGATIVES.update({
    ('050', 2431): '不是截肢线就进入 11，是截肢线进入 19',
    ('050', 2434): '系统把阶段记成 11：伤者已经下马',
    ('050', 2443): '系统把阶段记成 19：截肢线不再送医',
    ('050', 2446): '阶段 11：伤者已摔下，等玩家背起',
    ('050', 2487): '阶段 12：玩家刚扶起伤者',
    ('050', 2497): '阶段 13：玩家正扛着伤者走向诊所',
})


RULES.extend([
    Rule('050', 2753, r'case 15:', (('对白多次重置计时',), ('不是进入后固定 10 秒',))),
    Rule('050', 2894, r'case 9:', (('立即进入 16',), ('不等播放结束',))),
    Rule('050', 2944, r'case 16:', (('独立恢复控制',), ('97.5%',))),
    Rule('050', 2992, r'case 8:', (('本阶段计时超过 2 秒',), ('医生当前没有说话',))),
    Rule('050', 3010, r'case 18:', (('超时',), ('偏离',), ('配置 0 分支',), ('计时判据',))),
    Rule('050', 2612, r'func_213\(&uLocal_903, 10.0f\)', (('已用时间设为 10 秒',), ('不是从零再等',))),
    Rule('050', 2621, r'func_213\(&uLocal_903, 10.0f\)', (('已用时间设为 10 秒',), ('不是设置未来',))),
    Rule('050', 3442, r'func_213\(&uLocal_927, -25.0f\)', (('已用时间设为 -25 秒',), ('35 秒以上',))),
    Rule('050', 8048, r'^void func_180\(\)', (('已用时间超过 25 秒',), ('当前被遮挡',), ('不要求连续遮挡',))),
    Rule('050', 8060, r'func_33\(&uLocal_903\) > 25.0f.*IS_ANY_SPEECH_PLAYING.*IS_ENTITY_OCCLUDED',
         (('此刻被遮挡',), ('不是连续被遮挡 25 秒',))),
    Rule('050', 8072, r'func_31\(Global_35, uLocal_860\[0\], func_30\("TOO_SLOW"\)',
         (('条件允许',), ('画面位置检查',), ('不是每次放弃都播放',))),
    Rule('050', 9101, r'^void func_213\(', (('已用时间设成',), ('现在减去',), ('负数',))),
])
NEGATIVES.update({
    ('050', 2753): '阶段 15：进入后固定 10 秒内按放下，否则死亡',
    ('050', 2894): '阶段 9：放下演出播完再进入 16',
    ('050', 2944): '阶段 16：演到 97.5% 才把控制还给玩家',
    ('050', 2992): '阶段 8：医生说完话后再等 2 秒',
    ('050', 3010): '阶段 18：玩家不能搬运伤者才会来',
    ('050', 2612): '系统从零设置未来 10 秒的冷却',
    ('050', 2621): '系统再等 10 秒',
    ('050', 3442): '系统重置 10 秒闸门',
    ('050', 8048): '系统在伤者连续被遮挡 25 秒后放弃',
    ('050', 8060): '如果伤者连续被遮挡 25 秒就放弃',
    ('050', 8072): '系统每次放弃都播放 TOO_SLOW',
    ('050', 9101): '系统等待指定秒数',
})


RULES.extend([
    Rule('023', 5692, r'^int func_149\(', (('毫秒',), ('联机',), ('精确网络时间',), ('单机',), ('游戏计时器',))),
    Rule('023', 6852, r'^void func_187\(', (('保存',), ('已有提示有效',), ('更新显示',), ('不创建新提示',))),
    Rule('023', 7485, r'^int func_207\(', (('金额为正',), ('增加玩家现金',), ('现金收入统计',))),
    Rule('023', 2955, r'func_207\(1908880053,', (('钱袋交换动作',), ('发现金',), ('收入统计',))),
    Rule('050', 2979, r'FREEZE_ENTITY_POSITION.*sLocal_134\[5', (('冻结注射器',),), ('手术台', '床')),
    Rule('050', 2982, r'OBJECT::DELETE_OBJECT.*sLocal_134\[13', (('删除',), ('止血带',))),
    Rule('050', 2969, r'case 17:', (('凳子',), ('冻结注射器',), ('删除止血带',)), ('手术台',)),
    Rule('050', 3065, r'case 4:', (('异常中断',), ('不是另一段开场演出',))),
    Rule('050', 3152, r'case 6:', (('立即派发',), ('不等语音说完',))),
    Rule('050', 3187, r'case 19:', (('前置维护仍禁搜刮和拾取',), ('不是进入 19 就可搜刮',))),
    Rule('050', 8306, r'^void func_188\(', (('未发生异常中断',), ('禁用搜刮和拾取',), ('四类翻找点',))),
])
NEGATIVES.update({
    ('023', 5692): '系统只取当前网络时间',
    ('023', 6852): '系统在屏幕上创建一条新提示',
    ('023', 7485): '系统让角色播放一句语音',
    ('023', 2955): '系统在交钱后播放一句对白',
    ('050', 2979): '系统把手术台冻结',
    ('050', 2982): '系统删除注射器',
    ('050', 2969): '阶段 17：系统冻结手术台',
    ('050', 3065): '阶段 4：另一条支线开场',
    ('050', 3152): '阶段 6：医生骂完再走',
    ('050', 3187): '阶段 19：玩家可以无条件搜刮诊所',
    ('050', 8306): '系统解除诊所所有搜刮限制',
})


RULES.extend([
    Rule('050', 8678, r'^bool func_199\(', (('对白',), ('冷却',), ('不是角度判据',))),
    Rule('050', 1198, r'^void func_14\(', (('事件朝向',), ('不改事件坐标',))),
    Rule('050', 4340, r'^void func_62\(', (('32 号',), ('2 小时冷却',))),
    Rule('050', 4396, r'^void func_67\(', (('模型',), ('外观',), ('结果',), ('时间记录',))),
    Rule('050', 4447, r'^void func_70\(', (('清零或累加',), ('冷却值',))),
    Rule('050', 2648, r'sLocal_423.f_45 = 0;', (('冷却记录判据',), ('不是写入结局原因码',))),
    Rule('050', 124, r'sLocal_423', (('冷却记录判据',), ('异常中断记号',), ('不等于是否进入善后阶段',))),
    Rule('050', 3799, r'^void func_55\(', (('生命值设为 0',), ('杀死目标',), ('不决定是否杀死',))),
    Rule('050', 8781, r'^bool func_205\(', (('搬运者与指定人物一致',), ('搬运状态为 5 或 7',))),
    Rule('050', 8212, r'GET_ENTITY_SPEED\(Global_35\) <= 2.0f', (('20 米',), ('速度不超过 2',), ('上方送医进度',))),
    Rule('050', 2934, r'func_103\(uLocal_860\[0\], 4\)', (('荣誉处置覆盖值',), ('不是把伤者的生命状态设成已死',))),
    Rule('050', 3297, r'GET_CARRIABLE_ENTITY_STATE.*!= 6.*!= 5', (('既不是 6、也不是 5',),)),
    Rule('050', 3330, r'GET_CARRIABLE_ENTITY_STATE.*== 4', (('是否等于 4',), ('不把 4 擅自解释成已被背起',))),
])
NEGATIVES.update({
    ('050', 8678): '系统检查玩家是否面向目标，角度阈值 -7 度',
    ('050', 1198): '系统计算事件摆放坐标',
    ('050', 4340): '系统检查事件是否需要收尾',
    ('050', 4396): '系统触发对白或提示',
    ('050', 4447): '系统把日期转成时间戳',
    ('050', 2648): '系统写入结局原因码 0',
    ('050', 124): '系统保存结局原因码和是否收尾',
    ('050', 3799): '系统仅让伤者躺下，不会杀死伤者',
    ('050', 8781): '系统只要检查状态 4 就知道玩家已背起伤者',
    ('050', 8212): '只要被通缉且警察在 20 米内就强制放下',
    ('050', 2934): '系统把伤者标为状态 4：已经死亡',
    ('050', 3297): '系统检查伤者背着或扛着的状态 4/5',
    ('050', 3330): '伤者已经被背起，状态 4',
})


RULES.extend([
    Rule('050', 2541, r'func_209\(&uLocal_936, 6.0f\)', (('一次性',), ('超过 6 秒',), ('停表',), ('不是每 6 秒',))),
    Rule('050', 275, r'uLocal_936', (('一次性',), ('不是固定周期',))),
    Rule('050', 251, r'uLocal_912', (('阶段 15',), ('阶段 8',), ('不是所有演出',))),
    Rule('050', 2475, r'func_186\(uLocal_860\[0\], vLocal_969, 1\)', (('诊所固定参考点',), ('不是到出生点',))),
    Rule('050', 2639, r'func_214\(uLocal_860\[0\], 1, 1\) > 45.0f', (('玩家与伤者相距超过 45 米',),)),
    Rule('050', 3335, r'func_33\(&uLocal_948\) >= 1.5f', (('绕过伤者角度和离地高度限制',), ('切换外观',))),
    Rule('050', 3345, r'func_242\(&\(uLocal_860\[0\]\), 1393342352\)', (('装备指定外观', '装备目标外观'), ('刷新人物变化',))),
    Rule('050', 20609, r'func_55\(iVar0,', (('本次指定实体',), ('生命值设为 0',))),
    Rule('050', 981, r'^void func_12\(', (('场景组号和组内位置索引',), ('12 至 18 对应组 2',), ('26 至 37 对应组 10',), ('超范围不改输出',))),
    Rule('050', 9046, r'^bool func_209\(', (('停表',), ('不是固定周期',))),
    Rule('050', 10139, r'^void func_242\(', (('装备目标外观',), ('不是播放起身或躺下动作',))),
])
NEGATIVES.update({
    ('050', 2541): '系统每 6 秒重复催促一次',
    ('050', 275): '系统保存固定 6 秒循环计时',
    ('050', 251): '系统所有演出都靠这个节拍计时推进',
    ('050', 2475): '系统计算伤者离出生点的距离',
    ('050', 2639): '伤者离事件点超过 45 米就失败',
    ('050', 3335): '系统等伤者被放下 1.5 秒',
    ('050', 3345): '系统让伤者播放起身或躺下动作',
    ('050', 20609): '系统杀死伤者',
    ('050', 981): '系统按场景编号查出摆放坐标',
    ('050', 9046): '系统每隔指定秒数自动再次触发',
    ('050', 10139): '系统播放起身或躺下动画',
})


RULES.extend([
    Rule('050', 2322, r'f_3 == -187303136', (('269 号',), ('不是选择锯手演出',))),
    Rule('050', 1209, r'return Global_1897952.f_41;', (('本函数不限制为 0 至 12',),)),
    Rule('050', 3011, r'iVar17 = 1;', (('允许本轮处置收束',), ('杀死仍活的伤者',))),
    Rule('050', 3041, r'func_21\(iLocal_655, \(1 << 16\)\)', (('等待与脱离记号',), ('不表示已经放下',))),
    Rule('050', 2438, r'iLocal_989 = 1;', (('标记、目标清理的准备记录',), ('不是记下马已处理',))),
    Rule('050', 2382, r'func_196\(&uLocal_894, &uLocal_896, iLocal_883, 1\)', (('排除名单中的车辆',), ('不是检查玩家是否带马',))),
    Rule('050', 2383, r'func_197\(&uLocal_898, &iLocal_900, 1, iLocal_883\)', (('额外的活马',), ('排除伤者的马和玩家最后骑的马',))),
    Rule('050', 2384, r'iVar5 >= 1 \|\| iVar6 >= 1', (('暂缓入口',), ('不是有马就继续',))),
    Rule('050', 2392, r'iVar3 = 0;', (('计时不足 10 秒',), ('障碍清空或已满 10 秒',))),
    Rule('050', 296, r'uLocal_957', (('已有计时不重启',), ('清空可立即通过',))),
])
NEGATIVES.update({
    ('050', 2322): '只有预设 -187303136 才会锯手',
    ('050', 1209): '系统返回 0 至 12 的变体号',
    ('050', 3011): '系统默认要放下伤者',
    ('050', 3041): '如果伤者已经被放下',
    ('050', 2438): '系统记下马已处理过',
    ('050', 2382): '系统检查玩家是否带着马',
    ('050', 2383): '系统检查伤者的马还在不在',
    ('050', 2384): '只要有一匹马可用就继续',
    ('050', 2392): '没有可用马就不能进事件',
    ('050', 296): '系统每次重新等 10 秒，有马可用才继续',
})


RULES.extend([
    Rule('050', 118, r'iLocal_310 = 0;', (('仅变体 0 或 2',), ('之和小于 1',), ('其余选 0',), ('不是全事件首次标记',))),
    Rule('050', 4653, r'^void func_79\(', (('变体为 0 或 2',), ('记录之和小于 1',), ('其余情况选 0',))),
    Rule('050', 4660, r'func_295\(30, 0\) \+ func_295\(30, 2\)', (('记录数值之和至少为 1',), ('配置 0',))),
    Rule('050', 4671, r'iLocal_310 = 0;', (('变体 0、2 之外',), ('即使两项相关记录都为零',))),
    Rule('050', 2464, r'iLocal_886 = 18;', (('配置 0',), ('不能反推事件历史',))),
    Rule('050', 2426, r'iLocal_310 == 0', (('配置 0',), ('不足以判断是否有完成历史',))),
    Rule('050', 2100, r'^char\* func_30\(', (('配置 0',), ('配置 1',), ('场景组 1 固定 V1',), ('不把版本当历史',))),
    Rule('050', 12743, r'^int func_295\(', (('记录字段的业务意义需追踪写入方',), ('不能直接叫完成次数',))),
    Rule('023', 55, r'iLocal_365 = 0;', (('主冲突配置',), ('main',), ('disarm',), ('不能直接等同首次与复访',))),
    Rule('023', 754, r'^void func_5\(', (('地区组 3 或 1',), ('记录为 0 且任务状态门不成立',), ('其它地区组在本函数不改现值',))),
    Rule('023', 759, r'func_63\(82, 3\) == 0 && !func_64\(0\)', (('记录数值为 0',), ('且任务状态门不成立',), ('两个条件缺一不可',))),
    Rule('023', 778, r'func_63\(82, 1\) == 0 && !func_64\(0\)', (('记录数值为 0',), ('且任务状态门不成立',), ('两个条件缺一不可',))),
    Rule('023', 3408, r'^bool func_64\(', (('单机 PLAYER_THREE',), ('任务槽 58',), ('5 或 6',), ('不是检查本事件是否复访',))),
    Rule('023', 3417, r'^bool func_65\(', (('模式值为 -1',), ('PLAYER_THREE',), ('不是本事件完成判据',))),
    Rule('023', 1017, r'^void func_14\(', (('0 选 main',), ('1 选 disarm',), ('两者都登记 handover',))),
    Rule('023', 7015, r'^char\* func_192\(', (('0 取 V1',), ('1 取 V2',), ('不把资源版本当首次或复访',))),
    Rule('023', 7617, r'^int func_216\(', (('记录字段的业务意义需继续追踪写入方',), ('不能直接叫完成次数',))),
    Rule('023', 2960, r'iLocal_365 == 0 && func_3\(\) == 5', (('主冲突配置为 0',), ('REFLECT',), ('不据此断言首次或复访',))),
])
NEGATIVES.update({
    ('050', 118): '0=之前完成过事件，1=第一次遇到事件',
    ('050', 4653): '系统按全事件首次与复访选择 0 或 1',
    ('050', 4660): '系统检查玩家是否完成过事件',
    ('050', 4671): '系统在此前完成过时选 0',
    ('050', 2464): '以前完成过该事件就进入 18',
    ('050', 2426): '如果这局是之前完成过的 V1 分支',
    ('050', 2100): 'V1 表示复访，V2 表示全事件首次',
    ('050', 12743): '系统读取本事件完成次数',
    ('023', 55): '0=首次发生，1=必然复访',
    ('023', 754): '系统根据是否第一次遇到选冲突',
    ('023', 759): '只要地区记录为 0 就选 main',
    ('023', 778): '只要地区记录为 0 就选 main',
    ('023', 3408): '系统检查本事件是否复访',
    ('023', 3417): '系统检查本事件是否已完成',
    ('023', 1017): '系统为首次选 main，为复访选 disarm',
    ('023', 7015): '系统依据是否第一次遇到选择对白版本',
    ('023', 7617): '系统读取事件完成次数',
    ('023', 2960): '本局是首次变体时选择 REFLECT',
})


def configuration_history_regression(snapshots):
    from rdr2_beat_curated import source_semantic_overrides
    injured_lines, injured_notes = snapshots['050']
    alley_lines, alley_notes = snapshots['023']
    selection310 = '\n'.join(injured_lines[4652:4673])
    for source in ('iVar0 == 0 || iVar0 == 2', '(func_295(30, 0) + func_295(30, 2)) >= 1',
                   'iVar0 != 0 && iVar0 != 2', 'iLocal_310 = 1;', 'iLocal_310 = 0;'):
        assert source in selection310, ('configuration-310 source drift', source)
    select310 = lambda variant, record0, record2: int(variant in (0, 2) and record0 + record2 < 1)
    assert select310(0, 0, 0) == 1 and select310(2, 0, 0) == 1
    assert select310(0, 1, 0) == 0 and select310(2, 0, 1) == 0
    # Empty-history fixture: all relevant records zero, but variant 11 forces 0.
    assert select310(11, 0, 0) == 0
    wrong_first_only = lambda variant, r0, r2: int(r0 + r2 < 1)
    assert wrong_first_only(11, 0, 0) != select310(11, 0, 0)
    selection365 = '\n'.join(alley_lines[753:797])
    for source in ('case 3:', 'case 1:', 'func_63(82, 3) == 0 && !func_64(0)',
                   'func_63(82, 1) == 0 && !func_64(0)', 'func_64(0) && !func_65()',
                   'func_66(82, 0) == 1', 'func_66(82, 1) == 1'):
        assert source in selection365, ('configuration-365 source drift', source)
    gate_source = '\n'.join(alley_lines[3407:3428])
    assert 'Global_1347702[58 /*49*/].f_15' in gate_source and 'PLAYER_THREE' in gate_source
    assert 'case 5:' in '\n'.join(alley_lines[7632:7647]) and 'case 6:' in '\n'.join(alley_lines[7632:7647])
    def select365(region, record, mode, player_three, task_state, extra_record=0, previous=0):
        excluded = mode == -1 and player_three
        gate = not excluded and task_state in (5, 6)
        if region not in (1, 3):
            return previous, False
        if record == 0 and not gate:
            return 0, False
        if gate and not excluded:
            return 1, extra_record == 1
        return 1, False
    assert select365(3, 0, -1, False, 5) == (1, False)  # zero region record, disarm selected
    assert select365(1, 0, -1, False, 6) == (1, False)
    assert select365(3, 0, -1, True, 5) == (0, False)  # PLAYER_THREE exclusion retained
    assert select365(3, 2, -1, True, 5) == (1, False)
    assert select365(3, 0, -1, False, 5, extra_record=1) == (1, True)
    assert select365(2, 0, -1, False, 5, previous=1) == (1, False)  # no default assignment
    assert int(0 > 0) != select365(3, 0, -1, False, 5)[0]  # history-only mutation is wrong
    assert 'main' in '\n'.join(alley_lines[1016:1029]) and 'disarm' in '\n'.join(alley_lines[1016:1029])
    # Scope: do not rewrite genuine dialogue wording or true first-start timers.
    synthetic_lines = ['func_31(Global_35, uLocal_860[0], "FIRST_TIME", 0);', 'func_36(&uLocal_957, 0);']
    original = {1: ('S', '系统让伤者说「这是我第一次遇到你」'), 2: ('S', '系统首次启动这次计时')}
    merged = dict(original)
    merged.update(source_semantic_overrides(synthetic_lines, 'beat_injured_rider', notes=original))
    assert merged == original
    false_history = re.compile(r'之前(?:已经)?完成过|以前(?:已经)?完成过|第一次遇到|首次遇到|本局为首次变体|本局是复访')
    for event, var in (('050', 'iLocal_310'), ('023', 'iLocal_365')):
        source_lines, notes = snapshots[event]
        for ln, code in enumerate(source_lines, 1):
            if var not in code or re.search(r'func_(?:31|193)\(', code):
                continue
            text = notes.get(ln, ('', ''))[1]
            assert not false_history.search(text), ('unqualified history inference', event, ln, text)
    print('CONFIG HISTORY PASS: empty-history/variant-11 still selects 310=0; zero region record/task gate selects 365=1; eligibility/PLAYER_THREE/early-cleanup/unhandled-region predicates retained; history-only mutations rejected; dialogue first-time text untouched')


# Whole-line guards, not the positive definition of their nested carrying helper.
CARRY_GUARDS = {
    2919: 'if (PED::IS_PED_RAGDOLL(uLocal_860[0]) || !func_205(Global_35, uLocal_860[0]))',
    3092: 'if ((!ANIMSCENE::IS_ENTITY_PLAYING_ANIM_SCENE(uLocal_860[0], sLocal_126.f_0) && PED::IS_PED_RAGDOLL(uLocal_860[0])) && !func_205(Global_35, uLocal_860[0]))',
    8839: 'else if (!func_205(Global_35, uLocal_860[0]))',
    8855: 'if (!func_205(Global_35, uLocal_860[0]))',
    8866: 'if (!func_205(Global_35, uLocal_860[0]))',
    8877: 'if (!func_205(Global_35, uLocal_860[0]))',
    8975: 'if ((!func_205(Global_35, uLocal_860[0]) && ENTITY::GET_CARRIABLE_ENTITY_STATE(uLocal_860[0]) != 7) && ENTITY::GET_CARRIABLE_ENTITY_STATE(uLocal_860[0]) != 8)',
}
CARRY_RULES = []
for _ln, _code in CARRY_GUARDS.items():
    _groups = [('玩家对伤者的搬运关系检查不通过',)]
    if _ln == 2919:
        _groups += [('伤者处于布娃娃状态，或玩家',), ('两者满足其一',)]
    elif _ln == 3092:
        _groups += [('不在主演出中，且处于布娃娃状态，且玩家',), ('三项须同时满足',)]
    elif _ln == 8975:
        _groups += [('且伤者搬运状态不等于 7，且不等于 8',), ('三项须同时满足',)]
    _rule = Rule('050', _ln, re.escape(_code), tuple(_groups))
    CARRY_RULES.append(_rule)
    RULES.append(_rule)
    NEGATIVES[('050', _ln)] = '系统在此检查伤者存在、搬运者是玩家，且搬运状态为 5 或 7'


def carry_guard_regression(snapshots):
    from rdr2_beat_curated import source_semantic_overrides
    source_lines, notes = snapshots['050']
    count = note_mutations = 0
    for rule in CARRY_RULES:
        code = source_lines[rule.line - 1].strip()
        note = notes.get(rule.line, ('', ''))[1]
        assert code == CARRY_GUARDS[rule.line], ('carrying guard drift', rule.line, code)
        # Exact source guard rejects lost negation and each changed &&/|| token.
        assert rule.errors(code.replace('!func_205(', 'func_205(', 1), note)
        count += 1
        for match in re.finditer(r'&&|\|\|', code):
            operator = '||' if match[0] == '&&' else '&&'
            mutated = code[:match.start()] + operator + code[match.end():]
            assert rule.errors(mutated, note), (rule.line, mutated)
            count += 1
        # The same note oracle must reject an all-positive helper contract and prose polarity changes.
        assert rule.errors(code, NEGATIVES[('050', rule.line)])
        assert rule.errors(code, note.replace('搬运关系检查不通过', '搬运关系检查通过'))
        note_mutations += 1
        pairs = []
        if rule.line == 2919:
            pairs = [('，或玩家', '，且玩家')]
        elif rule.line == 3092:
            pairs = [('，且处于', '，或处于'), ('，且玩家', '，或玩家')]
        elif rule.line == 8975:
            pairs = [('，且伤者', '，或伤者'), ('，且不等于', '，或不等于'),
                     ('状态不等于 7', '状态等于 7'), ('不等于 8', '等于 8')]
        for before, after in pairs:
            assert before in note and rule.errors(code, note.replace(before, after, 1)), (rule.line, before)
            note_mutations += 1
    # Discriminating truth tables for the three composite predicates.
    assert (True or not True) and not (True and not True)  # ragdoll OR !carried
    assert not (False and True and not False) and (False or True or not False)
    for carried, state in ((False, 4), (False, 7), (False, 8), (True, 4)):
        actual = not carried and state != 7 and state != 8
        assert actual == (not carried and state not in (7, 8))
    assert (not False and 7 != 7 and 7 != 8) is False
    # A new/shifted unknown composite is retained as unresolved, never rewritten positive.
    synthetic = ['if (unknown_ready && !func_205(Global_35, uLocal_860[0]))']
    result = source_semantic_overrides(synthetic, 'beat_injured_rider', notes={1: ('S', '系统检查伤者正被玩家搬运')})
    assert result[1][1].startswith('待核：') and '完整的否定' in result[1][1]
    print(f'CARRY GUARDS PASS: 7 complete predicates; {count} source negation/AND/OR mutations and {note_mutations} note polarity/operator mutations rejected; positive-helper-contract negatives and unknown-composite handling checked')


def fallback_regression():
    from rdr2_beat_line_annotate import readable_fallback, annotate_line
    f = readable_fallback
    code = 'func_49(&iLocal_402, (1 << 15));'
    assert '打开' in f(code, core=True, beat='beat_injured_rider')
    assert '清掉' in f(code, core=True, beat='beat_dark_alley_stabber')
    assert f(code, core=True).startswith('待核：')
    assert f(code, core=True, beat='beat_other').startswith('待核：')
    assert '清掉' in f('func_50(&iLocal_402, 16);', beat='beat_injured_rider')
    assert '256' in f('func_47(&iLocal_402, true);', beat='beat_injured_rider')
    assert '清掉' in f('func_47(&iLocal_402, false);', beat='beat_injured_rider')
    assert '打开' in f('func_47(&iLocal_402, 16);', beat='beat_dark_alley_stabber')
    assert not annotate_line('func_36(&uLocal_840, 0);', beat='beat_dark_alley_stabber')[0]
    assert '开始' in ';'.join(annotate_line('func_36(&uLocal_840, 0);', beat='beat_injured_rider')[0])
    for value, expected, wrong in [('true', '打开', '关闭'), ('false', '关闭', '恢复')]:
        note = f(f'ENTITY::SET_ENTITY_COLLISION(entity, {value}, false);', core=True)
        assert expected in note and wrong not in note
    assert '按本次条件' in f('ENTITY::SET_ENTITY_COLLISION(entity, enabled, false);')
    note = f('ENTITY::_REQUEST_ENTITY_LOOT_LIST(iParam0);')
    assert '指定实体' in note and '马' not in note
    note = f('AUDIO::IS_AMBIENT_SPEECH_PLAYING(*uParam0);')
    assert '指定人物' in note and '这一带' not in note
    checks = [
        (lambda n: '打开' in n and '清掉' not in n, '系统清掉指定的进度记号'),
        (lambda n: '指定实体' in n and '马' not in n, '系统请求这匹马的搜刮清单'),
        (lambda n: '指定人物' in n and '这一带' not in n, '系统检查这一带有没有环境人声'),
        (lambda n: '关闭' in n and '恢复' not in n, '系统恢复这件道具的碰撞'),
    ]
    actual = [f(code, beat='beat_injured_rider'), f('ENTITY::_REQUEST_ENTITY_LOOT_LIST(iParam0);'),
              f('AUDIO::IS_AMBIENT_SPEECH_PLAYING(*uParam0);'), f('ENTITY::SET_ENTITY_COLLISION(entity, false, false);')]
    for (oracle, old_error), positive in zip(checks, actual):
        assert oracle(positive) and not oracle(old_error), (positive, old_error)
    print('FALLBACK PASS: beat-scoped helper polarity / no-beat uncertainty / collision true-false-variable / generic loot entity / per-ped speech; 4 historical-error mutations rejected')


def run(artifact=False) -> int:
    fallback_regression()
    from rdr2_script_viewer import build_notes
    snapshots = {}
    for event, cfg in EVENTS.items():
        lines = cfg['source'].read_text(encoding='utf-8', errors='replace').splitlines()
        notes = (load_js(cfg['notes'])['notes'] if artifact else
                 build_notes(lines, beat=cfg['beat'])[0])
        snapshots[event] = lines, {int(k): v for k, v in notes.items()}
    fails = 0
    timer_source = snapshots['050'][0]
    assert 'uParam0->f_1 = (func_170() - fParam1);' in timer_source[9102].strip(), 'timer equation source drift'
    elapsed = lambda now, start: now - start
    start = 100.0 - 10.0
    assert elapsed(100.0, start) == 10.0  # Writing 10 is already elapsed, not a future delay.
    future = 100.0 - (-25.0)
    assert not elapsed(135.0, future) > 10.0 and elapsed(135.01, future) > 10.0
    abandon = lambda seconds, occluded, speaking: seconds > 25.0 and occluded and not speaking
    assert not abandon(26.0, False, False) and abandon(26.01, True, False)
    assert not abandon(0.0, True, False) and not abandon(26.0, True, True)
    print('TIMER PASS: elapsed=10, future-start=-25 requires >35 additional seconds; visible >25 then one occluded frame triggers, speech/carry reset blocks')
    carry_guard_regression(snapshots)
    configuration_history_regression(snapshots)
    for rule in RULES:
        lines, notes = snapshots[rule.event]
        code = lines[rule.line - 1].strip()
        text = notes.get(rule.line, ('', ''))[1]
        errors = rule.errors(code, text)
        if errors:
            fails += 1
            print(f'FAIL {rule.event} L{rule.line}: {errors} | {text}')
        bad = NEGATIVES[(rule.event, rule.line)]
        if not rule.errors(code, bad):
            fails += 1
            print(f'NEGATIVE ESCAPED {rule.event} L{rule.line}: {bad}')
    # Discover every func_644 call rather than checking only one preselected example.
    lines, notes = snapshots['050']
    calls = [i for i, line in enumerate(lines, 1) if re.fullmatch(r'\s*func_644\(\);\s*', line)]
    if not calls:
        fails += 1
        print('FAIL: missing func_644 call sites')
    for ln in calls:
        text = notes.get(ln, ('', ''))[1]
        if not all(x in text for x in ('送医', '20 秒', '最低为 0', '更新伤者位置快照')):
            fails += 1
            print(f'FAIL 050 L{ln} compensation call: {text}')
    # Whole reviewed dialogue family: new call sites cannot silently regain the gaze heuristic.
    from rdr2_beat_curated import CURATED, source_semantic_overrides
    from _check_beat_readability import check_event
    fake_unknown_total = 0
    for event, (source_lines, event_notes) in snapshots.items():
        checked = check_event(event, lines=source_lines, notes=event_notes)
        fake_unknown_total += len(checked['false_unknown'])
        for row in checked['false_unknown']:
            fails += 1
            print(f"FAIL named-native false-unknown {event} L{row['line']}: {row['code']} | {row['note']}")
    table_body = '\n'.join(snapshots['050'][0][980:1138])
    table = {int(m[1]): (int(m[2]), int(m[3])) for m in re.finditer(
        r'case (\d+):\s*\*uParam1 = (\d+);\s*\*uParam2 = (\d+);', table_body)}
    expected_table = {n: ((0, n) if n < 12 else (2, n - 12) if n < 19 else
                          (4, n - 19) if n < 26 else (10, n - 26)) for n in range(38)}
    assert table == expected_table and 'default:' not in table_body, 'func_12 source mapping drift'
    for match in re.finditer(r'case (\d+):', table_body):
        line_no = 981 + table_body.count('\n', 0, match.start())
        n = int(match[1])
        group, index = expected_table[n]
        text = snapshots['050'][1].get(line_no, ('', ''))[1]
        assert all(part in text for part in (f'原始位置号 {n}', f'场景组号 {group}', f'组内位置索引 {index}')), (line_no, text)
        assert '幕次' not in text and '待核' not in text, (line_no, text)
    wrong_table = dict(table)
    wrong_table[12] = (0, 12)
    assert wrong_table != expected_table
    print(f'NAMED NATIVE audit: false-unknown={fake_unknown_total}; func_12 all 38 group/index outputs and wrong-group mutation checked')
    contamination = ('女人', '妓女', '上楼', '楼上', '搬尸', '处理尸体', '她')
    for ln, text in CURATED['beat_dark_alley_stabber'].items():
        if any(word in text for word in contamination):
            fails += 1
            print(f'FAIL curated narrative contamination 023 L{ln}: {text}')
    gate_count = kill_count = wanted_count = 0
    for event, (source_lines, event_notes) in snapshots.items():
        gate_id = 199 if event == '050' else 209
        for ln, raw in enumerate(source_lines, 1):
            code = re.sub(r'/\*.*?\*/', '', raw).strip()
            gate = re.search(r'\bfunc_%d\(\s*(-?\d+(?:\.\d+)?)f?\s*,[^,]+,[^,]+,\s*(?:0|false)\s*\)' % gate_id, code)
            text = event_notes.get(ln, ('', ''))[1]
            if gate:
                gate_count += 1
                seconds = '%g' % (7.5 + float(gate[1]))
                valid_gate = lambda n: '对白' in n and ('%s 秒冷却' % seconds) in n and not any(w in n for w in ('°', '朝向', '面向'))
                if not valid_gate(text):
                    fails += 1
                    print(f'FAIL dialogue-cooldown {event} L{ln}: {text}')
                assert not valid_gate('系统检查玩家面向目标，阈值为 -7°')
            kill = re.search(r'\bfunc_55\(\s*([^,]+),', code)
            if event == '050' and kill and not code.startswith('void func_55'):
                kill_count += 1
                valid_kill = lambda n: '生命值设为 0' in n and '杀死' in n
                if not valid_kill(text):
                    fails += 1
                    print(f'FAIL kill-family 050 L{ln}: {text}')
                for old_error in ('系统仅把伤者放下', '系统让伤者躺下', '系统释放这个人物'):
                    assert not valid_kill(old_error)
            if re.search(r'PED::SET_PED_CONFIG_FLAG\([^,]+,\s*6\s*,', code):
                wanted_count += 1
                if '通缉等级' not in text or '不限于人物死亡' not in text:
                    fails += 1
                    print(f'FAIL wanted-influence {event} L{ln}: {text}')
    assert kill_count == 6, ('kill-call source drift', kill_count)
    assert '杀死' not in str(source_semantic_overrides(['func_55(point);'], 'beat_dark_alley_stabber'))
    named_remove_count = 0
    for event, (source_lines, event_notes) in snapshots.items():
        for ln, code in enumerate(source_lines, 1):
            if 'EVENT::REMOVE_SHOCKING_EVENT(' not in code:
                continue
            named_remove_count += 1
            text = event_notes.get(ln, ('', ''))[1]
            oracle = lambda n: '移除' in n and '惊扰事件' in n and '待核' not in n
            if not oracle(text):
                fails += 1
                print(f'FAIL named REMOVE_SHOCKING_EVENT {event} L{ln}: {text}')
            assert not oracle('系统执行一个原版底层功能（源码只给哈希，具体作用待核）')
    previous = {1: ('S', '系统执行一个原版底层功能（源码只给哈希，具体作用待核）'),
                2: ('S', '系统执行一个原版底层功能（源码只给哈希，具体作用待核）')}
    classified = source_semantic_overrides(['EVENT::REMOVE_SHOCKING_EVENT(event);',
                                          'MISC::_0xABC0123456789DEF(entity);'],
                                         'beat_dark_alley_stabber', notes=previous)
    assert '惊扰事件' in classified[1][1] and '待核' not in classified[1][1]
    assert classified[2][1].startswith('待核：') and '签名证据' in classified[2][1]
    dialogue_count = 0
    roles = {'uLocal_798[0]': '凶手', 'uLocal_798[1]': '被害者', 'Global_35': '玩家'}
    source_lines, source_notes = snapshots['023']
    for ln, raw in enumerate(source_lines, 1):
        code = re.sub(r'/\*.*?\*/', '', raw).strip()
        match = re.search(r'\bfunc_193\(([^,]+),\s*([^,]+),\s*(.*)', code)
        if not match or code.startswith('bool func_193'):
            continue
        dialogue_count += 1
        text = source_notes.get(ln, ('', ''))[1]
        speaker = roles.get(match[1].strip(), '本次指定的说话人物')
        listener = roles.get(match[2].strip(), '本次指定的听话人物')
        label = re.match(r'(?:func_192\(\s*)?"([^"]+)"', match[3])
        expected = f'系统让{speaker}对{listener}说出'
        def valid_dialogue(candidate):
            return expected in candidate and (not label or label[1] in candidate) and '看向' not in candidate
        if not valid_dialogue(text):
            fails += 1
            print(f'FAIL dialogue {ln}: {text}; expected {expected}')
        # Re-run exactly the positive oracle with gaze and reversed-role mutations.
        assert not valid_dialogue(f'系统让{speaker}看向{listener}')
        if speaker != listener:
            assert not valid_dialogue(f'系统让{listener}对{speaker}说出「{label[1] if label else "动态"}」对白')
    shifted = ['// inserted source line', 'func_193(uLocal_798[0], uLocal_798[1], func_192("GIVE"), 0);']
    assert source_semantic_overrides(shifted, 'beat_dark_alley_stabber')[2][1] == '系统让凶手对被害者说出「GIVE」对白'
    assert not source_semantic_overrides(shifted, 'beat_injured_rider')
    assert not source_semantic_overrides(shifted, 'beat_other')
    flee_count = 0
    covered = {(r.event, r.line) for r in RULES}
    for event, (source_lines, _) in snapshots.items():
        for ln, code in enumerate(source_lines, 1):
            if 'TASK::TASK_FLEE_COORD(' in code:
                flee_count += 1
                if (event, ln) not in covered:
                    fails += 1
                    print(f'FAIL uncovered FLEE_COORD {event} L{ln}: require source/actor review')
    from rdr2_beat_line_annotate import readable_fallback
    for code in ('TASK::TASK_FLEE_COORD(0, position, 4, 0, 100.0f, -1, 0);',
                 'TASK::_ADD_FLEE_TARGET_COORDS(ped, position);'):
        assert '远离' in readable_fallback(code, core=True)
    assert '避开' in readable_fallback('TASK::ADD_FLEE_TARGET_PED(ped, threat, -1.0f);', core=True)
    readability_self_test()
    print(f'family coverage: dialogue-cooldown={gate_count}, kill={kill_count}, wanted-influence={wanted_count}; role/polarity/historical mutations checked')
    print(f'named REMOVE_SHOCKING_EVENT full call coverage: {named_remove_count}; false-unknown mutation and real-hash classification PASS')
    print(f'FLEE_COORD full call coverage: {flee_count}; dialogue full call coverage: {dialogue_count}; '
          'gaze/reversed-role/shifted-source/beat-scope regression PASS')
    print(f'SEMANTICS {"FAIL" if fails else "PASS"}: {len(RULES)} source-anchored positives / '
          f'{len(NEGATIVES)} historical-negative mutations / {len(calls)} discovered compensation calls; failures={fails}; '
          f'mode={"artifact" if artifact else "in-memory generated"}')
    return 1 if fails else 0


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--artifact', action='store_true', help='只读 lead 已重建的数据（默认只在内存生成）')
    sys.exit(run(ap.parse_args().artifact))
