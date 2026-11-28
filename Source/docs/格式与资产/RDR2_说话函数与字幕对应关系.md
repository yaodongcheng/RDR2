# RDR2 说话函数 → 本地化字幕：对应关系与求解链

> 实测日期：**2026-11-28**　｜　游戏版本：Epic `H:\EPICGAMES\RedDeadRedemption2`（1.0.1491.50 数据）
> 工具：`tools/rdr2_speech_link.py`　｜　产物：`export/story/yldb_index.csv`、`conversation_lines.csv`、`beat_speech_calls.csv`、`re_event_conversation_dialogue.csv`
> 本文所有数字都可按 §7 的命令复算；**没有一个数字是估的**。

---

## 0. 一句话结论

脚本里所有「说话」最终都归结为**一个字符串：speech name**；字幕库里那张表的键就是

```
yldb_key = joaat(speech_name)          # joaat = Jenkins one-at-a-time，小写不敏感
```

本轮把这个公式**证到 99.97%**：把 `x64/audio/conversations*.rpf` 里 25,519 个 `.ymt` 的明文字符串全抽出来，
对 302 个任务/事件字幕库（`*aud.yldb`）的 **50,692** 个键做交叉，**50,676 个键正好等于 joaat(某个 speech name)**（295/302 库 100%）。

反过来，**116 个 beat 里 5,484 个说话调用点**抽出 **2,373 个不同 speech name**，只有 **12 个**能在 yldb 里查到，
且逐条看全是 `HELP` / `STOP` / `MONEY` 这类短词撞上 HUD 词条 —— 即：

> **beat 里那些 `RE_*` 短句是「环境喊话（bark）」，官方不给它们配字幕**；
> 它们的台词在**按说话人分包的 `<re*_ped>.yldb` / `arthur.yldb` / `dutch.yldb`** 里，键名空间本轮**未能反解**（负面证据见 §6）。

---

## 1. 脚本侧：到底调了哪些「说话函数」

### 1.1 native 只有两条路

| native（反编译名） | 参数 | 谁在用 |
|---|---|---|
| `AUDIO::PLAY_PED_AMBIENT_SPEECH_NATIVE(Ped, Any* args)` | `args` = `struct<7>`（56 字节）：`f_0` = **speech name 字符串指针**，`f_1..f_6` = 距离/朝向/`SPEECH_PARAMS` 哈希等 | 116 个 beat 全覆盖（每个 beat 一个通用封装 `func_NNN`，最终落到这条路） |
| `AUDIO::_CREATE_NEW_SCRIPTED_PED_AMBIENT_SPEECH(Ped, Any* args)` + `AUDIO::_PLAY_SOUND_FROM_SCRIPTED_PED_AMBIENT_SPEECH(handle)` | 同一个 `struct<7>`；先建句柄再播 | 112 个 beat（同一封装里的另一条分支） |
| `AUDIO::CREATE_NEW_SCRIPTED_CONVERSATION` / `START_SCRIPT_CONVERSATION` / `ADD_PED_TO_CONVERSATION` / `PRELOAD_SCRIPT_CONVERSATION` | 会话对象 + ped + speech name | beat 里各 7 处（`beat_animal_attack.c:24768/24783/28066` 等） |

**`f_0` 就是字符串**，有直接证据（`beat_animal_attack.c:6994`）：

```c
sVar3.f_0 = sParam2;                // sParam2 是封装传进来的字符串
...
iVar2 = AUDIO::_CREATE_NEW_SCRIPTED_PED_AMBIENT_SPEECH(iParam0, &sVar3);
```

### 1.2 `SPEECH_PARAMS_*` 不是枚举，是 **被 joaat 的字符串**

脚本里一律写成 `joaat("SPEECH_PARAMS_BEAT_SPOKEN_CLEAR")`。本轮确认这些字符串在
`x64/audio/config/game.dat325.rel` 与 `proj_game.dat325.rel` 里有对应条目（例：`SPEECH_PARAMS_BEAT_SPOKEN_CLEAR` → `116692CE` 出现在 `game.dat325.rel`）。

