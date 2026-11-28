# RDR2 台词 → 游戏音频：定位结果与卡点（2026-11-28 实测）

> 目标：在台词检查器（页面真身 = `tools/dialogue_search_shell.html`；音频副本在 `export/dialogue_search/audio/`）
> 和 GUI（`tools/dialogue_gui.py`）里，
> 搜一句台词就能看到 **任务引用 + 对应音频**。
> 现状：**任务引用 ✅、音频定位 ✅（wave 名 / 语音包 / 包内条目）、逐句波形播放 ❌**（卡在两处见 §5）。

---

## 1. 已经打通的链条

```
台词（yldb 行）
  ├─ yldb key = joaat(speech name)          ← 已证 99.97%（见 RDR2_说话函数与字幕对应关系.md）
  ├─ 行 ID（如 REDJ_AAAA）                    ← conversation .ymt 的明文对
  │    └─ 音频 wave 名 = REDJ_AAAA_01/_02…    ← 60.4% 能在社区 wave 名表里验证到
  └─ 说话人 actor（如 john）                   ← conversation .ymt 的 actor 字段
       └─ 语音包 .awc = S_RE.rpf 里的 JOHN_PLAYER_MC.awc  ← 名字 861/861 可读
```

## 2. 关键实测数字

| 事 | 数字 |
|---|---:|
| 对话台词（有 line_id） | **60,346** |
| 建进音频索引的台词 | **58,975** |
| 有 wave 名（`<行ID>_01…`，且在 123,444 个社区 wave 名里验证过） | **35,648（60.4%）** |
| 能对上语音包（actor → `.awc`） | **37,286（63.2%）** |
| `S_RE.rpf` 条目数 / 名字可还原 | **861 / 861** |
| 其它包名字可还原 | `SCRIPT` 187/194、`S_MISC` 254/256、`PEDS_00..10` 各 17~93、`WALLA` 9 |
| 语音包命名规律 | **按说话人/人群**：`JOHN_PLAYER_MC.awc`、`ARTHUR_MC.awc`、`PC_TOWNSPERSON_TWO.awc`、`SHARPSHOOTER_2_SS.awc`、`MTN_MOONSHINER_MC.awc` |

产物：
- `export/story/dialogue_audio.csv`（58,975 行，给人和 Excel 看）
- `export/story/dialogue_audio.json`（按 yldb key 索引，给检查器/GUI 读）

## 3. `.awc` 内部结构（本轮第一次解出来，纯 Python，无需第三方库）

`x64/audio/sfx/S_RE.rpf` 的条目是 **未加密**（`comp=None`）的 `ADAT` v1：

```text
ADAT | u32 flags(0xFF020001: bit17=无序, bit19=加密=0) | u32 entries
     | u32 header_size | entries × u32 (3bit tag 数 | 29bit hash)
     | tags × 8B (type:8 | size:28 | offset:28)
```

每个 stream（= 一个声音）有 5 个 tag：

| tag | 含义 | 实测 |
|---|---|---|
| `0x55` | 音频数据 | 26,624 B 等 |
| `0x76` | vorbis 头 | 3,323 B，里面含标准 `\x01vorbis` 头 |
| `0xA3` | 帧表 | 帧偏移/长度 |
| `0x5C` | **面部动画（RSC8）** | 每句话都带一个 `RSC8` 资源 |
| `0x36` | 未知（疑似哈希表） | 20~62 B |

结论：**codec = 0x08（Vorbis，48 kHz 单声道，PC）**，且语音包本身没有任何加密。

## 4. 卡点一：`0x55` 里的音频帧被逐帧混淆

标准 vorbis 音频包的第 0 位必须是 0；实测所有包、所有 stream 的首字节 LSB **恒为 1**
（`0x1d/0x27/0x33/0x1a…`），说明帧数据经过一层逐字节混淆（不是 Oodle，也不是明文）。
所以「解出波形」要么复刻 RDR2AudioTool 的混淆表/密钥，要么直接用那个工具导出。

## 5. 卡点二：文本 → 包内 stream 的映射（真正缺的那一张表）

语音包按**说话人**分（一个 `JOHN_PLAYER_MC.awc` 里 80 条 stream），
把「哪句话」对上「哪条 stream」需要 `x64/audio/config/speech2.dat14.rel` 的映射表。本轮实测：

| 假设 | 结果 |
|---|---|
| speech2 里存 `joaat(行ID)` | 0 / 3,000 |
| speech2 里存 `joaat(行ID_01)`（wave 名） | 3 / 3,000（= 噪声） |
| speech2 里存 `joaat(speech name)` | 1 / 3,000 |
| awc 的 29bit stream id = `joaat(wave) & 0x1FFFFFFF` | 0 命中（80 条全试） |
| awc 的 `0x36` tag 里含 wave 哈希 | 未命中 |

即 **v14 的 `speech2.dat14.rel` 用的不是 joaat 命名空间**（或它存的是别的层级：speech context / variation 索引）。
这一层没解出来，就只能做到「这句台词在哪个包里」。

## 6. 检查器 / GUI 现在能看到什么

浏览器版（`python -X utf8 tools/dialogue_server.py` → http://127.0.0.1:8790/）：

- 每张台词卡下面多一块**音频**：`wave`（点一下复制）、`说话人`、`语音包`（点一下复制整条提取命令）、`包`、`条目哈希`；
- 如果 `export/dialogue_search/audio/<wave>.ogg|wav|mp3` 存在 → 直接出 `<audio controls>` 播放器；
- 否则显示一行说明（波形未导出）+ 上面的提取命令。

GUI 版（`python -X utf8 tools/dialogue_gui.py`）：详情面板同样多一段「音频」，含 wave / 说话人 / 语音包 / 条目 / 提取命令。

**导出某个语音包**（拿到后可用 RDR2AudioTool 播放/导出）：

```powershell
cd D:\BrainMaker\大镖客2解包分析
tools\rdr2rpf\bin\Release\net9.0\rdr2rpf.exe extract `
  "H:\EPICGAMES\RedDeadRedemption2\x64\audio\sfx\S_RE.rpf" `
  "export\story\audio_banks" "0x16720A8C"
```

## 7. 下一步（按价值排序）

| # | 事 | 为什么值得 | 卡在哪 |
|---|---|---|---|
| 1 | 解 `speech2.dat14.rel`（v14） | 一旦解出 = 逐句音频、逐句时长、逐句面部动画全部到位 | 2.6 MB，非 joaat 命名空间；需要对照 `speech.dat` v0 的公开笔记或暴力结构分析 |
| 2 | 复刻 `0x55` 帧混淆 | 有了映射后还要能解波形 | 社区工具（RDR2AudioTool）已实现，开源但未读；或直接用它 |
| 3 | 时长对齐兜底 | 实在解不出映射时，用「字幕时长 ≈ 音频时长」辅助匹配 | 需要字幕时长（`.ymt` 里可能有） |
| 4 | 把 wave 名覆盖率从 60% 提到 ~95% | 现在缺的多是 `_01` 不在社区表里的行 | 社区 wave 名表不完整（123,444 个），可从 awc 的 `0x36`/帧表反推 |

---

## 8. 复现

```powershell
cd D:\BrainMaker\大镖客2解包分析
python -X utf8 tools\rdr2_dialogue_audio.py index      # 建索引（只读 TOC，~20 s）
python -X utf8 tools\rdr2_dialogue_audio.py show arthur  # 看某个说话人有哪些语音包
python -X utf8 tools\dialogue_server.py                # 起检查器，搜一句台词看「音频」块
```
