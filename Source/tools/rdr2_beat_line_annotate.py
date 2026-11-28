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
    (r'func_199\(([-\d.]+)f', '朝向/视线判定 阈值 \\1°'),
    (r'func_203\(&(\w+),\s*([\d.]+)f\)', '等待 \\2 秒（\\1）'),
    (r'func_209\(&(\w+),\s*([\d.]+)f\)', '每 \\2 秒触发一次（\\1）'),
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
    (r'ENTITY::GET_CARRIABLE_ENTITY_STATE\(([^)]+)\)', '可搬运状态（4=被背起 5=被扛 6/8=其它）'),
    (r'AUDIO::STOP_PED_SPEAKING', '停止说话'),
    (r'AUDIO::IS_ANY_SPEECH_PLAYING', '是否有人在说话'),
    (r'UIFEED::UI_FEED_CLEAR_CHANNEL', '清通知栏频道'),
    (r'func_195\((\d+),', '演出/表情事件 \\1'),
    (r'func_198\(&(\w+),\s*([\d.]+)f', '入口条件组（\\1，半径 \\2）'),
    (r'func_200\(([^,]+),\s*joaat\("([A-Z0-9_]+)"\)\)', '是否在执行任务 \\2'),
    (r'func_205\(([^,]+),\s*([^)]+)\)', '玩家是否在操作 \\2'),
    (r'func_214\(([^,]+),\s*1,\s*1\)', '与玩家的距离（\\1）'),
]


def annotate_line(s):
    """返回 (注释, 具体化后的补充)。"""
    notes = []
    extra = []
    for rx, tpl in RULES:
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
        notes, extra = annotate_line(raw)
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