beat 里出现的取值（按调用点数）：

| 取值 | 次数 | 备注 |
|---|---:|---|
| `SPEECH_PARAMS_BEAT_SPOKEN_CLEAR` | 4,015 | 常速、清晰 |
| `SPEECH_PARAMS_BEAT_SHOUTED_CLEAR` | 735 | 喊 |
| `SPEECH_PARAMS_BEAT_SPOKEN_NORMAL` | 235 | |
| `SPEECH_PARAMS_BEAT_SHOUTED_CRITICAL` | 139 | |
| `SPEECH_PARAMS_BEAT_SPOKEN_NORMAL_ALLOWPLAYAFTERDEATH` | 112 | |
| `SPEECH_PARAMS_BEAT_SPOKEN_CRITICAL` | 80 | |
| `SPEECH_PARAMS_BEAT_SHOUTED_NORMAL` | 69 | |
| `..._SUB` 变体（SPOKEN_CLEAR / SHOUTED_CLEAR / SHOUTED_CRITICAL / SPOKEN_CRITICAL） | 14+14+14+12 | **显式要求带字幕** |
| `SPEECH_PARAMS_BEAT_SHOUTED_CLEAR_NOSUB` | 10 | 显式要求不带字幕 |
| `SPEECH_PARAMS_ADD_BLIP` / `..._BLIP` | 10+4 | 带提示音 |

> `_SUB` / `_NOSUB` 这组变体本身就是「字幕开关」的直接证据，但**即使标了 `_SUB`，对应 speech name 也查不到 yldb**（见 §4）。

### 1.3 调用点长什么样（`beat_town_widow.c`）

```c
// 2082: 玩家对寡妇说话
func_76(Global_35, uLocal_379[0], sLocal_352[12], 0, -1f, 0,0,0, 1,1,1,
        joaat("SPEECH_PARAMS_BEAT_SPOKEN_CLEAR"), 1, 0, 0);
// 实际 sLocal_352[12] = "RE_TWW_ASB_V2_PLYR_POS"
```

- 第 1 个实参 = **说话人**（`Global_35` = 玩家 Arthur/John）；
- 第 3 个实参 = **speech name**（直接字面量，或 `sLocal_NNN[i]` 数组项，赋值在 `switch` 里，如 `beat_town_widow.c:1533-1566`）；
- 最后一个 `joaat("SPEECH_PARAMS_*")` 决定音量/投射/字幕。

---

## 2. 字幕侧：`.yldb` 的键是怎么算出来的

`data_0.rpf → data/lang/{american,chinesesimp}_rel.rpf` 各 **1,929** 个 `.yldb`。结构（2026-10-19 已解，本轮复用）：

```
表项（16 字节）：u32 hash / 0 / u32 node_ptr / 0        BASE = 0x50000000
node：+0x20 u32 str_ptr，+0x28 u32 len
字符串数据：文件偏移 (str_ptr - BASE) + 0x10，读 len 字节（UTF-8）
```

- 英文库本轮解出 **158,804** 条 key（中文库同键）；
- key = `joaat(名字)`，名字**不落盘**（只存 32 位哈希）——这就是本问题的全部难点；
- 台词带 RDR2 富文本标记：`~z~` 起句、`~n~` 换行、`~sl:a:b:c~` 时间轴、`~o~…~s~` 高亮。

---

## 3. 链条 A：对话（conversation）—— **完全打通**

### 3.1 数据源：`x64/audio/conversations*.rpf` 里的 25,519 个 `.ymt`

这是本轮找到的关键明文来源（项目此前只用过 `data_0.rpf` 里那份旧的 18,417 个，
漏了 `update_4.rpf` 的 `conversations_mp` / `conversations_tu004..tu009` 六个包）。

