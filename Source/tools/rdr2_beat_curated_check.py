# -*- coding: utf-8 -*-
"""人工校订层的机械校验：把"名词/数字/正负"三类错误在进交付前挡下来。

监督 agent 的 r4 报告里 5 处事实错误，4 处能被这三条规则挡住：
  ① 实体对照：说"马"就必须在相邻行出现 uLocal_860[1]/HORSE；说"医生"要有 sLocal_740；
     说"他"要有 uLocal_860[0]（Global_35 只算玩家）。
  ② 数字对照：出现"N 秒 / N 米"必须在相邻 ±2 行找到同一个常量。
  ③ 正负对照：写"还没…"而该行是正向 func_21，或写"已经…"而该行是 !func_21 → 报错。

用法：
    python -X utf8 tools/rdr2_beat_curated_check.py --beat beat_injured_rider
退出码 1 = 有硬错误。
"""
import argparse
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BEATS = os.path.join(ROOT, '大镖客2随机事件分析', '01_原材料', '01_游戏脚本')
sys.path.insert(0, os.path.join(ROOT, 'tools'))
from rdr2_beat_curated import CURATED, ENTITY_HINTS  # noqa: E402

# 只有"对实体存在/动作下断言"的句式才查实体，避免"医生点/医生演出/扶上马"这类说法被误报
CLAIM = [
    (re.compile(r'马(还在|不在|掉下|没在马上|水里)'), '马'),
    (re.compile(r'(被牵着的马|那匹马)'), '马'),
    (re.compile(r'医生(还在|不在|到位|生成|演到|开口)'), '医生'),
    (re.compile(r'(尸体|伤者|他)(还在|不在|倒在地上|瘫|死的)'), '他'),
]



# 每个计时器在全文里只允许一种叫法（监督 agent 的 r6 报告给的表）
TIMER_NAMES = {
    'uLocal_951': '背起保护',
    'uLocal_303': '过渡',
    'uLocal_903': '送医',
    'uLocal_963': '多久没动',
    'uLocal_936': '提示冷却',
    'uLocal_912': '演出节拍',
    'uLocal_906': '阶段 3 等待',
    'uLocal_957': '10 秒闸门',
    'uLocal_945': '喊话冷却',
    'uLocal_966': '放弃冷却',
}
TIMER_TEXT = ['背起保护', '过渡计时', '送医计时', '多久没动', '提示冷却', '演出节拍', '阶段 3 等待', '10 秒闸门']


def timer_errors(ln, code, txt):
    """⑥ 计时器名一致性：这行操作的是哪个计时器，就只能用那个名字。"""
    out = []
    vars_here = set(re.findall(r'func_(?:36|33|168|173)\(&?(uLocal_\d+)', code))
    if not vars_here:
        return out
    claimed = [s for s in TIMER_TEXT if s in txt]
    if not claimed:
        return out
    for v in vars_here:
        want = TIMER_NAMES.get(v)
        if want and not any(want in s for s in claimed):
            out.append((ln, '这行是计时器 %s（%s），注释写成了「%s」' % (v, want, claimed[0]), txt))
    return out


def check(beat):
    src = os.path.join(BEATS, beat + '.c')
    lines = open(src, encoding='utf-8', errors='replace').read().split('\n')
    rows = {ln: txt for ln, txt in CURATED.get(beat, {}).items()}
    errs, warns = [], []
    for ln, txt in sorted(rows.items()):
        if not (1 <= ln <= len(lines)):
            errs.append((ln, '行号越界', txt))
            continue
        here = lines[ln - 1]
        win = '\n'.join(lines[max(0, ln - 3):ln + 2])
        wide = '\n'.join(lines[max(0, ln - 7):ln + 6])
        # ① 实体断言（按该 beat 的实体表）
        hints = ENTITY_HINTS.get(beat, {})
        is_header = bool(re.match(r'\s*(case\s|switch\s*\(|break\s*;)', here))
        for rx, noun in CLAIM:
            if not rx.search(txt) or is_header:
                continue
            pats = hints.get(noun)
            if not pats:
                continue
            if not any(re.search(p, win) for p in pats):
                errs.append((ln, '对「%s」下了断言，但相邻行没有对应对象（可接受：%s）'
                             % (noun, ' / '.join(pats)), txt))
        # ② 数字：只查条件行（if ...），范围放宽到 ±6
        if re.match(r'\s*(?:else\s+)?if\s*\(', here):
            for m in re.finditer(r'(\d+(?:\.\d+)?)\s*(秒|米)', txt):
                v = m.group(1)
                vv = v.rstrip('0').rstrip('.') if '.' in v else v
                if not re.search(r'\b%s(\.0+)?f?\b' % re.escape(vv), wide):
                    errs.append((ln, '写了 %s%s，但附近没有这个常量' % (v, m.group(2)), txt))
        # ③ 名词↔实体一致性
        if 'sLocal_740.f_101' in here and '伤者' in txt and ('演到' in txt or '正在播' in txt or '演到关键帧' in txt):
            errs.append((ln, '动画事件挂在医生（sLocal_740.f_101）上，但写成"伤者演到/正在播"', txt))
        if ('uLocal_860[0]' in here and 'sLocal_740' not in here
                and '医生' in txt and '他' not in txt and '伤者' not in txt):
            warns.append((ln, '代码是伤者，但只写了"医生"', txt))
        errs.extend(timer_errors(ln, here, txt))
        # ④ 命名
        if re.search(r'\bPBL\d', txt):
            errs.append((ln, 'PBLn 旧命名（应写 DIA_0x / SURGERY_*）', txt))
    # ⑤ 同字段语义冲突：同一个 f_4x = N 不能有两种相反说法
    groups = {}
    for ln, txt in rows.items():
        m = re.search(r'sLocal_423\.f_(\d+)\s*=\s*(\d+)', lines[ln - 1]) if 1 <= ln <= len(lines) else None
        if m:
            groups.setdefault((m.group(1), m.group(2)), []).append((ln, txt))
    ANTONYM = [('帮成', '没帮成'), ('成功', '失败'), ('活着', '死了')]
    for key, items in groups.items():
        blob = '｜'.join(x[1] for x in items)
        for a, b in ANTONYM:
            if a in blob and b in blob:
                for ln, txt in items:
                    if b in txt or a in txt:
                        errs.append((ln, 'f_%s = %s 有相反说法（%s / %s）' % (key[0], key[1], a, b), txt))
    return rows, errs, warns


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--beat', default='beat_injured_rider')
    a = ap.parse_args(argv)
    rows, errs, warns = check(a.beat)
    print('%s：人工校订 %d 行；硬错误 %d；提示 %d' % (a.beat, len(rows), len(errs), len(warns)))
    for ln, why, txt in errs:
        print('  [ERR ] %5d  %s｜%s' % (ln, why, txt[:60]))
    for ln, why, txt in warns:
        print('  [WARN] %5d  %s｜%s' % (ln, why, txt[:60]))
    return 1 if errs else 0


if __name__ == '__main__':
    sys.exit(main())
