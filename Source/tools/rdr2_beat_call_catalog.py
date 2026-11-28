#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""116 个 beat 脚本的「原生调用目录」：把控制角色表现/任务提示/UI 的调用按类抽出来。

目的：复刻学习时不用逐行翻 119 个 `.c`，先看"哪一类调了哪些函数、各多少次、在哪一行"。

用法：
    python -X utf8 tools/rdr2_beat_call_catalog.py            # 生成 CSV + 控制台摘要
    python -X utf8 tools/rdr2_beat_call_catalog.py --top 60   # 控制台多打几条

输出（export/story/）：
    beat_native_calls.csv      | beat, namespace, native, count, first_line   （逐 beat 逐函数）
    beat_native_summary.csv    | namespace, calls, distinct, beats            （按类汇总）
"""
import argparse
import collections
import csv
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BEATS = os.path.join(ROOT, '大镖客2随机事件分析', '01_原材料', '01_游戏脚本')
OUT = os.path.join(ROOT, 'export', 'story')

SKIP = {'beat_author', 'beat_diagnostics', 'beat_layout_editor'}

# 命名空间 -> 人话类别 / 复刻时关心什么
CATEGORY = {
    'TASK': ('移动/行为', '走位、跟随、上车、搜刮、瞄准、进入掩体'),
    'ANIMSCENE': ('动画场景', '播放/绑定动画场景（beat 里最常见的"演出"）'),
    'ANIM': ('动画', '播放/混合动画片段、动画字典加载'),
    'PED': ('人物', '生成/装备/表情/受伤/坐骑'),
    'ENTITY': ('实体', '坐标、朝向、可见性、是否存在'),
    'PLAYER': ('玩家', '玩家 ped、控制开关、输入屏蔽'),
    'AI': ('AI 行为', '任务型 AI、警戒、目标优先级'),
    'OBJECT': ('道具', '门/箱子/尸体/道具的开关与状态'),
    'VOLUME': ('区域', '触发体/禁行区/搜索区'),
    'CAM': ('镜头', '过场/跟随/镜头提示'),
    'HUD': ('任务提示/UI', '目标文字、提示、小地图、血条、通知'),
    'UI': ('任务提示/UI', '界面、帮助文本、按键提示、字幕'),
    'AUDIO': ('语音/音效', '说话函数、音乐、音效、对话'),
    'GRAPHICS': ('画面', '粒子/贴花/时间'),
    'MISC': ('杂项', '时间、随机、位操作'),
    'WEAPON': ('武器', '给武器/开火/弹道'),
    'FIRE': ('火焰', '点火/火势'),
    'PHYSICS': ('物理', '布娃娃/力/碰撞'),
    'NETWORK': ('网络', '联机判定（SP 里基本是常量）'),
    'SOCIALCLUB': ('平台', '成就/统计'),
    'STATS': ('平台', '统计'),
    'STREAMING': ('流式加载', '请求/释放模型'),
    'INTERIOR': ('室内', '室内开关'),
    'PATH': ('寻路', '路径点'),
    'VEHICLE': ('载具', '马车/船'),
    'ITEMSET': ('道具集', '道具集增删'),
    'DATAFILE': ('存档', '存档标记'),
    'DECISIONEVENT': ('AI 事件', '发送/响应 AI 事件'),
    'SHAPETEST': ('射线', '射线/地面检测'),
    'ZONE': ('区域', '地名/区域'),
    'POSSE': ('帮派', '帮派成员'),
    'TEXTURE': ('贴图', ''),
    'BUILTIN': ('内建运算', 'VM 层的 mul/float/vector/字符串拼装（不是游戏 API）'),
    'DECORATOR': ('装饰器变量', '跨脚本共享变量（DECOR_*），事件里常用来记标记'),
    'MAP': ('地图数据', '地图/标记/地名查询'),
    'PAD': ('输入', '按键屏蔽/输入状态（和 UI 提示成对出现）'),
    'SCRIPT': ('脚本工具', '计时器/事件/脚本事件参数'),
    'CAMERA': ('镜头', '过场/跟随/镜头提示'),
}

NS_CALL = re.compile(r'\b([A-Z][A-Z0-9_]*)::([A-Z][A-Z0-9_]+)\s*\(')
FUNC_CALL = re.compile(r'(?<![\w:])(func_\d+)\s*\(')


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--top', type=int, default=40)
    a = ap.parse_args(argv)
    os.makedirs(OUT, exist_ok=True)

    files = [f for f in sorted(os.listdir(BEATS)) if f.startswith('beat_') and f.endswith('.c')
             and f[:-2] not in SKIP]
    per_beat = {}
    total = collections.Counter()
    first_line = {}
    for fn in files:
        beat = fn[:-2]
        cnt = collections.Counter()
        fl = {}
        with open(os.path.join(BEATS, fn), encoding='utf-8', errors='replace') as f:
            for i, line in enumerate(f, 1):
                for m in NS_CALL.finditer(line):
                    key = (m.group(1), m.group(2))
                    cnt[key] += 1
                    fl.setdefault(key, i)
                for m in FUNC_CALL.finditer(line):
                    key = ('LOCAL', m.group(1))
                    cnt[key] += 1
                    fl.setdefault(key, i)
        per_beat[beat] = (cnt, fl)
        for k, v in cnt.items():
            total[k] += v

    p1 = os.path.join(OUT, 'beat_native_calls.csv')
    with open(p1, 'w', encoding='utf-8-sig', newline='') as f:
        w = csv.writer(f)
        w.writerow(['beat', 'namespace', 'native', 'category', 'count', 'first_line'])
        for beat, (cnt, fl) in sorted(per_beat.items()):
            for (ns, name), c in cnt.most_common():
                cat = CATEGORY.get(ns, ('本地函数' if ns == 'LOCAL' else ns, ''))[0]
                w.writerow([beat, ns, name, cat, c, fl[(ns, name)]])

    ns_tot = collections.Counter()
    ns_distinct = collections.Counter()
    ns_beats = collections.defaultdict(set)
    seen = collections.defaultdict(set)
    for beat, (cnt, _fl) in per_beat.items():
        for (ns, name), c in cnt.items():
            ns_tot[ns] += c
            ns_beats[ns].add(beat)
            if name not in seen[ns]:
                seen[ns].add(name)
                ns_distinct[ns] += 1
    p2 = os.path.join(OUT, 'beat_native_summary.csv')
    with open(p2, 'w', encoding='utf-8-sig', newline='') as f:
        w = csv.writer(f)
        w.writerow(['namespace', 'category', 'calls', 'distinct', 'beats'])
        for ns, c in ns_tot.most_common():
            cat = CATEGORY.get(ns, ('本地函数' if ns == 'LOCAL' else ns, ''))[0]
            w.writerow([ns, cat, c, ns_distinct[ns], len(ns_beats[ns])])

    print('beat 脚本 %d 个；命名空间 %d 个；原生调用点合计 %d' % (
        len(files), len(ns_tot) - 1, sum(v for k, v in ns_tot.items() if k != 'LOCAL')))
    print('\n%-12s %-12s %8s %8s %6s' % ('namespace', '类别', 'calls', 'distinct', 'beats'))
    for ns, c in ns_tot.most_common(18):
        cat = CATEGORY.get(ns, ('本地函数' if ns == 'LOCAL' else ns, ''))[0]
        print('%-12s %-12s %8d %8d %6d' % (ns, cat, c, ns_distinct[ns], len(ns_beats[ns])))
    print('\n最常用的 30 个原生函数：')
    for (ns, name), c in total.most_common(a.top):
        if ns == 'LOCAL':
            continue
        print('  %-3d %-10s %s' % (c, ns, name))
    print('\n→ %s\n→ %s' % (p1, p2))
    return 0


if __name__ == '__main__':
    sys.exit(main())