每个 `.ymt` 里有一张 NUL 分隔的字符串表，相邻两项成对：

```
REDJ_AAAA   REDJ_CNV_A_1        ← 行 ID（= 音频 wave 名，去掉 _01）
MUD3_ICAA   MUD3_STORE_YMD2_1
BRT3_BJAB   BRT3_RIDEBANTER_1
```

- **行 ID**（`REDJ_AAAA`）就是音频名：`strings.txt` 里的 `REDJ_AAAA_01` 就是这一行的 wave；
- **speech name**（`REDJ_CNV_A_1`）就是字幕键的名字。

### 3.2 验证（决定性的那一步）

```
joaat("REDJ_CNV_A_1")  = 1DECEE52  →  redjaud.yldb  →  "~z~…"（英文）+ 中文
joaat("BRT3_RIDEBANTER_1") = AF3552EC → brt3aud.yldb → "~z~I swear, I'll kill everyone there."
```

全局统计（按 §7 命令复算）：

| 口径 | 数字 |
|---|---:|
| conversation `.ymt` | **25,519** |
| 明文 `[lineId, speechName]` 对 | **83,883** |
| 不同候选字符串 | **177,660** |
| 能落到 yldb 的 speech name | **71,522** |
| 302 个 `*aud.yldb` 的键 | 50,692 |
| **其中被 speech name 解释的键** | **50,676 = 99.97%** |
| 100% 解释的库 | **295 / 302** |
| 全部 1,929 个库的键被解释 | 71,521 / 158,804 = 45.0%（剩下的是按说话人分包的 bark 库，见 §5） |

> 剩下 7 个不是 100% 的 `*aud.yldb`：属于 DLC/MP 独占对话，其 speech name 在对应包里而字幕库不在基础语言包；
> 差异合计 **16 个键**。

### 3.3 产物

`export/story/conversation_lines.csv`（**71,522 行**）

| 列 | 含义 |
|---|---|
| `conv` | 来自哪个 `.ymt` |
| `line_id` | 行 ID（= 音频名 `line_id + "_01"`） |
| `speech_name` | 字幕键名，`joaat` 后即下一列 |
| `bank` | 命中的 `.yldb`（如 `redjaud.yldb`） |
| `key` | 32 位键 |
| `en` / `zh` | 英文 / 简体中文台词（原文，含 `~z~`） |

---

## 4. 链条 B：beat 的 bark 调用点 —— **抽得出，但对不上 yldb**

`export/story/beat_speech_calls.csv`（**5,484 行**，覆盖 116 个 beat）

| 列 | 含义 |
|---|---|
| `beat` / `line` | 脚本与行号 |
| `enclosing` | 所在 `func_NNN` |
| `callee` | 调用的是哪个封装（`func_76` / `func_99` / …） |
| `speaker` | 第 1 个实参（`Global_35` = 玩家；`uLocal_379[0]` = 事件 NPC） |
| `speech_name` | 第 3 个实参（字面量或数组项，已回填数组赋值） |
| `params` | `SPEECH_PARAMS_*` |
| `status` | `linked` / `no-yldb-key` / `array-unresolved` / `no-name` |
| `bank` / `key` / `en` / `zh` | 仅 `linked` 时有 |

统计：

| 状态 | 行数 |
|---|---:|
| `no-yldb-key`（有名字，但 yldb 里没有） | **3,641** |
| `no-name`（名字来自运行时变量/字符串拼接） | 1,717 |
| `array-unresolved`（数组项在该函数里没赋过值） | 104 |
| `linked`（真的查到字幕） | **22** |

**2,373 个不同 speech name 里只有 12 个命中**（0.5%），且都是 `HELP`/`STOP`/`MONEY`/`KNIFE`/`INSPECT` 这类短词撞上 `global.yldb` 的 HUD 词条
（例：`beat_dead_john L11757 "KNIFE" → global.yldb "Knife"`）。

### 4.1 为什么对不上：bark 不配字幕

