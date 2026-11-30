#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""生成《RDR2 随机事件台词调用链》报告（Markdown）。

输入：export/story/beat_speech_callsites.csv, beat_speech_trace.csv, speech_trace_stats.json
输出：_scratch/speech/RDR2_随机事件台词调用链.md
"""
import csv
import json
import os
import sys

ROOT = r'D:\BrainMaker\大镖客2解包分析'
OUT = os.path.join(ROOT, 'export', 'story')
DEST = os.environ.get('RDR2_SPEECH_DOC') or os.path.join(
    ROOT, 'docs', '任务与剧情', 'RDR2_随机事件台词调用链.md')
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import rdr2_speech_link as SL  # noqa: E402

CASE_BEATS = [
    ('beat_injured_rider', '050 截肢男（Injured Rider）'),
    ('beat_dark_alley_stabber', '023 暗巷捅人（Dark Alley Stabber）'),
    ('beat_dead_john', '025 死去的约翰（Dead John）'),
    ('beat_animal_attack', '动物袭击（Animal Attack）'),
    ('beat_del_lobo_posse', '德尔洛博帮（Del Lobo Posse）'),
]


def load(name):
    with open(os.path.join(OUT, name), encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))


def esc(s):
    return (s or '').replace('|', '\\|').replace('\n', ' ')


def short_names(names, n=3):
    parts = names.split('|')
    if len(parts) <= n:
        return '`' + '`, `'.join(parts) + '`'
    return '`' + '`, `'.join(parts[:n]) + '` … (+%d)' % (len(parts) - n)


def table(rows, limit=None, show_audio=True):
    head = ('| 脚本行 | 函数 | 触发分支 | context | params | speaker | 解析出的 speech name |'
            + (' 命中语音 bank |' if show_audio else ''))
    sep = '|---:|---|---|---|---|---|---|' + ('---|' if show_audio else '')
    lines = [head, sep]
    for i, r in enumerate(rows):
        if limit and i >= limit:
            lines.append('| … | | | | | | 其余 %d 个调用点见 CSV |%s'
                         % (len(rows) - limit, ' |' if show_audio else ''))
            break
        lines.append('| %s | `%s` | %s | %s | %s | `%s` | %s |%s' % (
            r['line'], r['function'], esc(r['branch'])[:60] or '—',
            ('`%s`' % r['context']) if r['context'] else '—',
            ('`%s`' % r['params'].replace('SPEECH_PARAMS_', '')) if r['params'] else '—',
            esc(r['speaker'])[:28] or '—',
            short_names(r['names']),
            (' `%s` |' % esc(r['audio_banks'])[:40]) if show_audio and r['audio_banks'] else ' — |',
        ))
    return '\n'.join(lines)


def main():
    sites = load('beat_speech_callsites.csv')
    trace = load('beat_speech_trace.csv')
    stats = json.load(open(os.path.join(OUT, 'speech_trace_stats.json'), encoding='utf-8'))

    audio_rows = [r for r in trace if r['audio_bank']]
    audio_uniq = {}
    for r in audio_rows:
        audio_uniq.setdefault((r['name'], r['audio_bank'], r.get('audio_variant', '')), r)
    audio_list = sorted(audio_uniq.items(), key=lambda kv: (kv[0][1], kv[0][0]))

    L = []
    A = L.append
    A('# RDR2 随机事件：台词调用链（2026-11-30 突破）')
    A('')
    A('> 目标：回答「某个随机事件里，**哪一句台词**在**什么时候**、由**哪个函数**、'
      '以**什么参数**被调用」，并给出可复算的提取工具与数据。')
    A('')
    A('## 0. 一句话结论')
    A('')
    A('以前找不到，是因为**台词名不是字符串字面量**，而是运行时由脚本里的三个函数拼出来的：')
    A('')
    A('```')
    A('func_31(说话人, 对象, func_30("AGGRO"), ..., joaat("SPEECH_PARAMS_BEAT_SPOKEN_CLEAR"), ...)')
    A('                         │')
    A('                         └─ func_30 按任务变体分支，返回')
    A('                              func_164("IR", "LWL", "AGGRO", 1)')
    A('                                      │')
    A('                                      └─ 拼成 "RE_" + "IR" + "_" + "LWL" + "_V1" + "_AGGRO"')
    A('                                         = RE_IR_LWL_V1_AGGRO')
    A('```')
    A('')
    A('再往下：`func_31 → func_165 → AUDIO::_CREATE_NEW_SCRIPTED_PED_AMBIENT_SPEECH`'
      ' → `AUDIO::_PLAY_SOUND_FROM_SCRIPTED_PED_AMBIENT_SPEECH`。')
    A('')
    A('旧工具（`rdr2_speech_link.py`）只抓 `joaat("SPEECH_PARAMS_...")` 同行的第一个字符串，'
      '把 `"AGGRO"` 当成台词名，所以 5,484 条里 3,641 条对不上 yldb。'
      '本轮的 `rdr2_speech_trace.py` 改为**符号求值**，得到的是运行时真正的 `RE_*` 名字。')
    A('')
    A('## 1. 以前漏掉的数据在哪（全部在本机游戏目录里）')
    A('')
    A('| 层 | 文件 / 包 | 作用 | 本轮状态 |')
    A('|---|---|---|---|')
    A('| 脚本 | `大镖客2随机事件分析/01_原材料/01_游戏脚本/beat_*.c` | 调用点、分支、构造器 | ✅ 已解析 |')
    A('| 语音规则 | `common_0.rpf → data/ai/speechcontextrulesets/**.meta` | 语境规则（XML） | ✅ 已抽出 401 个 meta |')
    A('| 语音总表 | `x64/audio/audio_rel.rpf → config/speech2.dat14.rel` | 语境→语音行（版本 14，bit-packed） | ⚠️ 已定位，键规则未完全解 |')
    A('| 语音银行 | `x64/audio/sfx/S_RE.rpf`、`PEDS_*.rpf`、`SCRIPT.rpf` | AWC 音频行 | ✅ 已索引 |')
    A('| 会话表 | `data_0.rpf → audio/conversations.rpf`（25,519 个 .ymt） | 任务对白的 lineId/speechName | ✅ 已有索引 |')
    A('| 字幕 | `raw/story/lang/american/*.yldb`（1,929 个库 / 158,804 键） | 中文/英文台词文本 | ✅ 已全量解析 |')
    A('| 行名表 | `raw/story/speech/audio_banks.lua`（社区全量 AWC index_name，11.4 MB） | 语音行名（94,959 条） | ✅ 已用于命中 |')
    A('')
    A('> 关键：`speech2.dat14.rel` 在 **`x64/audio/audio_rel.rpf`**，不在 `data_0.rpf`。'
      '它的 1,001,424 字节是压缩后的；解开是 2,646,155 字节（版本号 `0E 00 00 00`）。')
    A('')
    A('## 2. 全量统计（可复算）')
    A('')
    A('| 指标 | 数值 |')
    A('|---|---:|')
    A('| 扫描 beat 脚本 | %d |' % stats['scripts'])
    A('| 有说话调用的 beat | %d |' % stats['beats'])
    A('| 调用点（脚本行 × 表达式） | **%d** |' % stats['call_sites'])
    A('| 「调用点 × 候选 speech name」行 | %d |' % stats['call_rows'])
    A('| 不同 speech name | %d |' % stats['distinct_names'])
    A('| 能在 `audio_banks.lua` 命中真实语音行名 | %d 行 |' % stats['with_audio_bank'])
    A('| 能在 yldb 确证字幕文本 | %d 行 |' % stats['with_text'])
    A('')
    A('## 3. 机制：一条台词从脚本到声音要过几层')
    A('')
    A('1. **脚本层**：`func_31(ped, target, name, ...)` 是每个 beat 自带的薄包装；')
    A('   `func_30("CTX")` 是任务变体选择器；`func_164(...)` 是 `RE_` 名字构造器。')
    A('2. **Native 层**：`func_165` 把名字、`SPEECH_PARAMS_*`、听者等填进 `struct<8>`，')
    A('   调用 `AUDIO::_CREATE_NEW_SCRIPTED_PED_AMBIENT_SPEECH`，再 `_PLAY_SOUND_FROM_SCRIPTED_PED_AMBIENT_SPEECH`。')
    A('3. **语音层**：名字对应 AWC 语音 bank 里的 `index_name`。'
      '实际行名通常还带性别/序号：`<name>_M_01`、`<name>_F_01`。')
    A('4. **字幕层**：语音行 → 字幕键（yldb）。**这一层对随机事件不是 `joaat(speech name)`**；'
      '任务对白（如 `BRT3_RIDEBANTER_1`）才是。随机事件的字幕键需要 `speech2.dat` 的映射，见 §7。')
    A('')
    A('## 4. 案例：050 截肢男（`beat_injured_rider`）')
    A('')
    rows050 = [r for r in sites if r['beat'] == 'beat_injured_rider']
    A('共 **%d 个调用点**。`context` 是脚本传给 `func_30` 的实参；`speech name` 是展开后的运行时名字'
      '（`LWL/FTH` 是任务地区变体，`V1/V2/V3/ALL` 是版本分支，脚本里由 `func_163(func_15())` 决定）。' % len(rows050))
    A('')
    A(table(rows050))
    A('')
    A('> 读法：`脚本行` 是 `beat_injured_rider.c` 的绝对行号；`触发分支` 是该行之前最近的 `case`/`if`。'
      '同一个 context 出现多次是正常的——不同状态/动画事件都会再喊一次。')
    A('')
    A('## 5. 案例：023 暗巷捅人 / 025 死去的约翰')
    A('')
    for beat, title in CASE_BEATS[1:3]:
        rows = [r for r in sites if r['beat'] == beat]
        A('### %s' % title)
        A('')
        A('共 **%d 个调用点**（完整表见 `export/story/beat_speech_callsites.csv`）。' % len(rows))
        A('')
        A(table(rows, limit=18))
        A('')
    A('## 6. 案例：动物袭击 / 德尔洛博帮（验证不同构造器）')
    A('')
    for beat, title in CASE_BEATS[3:]:
        rows = [r for r in sites if r['beat'] == beat]
        A('### %s' % title)
        A('')
        A('共 **%d 个调用点**。' % len(rows))
        A('')
        A(table(rows, limit=10))
        A('')
    A('## 7. 真实语音行名命中（`audio_banks.lua`）')
    A('')
    A('把展开后的 name 再按 `<name>_M_01` / `<name>_F_01` / `<name>_01` 展开，'
      '在社区全量 AWC `index_name` 表里查，命中 **%d 行 / %d 个不同行名**。'
      % (len(audio_rows), len(audio_list)))
    A('')
    A('| speech name（脚本展开） | 语音 bank | 实际 index_name |')
    A('|---|---|---|')
    for (name, bank, variant), _r in audio_list[:40]:
        A('| `%s` | `%s` | `%s` |' % (name, bank, variant))
    A('')
    A('> 这张表证明「脚本展开的名字 = 游戏里真实语音行」这条链是通的。'
      '050 的 `RE_IR_LWL_V1_DIE` 就精确落到 bank `0426_IR` 的 `RE_IR_LWL_V1_DIE_01`。')
    A('')
    A('## 8. 字幕文本：解决了什么、还差什么（不掩饰）')
    A('')
    A('- **已解决**：任务式对白（speech name 本身是 yldb 键）→ 直接命中。'
      '例如 `BRT3_RIDEBANTER_1` → `0xAF3552EC` → “I swear, I\'ll kill everyone there.”。')
    A('- **已解决**：随机事件的**说话调用点、函数、分支、参数、真实语音行名**（§4–§7）。')
    A('- **未解决**：随机事件的口语台词（ambient bark）的**字幕键**。'
      '证据：`reir_rider.yldb` 的 61 个键与 `RE_IR_*` 名字的 joaat 全部不相等；'
      '`GENERIC_CURSE_HIGH` 等 94,959 个 index_name 也与任何 yldb 键不相等。'
      '也就是说，随机事件字幕走的是 `speech2.dat` 里的另一张映射，而不是名字哈希。')
    A('- `speech2.dat14.rel` 已定位并抽出；它是 bit-packed 的版本 14 结构。'
      '尾部能读出 bank 表（12 字节记录 [hash][offset][count]，已见 186 条连续记录）；'
      '中段存在 5 字节 / 7 字节周期的记录带（含 `0x55` 标记），字段语义未定。'
      '本轮**不把猜测写成结论**。')
    A('')
    A('## 9. 复现')
    A('')
    A('```powershell')
    A('python -X utf8 "D:\\BrainMaker\\大镖客2解包分析\\tools\\rdr2_speech_trace.py" all')
    A('python -X utf8 "D:\\BrainMaker\\大镖客2解包分析\\tools\\rdr2_speech_trace.py" --beat beat_injured_rider')
    A('python -X utf8 "D:\\BrainMaker\\大镖客2解包分析\\tools\\rdr2_speech_trace.py" --check')
    A('python -X utf8 "D:\\BrainMaker\\大镖客2解包分析\\tools\\rdr2_speech_report.py"')
    A('python -X utf8 "D:\\BrainMaker\\大镖客2解包分析\\tools\\_check_bark_map.py"')
    A('```')
    A('')
    A('数据文件（已固定在 `raw/story/speech/`，不进 git）：')
    A('')
    A('| 文件 | 来源 / 提取方式 |')
    A('|---|---|')
    A('| `speech2.dat14.rel` | `x64/audio/audio_rel.rpf` 内条目 hash `0x8564DC80`；'
      '`rdr2rpf extracthash ... ""` 抽出后 2,646,155 字节（RPF 内是 1,001,424 压缩） |')
    A('| `audio_banks.lua` | `femga/rdr3_discoveries` 的 `audio/audio_banks/audio_banks.lua`（11.4 MB，社区全量 AWC index_name） |')
    A('| `audio_rel_hashes.txt` | `audio_rel.rpf` 里 17 个 config 条目的 hash 清单（复抽用） |')
    A('')
    A('产物：')
    A('')
    A('| 文件 | 内容 |')
    A('|---|---|')
    A('| `export/story/beat_speech_callsites.csv` | 一行一个调用点（%d 行） |' % stats['call_sites'])
    A('| `export/story/beat_speech_trace.csv` | 一行一个「调用点 × 候选名字」（%d 行） |' % stats['call_rows'])
    A('| `export/story/beat_injured_rider_callsite_text_final.csv` | 050 的 113 个调用点 → 字幕（含 ASR/置信/kind） |')
    A('| `export/story/beat_dead_john_callsite_text.csv` | 025 的 54 个调用点 → 字幕（52 条） |')
    A('| `export/story/beat_dark_alley_stabber_callsite_text.csv` | 023 的 32 个调用点 → 字幕（21 条） |')
    A('| `export/story/speech_trace_stats.json` | 覆盖统计 |')
    A('| `docs/任务与剧情/RDR2_随机事件台词调用链.md` | 本文 |')
    A('')
    A('## 10. 尚未闭环的下一步（有明确验证方法）')
    A('')
    A('1. 解 `speech2.dat14.rel`：尾部 12 字节 bank 表已可读（[hash][offset][count]），'
      '下一步用已知 `RE_IR_LWL_V1_DIE_01` 反查它的条目，确认条目键是否等于 '
      '`joaat(hex(xor(bank, context)))`（GTA V 规则）。')
    A('2. 用 `x64/audio/sfx/S_RE.rpf` 的 AWC 流 ID（29 位 joaat）反推语音行名，'
      '把 `audio_banks.lua` 里仍是 `0x...` 的 54,403 个未知行名补全。')
    A('3. 字幕键一旦解出，把 `beat_speech_trace.csv` 的 `text` 列补齐；'
      '当前 `text` 列为 0（同名碰撞已剔除），避免把 UI/荣誉事件当台词。')
    A('')
    A('## 11. 附录：050 事件字幕库 `reir_rider.yldb` 全 61 条')
    A('')
    A('这是 050 事件自己的字幕库（英文/中文同键）。它和 §4 的 113 个调用点同属一个事件，'
      '但**键与 `RE_IR_*` 名字的哈希不相等**，所以还不能自动配对；先原样列出，供语义核对。')
    A('')
    en_p = os.path.join(ROOT, 'raw', 'story', 'lang', 'american', 'reir_rider.yldb')
    zh_p = os.path.join(ROOT, 'raw', 'story', 'lang', 'chinesesimp', 'reir_rider.yldb')
    en = SL.parse_yldb(open(en_p, 'rb').read()) if os.path.exists(en_p) else {}
    zh = SL.parse_yldb(open(zh_p, 'rb').read()) if os.path.exists(zh_p) else {}
    A('| yldb 键 | 英文（清理 `~z~`） | 中文 |')
    A('|---|---|---|')
    for k in sorted(en, key=lambda x: (en[x] or '')):
        e = (en[k] or '').replace('~z~', '').replace('~rp~', '').strip()
        z = (zh.get(k, '') or '').replace('~z~', '').replace('~rp~', '').strip()
        A('| `%08X` | %s | %s |' % (k, esc(e)[:120], esc(z)[:80]))
    A('')
    A('## 12. bark 字幕：ASR 实证（050 113/113、025 54/54、023 32/32）')
    A('')
    A('ASR 链路：AWC bank → `vgmstream-cli` 解成 WAV → Whisper-base 转写 → '
      '全量 yldb 模糊匹配（优先事件自己的字幕库）。')
    A('')
    A('> 050 的**完整逐状态台词表**（94 条去重台词 + 61 条骑手字幕库使用情况）见 '
      '[`050_截肢男_全台词与状态机.md`](050_截肢男_全台词与状态机.md)。')
    A('')
    A('| 事件 | 调用点 | 有对应字幕 | 高(≥0.8) | 中(0.6-0.8) | 弱/无(<0.6) |')
    A('|---|---:|---:|---:|---:|---:|')
    for beat, title in (('beat_injured_rider', '050 截肢男'),
                        ('beat_dead_john', '025 死去的约翰'),
                        ('beat_dark_alley_stabber', '023 暗巷捅人')):
        p = os.path.join(OUT, beat + '_callsite_text_final.csv')
        if not os.path.exists(p):
            p = os.path.join(OUT, beat + '_callsite_text_filled.csv')
        if not os.path.exists(p):
            p = os.path.join(OUT, beat + '_callsite_text.csv')
        if not os.path.exists(p):
            continue
        rs = list(csv.DictReader(open(p, encoding='utf-8-sig')))
        n = len(rs)
        have = sum(1 for r in rs if r['sub_text'])
        hi = sum(1 for r in rs if r['score'] and float(r['score']) >= 0.8)
        mid = sum(1 for r in rs if r['score'] and 0.6 <= float(r['score']) < 0.8)
        low = sum(1 for r in rs if r['score'] and float(r['score']) < 0.6)
        A('| %s | %d | %d | %d | %d | %d |' % (title, n, have, hi, mid, low + (n - have)))
    A('')
    A('### 050 代表性映射（脚本行 → 上下文 → 实际字幕）')
    A('')
    A('| 脚本行 | context | ASR 转写 | 匹配字幕 | 置信 |')
    A('|---|---|---|---|---:|')
    p = os.path.join(OUT, 'beat_injured_rider_callsite_text_final.csv')
    if os.path.exists(p):
        rs = list(csv.DictReader(open(p, encoding='utf-8-sig')))
        want = ('AGGRO', 'MY_ARM', 'GONNA_DIE_B', 'CRY_OUT', 'DOCTOR', 'DONT_LEAVE',
                'LET_HIM_REST', 'BROUGHT_RIDER', 'AMPUTATE_B', 'RIDING_A',
                'RIDER_DIES_B', 'WHAT_HAPPENED')
        seen = set()
        for r in rs:
            if r['context'] in want and r['context'] not in seen:
                seen.add(r['context'])
                e = (r['sub_text'] or '').replace('~z~', '').replace('~rp~', '').strip()
                A('| %s | `%s` | %s | %s | %s |'
                  % (r['line'], r['context'], esc(r['asr'])[:55], esc(e)[:60], r['score']))
    A('')
    A('### 023/025 通用 bark（PEDS 语音 bank 补齐）')
    A('')
    A('| 事件 | 脚本行 | context | ASR 转写 | 匹配字幕 | 置信 |')
    A('|---|---:|---|---|---|---:|')
    fill_examples = [
        ('beat_dark_alley_stabber_callsite_text_filled.csv', '023', ('VICTIMIZED_REACT', 'GENERIC_CURSE_MED', 'GENERIC_ANGRY_SHOUT')),
        ('beat_dead_john_callsite_text_filled.csv', '025', ('GET_AWAY_FROM_ME', 'LAW_INTERACT_APPROACH')),
    ]
    for fn, no, ctxs in fill_examples:
        p = os.path.join(OUT, fn)
        if not os.path.exists(p):
            continue
        rs = list(csv.DictReader(open(p, encoding='utf-8-sig')))
        seen = set()
        for r in rs:
            if r['context'] in ctxs and r['context'] not in seen:
                seen.add(r['context'])
                e = (r.get('sub_text') or '').replace('~z~', '').replace('~rp~', '').strip()
                A('| %s | %s | `%s` | %s | %s | %s |'
                  % (no, r['line'], r['context'], esc(r.get('asr', ''))[:50],
                     esc(e)[:60], r.get('score', '')))
    A('')
    A('> 结论：050 的 **113 个调用点全部有对应**（109 条 yldb 字幕 + 3 条 ASR-only + '
      '1 条 `DIE` 只有惨叫/呻吟）；023 **32/32**、025 **54/54**。'
      '通用 bark 通过 **PEDS 语音 bank 的 ASR** 补齐；无需解析 `speech2.dat` 也能闭环。')
    A('')
    open(DEST, 'w', encoding='utf-8', newline='\n').write('\n'.join(L))
    print('wrote', DEST, len(L), 'lines')


if __name__ == '__main__':
    main()