三条独立证据：

1. **数量级**：beat 的 bark 名字（`RE_TWW_ASB_V2_PLYR_POS` 之类）在 yldb 里查不到（0.5%，且全是短词巧合）；
   而同一套标签里 **48.4%** 能在社区整理的音频 wave 名表里找到 `<name>_01`（见 §6.3），说明它们确实是**音频名**，只是**没有字幕条目**。
2. **`_SUB` 也查不到**：脚本里显式标了 `SPEECH_PARAMS_*_SUB` 的 54 个调用点，speech name 同样 0 命中 ⇒ 这个 `_SUB` 不是"要求 yldb 字幕"，而是"允许字幕系统接管"。
3. **社区模组的存在**：Nexus 的 *HearTell — AmbientVoiceSubtitles* 就是为"环境语音没有字幕"补字幕的（第三方资料，只作旁证）。

> 所以随机事件文档里那句「`CRY_OUT` 是 speech label 候选，但不能当成中文台词」**是对的** —— 本轮把原因定量化了：
> 这类 bark 的 speech name 在 yldb 里**根本没有条目**，硬绑一定是错的。

---

## 5. 按说话人分包的 bark 库：本轮**没能反解**（把负面证据写清楚）

这些库装的正是 §4 那些 bark 的台词，规模不小：

| 库 | 条数 | 装什么 |
|---|---:|---|
| `arthur.yldb` | 3,467 | 玩家（亚瑟）环境台词 |
| `john_player.yldb` | 3,942 | 玩家（约翰）环境台词 |
| `dutch.yldb` | 781 | 达奇 |
| `redj_woman1.yldb` | 157 | 「死去的约翰」事件里的女人 |
| `reir_rider.yldb` | **61** | 截肢男（`求你……帮我！` 就在里面，键 `CF147719`） |
| `0897_a_m_m_civ_poor_hispanic_avoid_02.yldb` | 63 | 路人语音包（按 `模型_声音` 命名） |

**它们的键不是任何我们能拿到的明文名的 joaat。**已排除的假设（每条都跑过）：

| # | 假设 | 结果 |
|---|---|---|
| 1 | 键 = `joaat(脚本标签)` | 4,842 个 `RE_*` 标签 → 只 74 个命中，且全在 `global.yldb`（HUD 词条） |
| 2 | 键 = `joaat(标签 + _1.._10 / _00.._99 / _A.._Z)` | 非 global 命中 17 个 ≈ 随机碰撞期望 20 个 |
| 3 | 键 = `joaat(音频名)`（`RE_IR_FTH_V1_CRY_OUT_01` 这种） | 31,240 个 `RE_*` wave 名 → **0** |
| 4 | 键 = `joaat(音频名去 _NN)` | 31,240 → **0**；全量 857,584 个音频名 → 2 个巧合 |
| 5 | 键 = `joaat(库名_序号)` / `<库名>_<标签>[_n]` | 0 |
| 6 | 键 = `joaat(4 字母行 ID)`：`RE_IR_XXXX` / `REDJ_XXXX`（各 456,976 种全枚举） | 0 |
| 7 | 键 = `joaat(对话 speech name)`（`BRT3_RIDEBANTER_1` 那套） | 0（角色库与任务库 **零交集**） |
| 8 | 键 = `joaat(台词文本)` 本身 | 0 |
| 9 | 键 = `joaat(标签) ± 8`（哈希连号分配） | 全是巧合 |
| 10 | 键在音频 config 的 `.dat` 里：`speech2.dat14.rel` / `sounds.dat98.rel` / `game.dat325.rel` / `proj_game.dat325.rel` | 任意字节偏移命中数 = **随机碰撞期望值**（225/98/77 次，期望 ≈225），即**没有真实引用** |
| 11 | 键在 `speech2.dat14.rel` 里（按 LE / BE 两种字节序单独找） | `reir_rider` 0/61、`redj_woman1` 0/157、`arthur` 1/3,467（那 1 个也是碰撞） |

**结论（写死的现状）**：这些键的**名字**只存在于音频作者工程的 speech 元数据里。
RDR2 PC 只发行**哈希版** `x64/audio/config/speech2.dat14.rel`（v14，2.6 MB，**全文没有字符串表**，熵 6.66 bit/byte），
音色包里的 `.awc`（`ADAT` v1）也只有波形、没有名字。⇒ **在当前数据下不可反解**。

> ⚠️ 反过来说：**不要**把 `reir_rider.yldb` 里的某一行"猜"给某个 `RE_IR_*` 标签 —— 61 行 vs 12 个标签、
> 每标签还有多个变体，任何"按顺序对"的做法都是编的。

---

## 6. 意外收获（顺手验证到的三件事）

1. **audio config 的命名约定**：`.dat` 里的名字是 `joaat(名字去掉 _NN 后缀)`。
   用 857,584 个社区 wave 名测：原样 → `proj_game.dat325.rel` 18 个；**去 `_NN` → 291,532 个**。
   （与 gtamods 上 `speech.dat` v0 的记载一致：*name hash 不含编号后缀*）
2. **`RE_` 前缀的含义**：`RE_` = Random Event，且**地点/版本**是名字的一部分
   （同一句在脚本里可能是 `RE_TWW_RHD_V3_CALLOVER`，音频里是 `RE_TWW_ASB_V2_CALLOVER_01`）。
3. **脚本标签确实等于音频基名**：2,373 个 beat speech name 里 **1,149（48.4%）** 在社区 wave 名表里有 `<name>_01`；
   余下的在表里缺（那份表只有 123,444 个去重名，是不完整集合）。

---

## 7. 复现

```powershell
cd D:\BrainMaker\大镖客2解包分析

# 0) 首次：解出 conversations（8 个 rpf → 25,519 个 ymt / 48.1 MB）
$e = "D:\BrainMaker\大镖客2解包分析\tools\rdr2rpf\bin\Release\net9.0\rdr2rpf.exe"
& $e extract "H:\EPICGAMES\RedDeadRedemption2\update_4.rpf" _tmp\conv "conversations"
foreach ($f in Get-ChildItem _tmp\conv -Recurse -Filter "conversations*.rpf") {
    & $e extract $f.FullName ("raw\story\conversations\" + $f.BaseName) ""
}
#   8 个包 = conversations / _mp / _tu004..tu009；只抽 conversations 会漏 29%
#   （旧口径 18,417 个 ymt，旧的 conversation_index.csv 就是这么来的）

# 1) 建索引（yldb 158,804 条 + 71,522 条 speech name→字幕）
python -X utf8 tools\rdr2_speech_link.py index

# 2) 抽 116 个 beat 的说话调用点（5,484 个）
python -X utf8 tools\rdr2_speech_link.py beats

# 3) 合并 + 覆盖率
python -X utf8 tools\rdr2_speech_link.py link
```

产物（`export/story/`）：

| 文件 | 行数 / 大小 | 内容 |
|---|---:|---|
| `yldb_index.csv` | 158,804 行 / 18 MB | `bank,key,en,zh`（全库，一次导出） |
| `conversation_lines.csv` | 71,522 行 / 11 MB | speech name → 字幕（含 line_id / yldb 库 / 键） |
| `beat_speech_calls.csv` | 5,484 行 / 0.66 MB | 116 个 beat 的说话调用点 |
| `beat_speech_calls_raw.json` | 1.2 MB | 同上，JSON |
| `re_event_conversation_dialogue.csv` | 66 行 | **5 个随机事件的官方中英对话**（见下） |
| `speech_link_stats.json` / `conversation_stats.json` / `yldb_index_stats.json` | — | 统计 |

---

## 8. 给「随机事件分析」子项目的直接用法

### 8.1 五个事件拿到了**官方中英对话**（可直接进书）

`export/story/re_event_conversation_dialogue.csv`：

| 事件码 | 行数 | 字幕库 | 对应 beat |
|---|---:|---|---|
| `REDB` | 15 | `redbaud.yldb` | 决斗（吹牛者）后续闲聊 |
| `REDJ` | 22 | `redjaud.yldb` | `beat_dead_john` |
| `REPA` | 14 | `repaaud.yldb` | 帕尔默/上流社会遭遇 |
| `REDD` | 8 | `reddval.yldb` | 决斗后酒馆对话 |
| `RESAA` | 7 | `resamau.yldb` | `beat_savage_aftermath` 等 |

例（`REDJ`，截肢男那条线的同一套机制）：

```
REDJ_AEAA  REDJ_CNV_B_1  ~z~Hey there, feller.            ~z~你好，伙计。
REDJ_AEAC  REDJ_CNV_B_3  ~z~She posed as a paid woman...  ~z~她假装成一个妓女……
```

### 8.2 bark 那半截怎么写

- **可以写**：脚本第几行、谁（speaker 实参）、喊了哪句 speech name、用哪种投射（`SPOKEN/SHOUTED/CLEAR`）、有没有 `_SUB`；
- **不可以写**：把这句 speech name 硬配成某条中文台词。yldb 里没有这条，配了就是编。
- 需要那句台词时，只能走"实机录音/OCR"（现有 `reference_subtitles.json` 那条路），不能走查表。

### 8.3 两条可以直接用的查询

```powershell
# 某个 speech name 有没有官方字幕
python -X utf8 -c "import sys;sys.path.insert(0,'tools');import rdr2_speech_link as R;print(R.joaat('REDJ_CNV_A_1'))"

# 在 conversation_lines.csv 里查任意台词（中英都行）
Select-String -Path export\story\conversation_lines.csv -Pattern "我发誓"
```

---

## 9. 还没做完的（按价值排序）

| # | 事 | 为什么值得做 | 卡在哪 |
|---|---|---|---|
| 1 | 解 `speech2.dat14.rel`（v14 容器） | 这是唯一还没读的 speech 元数据；若条目里有 `(speech name hash, text key hash)` 二元组，§5 那 7 万个 bark 键就能一次打通 | 前 0x0C 之后是 7 字节周期结构（`01 ee 29 14 33 xx 00`），无字符串表；没有公开的 v14 格式文档 |
| 2 | `.awc` 波表 ↔ yldb 行对齐 | 若 bark 有官方字幕，可用"句数/时长"硬对齐验证 | 需要先解 AWC 索引（`ADAT` v1）并拿到逐 wave 时长 |
| 3 | 外部标注交叉验证 | HearTell 的 `trans.txt` 就是 `context name \t variation \t text`，可作旁证 | 第三方 ASR/人工整理，**不能当官方台词**；且需从模组包取 |
| 4 | 补齐 7 个非 100% 的 `*aud.yldb` | 只有 16 个键 | 属 DLC/MP 字幕库不在基础语言包 |

---

## 10. 与项目里旧文档的关系

| 旧结论 | 本轮更新 |
|---|---|
| `U1. yldb 本地化 key → speech label 映射`「没有实现，而且 hash 不相等」 | ✅ **公式已证**：`key = joaat(speech name)`；`0x730791A2` 属于 `redj_woman1`（按说话人分包的 bark 库），**本来就不该等于任何脚本标签的 joaat**，所以"hash 不相等"不是反例，是找错了库 |
| `U3. 随机事件 speech key → 具体字幕行`「不能确认」 | ✅ 对话型（`RE*_CNV*`）已全部可查（66 行）；bark 型**确认在 yldb 里没有条目**，只能标"待核" |
| `conversation_index.csv`（18,417 个 ymt / 71,571 行） | 本轮扩到 **25,519 个 ymt**（补了 `update_4.rpf` 的 6 个 conversation 包），并**接上 yldb 中英文本** |
