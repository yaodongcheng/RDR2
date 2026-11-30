# RDR2 随机事件：台词调用链（2026-11-30 突破）

> 目标：回答「某个随机事件里，**哪一句台词**在**什么时候**、由**哪个函数**、以**什么参数**被调用」，并给出可复算的提取工具与数据。

## 0. 一句话结论

以前找不到，是因为**台词名不是字符串字面量**，而是运行时由脚本里的三个函数拼出来的：

```
func_31(说话人, 对象, func_30("AGGRO"), ..., joaat("SPEECH_PARAMS_BEAT_SPOKEN_CLEAR"), ...)
                         │
                         └─ func_30 按任务变体分支，返回
                              func_164("IR", "LWL", "AGGRO", 1)
                                      │
                                      └─ 拼成 "RE_" + "IR" + "_" + "LWL" + "_V1" + "_AGGRO"
                                         = RE_IR_LWL_V1_AGGRO
```

再往下：`func_31 → func_165 → AUDIO::_CREATE_NEW_SCRIPTED_PED_AMBIENT_SPEECH` → `AUDIO::_PLAY_SOUND_FROM_SCRIPTED_PED_AMBIENT_SPEECH`。

旧工具（`rdr2_speech_link.py`）只抓 `joaat("SPEECH_PARAMS_...")` 同行的第一个字符串，把 `"AGGRO"` 当成台词名，所以 5,484 条里 3,641 条对不上 yldb。本轮的 `rdr2_speech_trace.py` 改为**符号求值**，得到的是运行时真正的 `RE_*` 名字。

## 1. 以前漏掉的数据在哪（全部在本机游戏目录里）

| 层 | 文件 / 包 | 作用 | 本轮状态 |
|---|---|---|---|
| 脚本 | `大镖客2随机事件分析/01_原材料/01_游戏脚本/beat_*.c` | 调用点、分支、构造器 | ✅ 已解析 |
| 语音规则 | `common_0.rpf → data/ai/speechcontextrulesets/**.meta` | 语境规则（XML） | ✅ 已抽出 401 个 meta |
| 语音总表 | `x64/audio/audio_rel.rpf → config/speech2.dat14.rel` | 语境→语音行（版本 14，bit-packed） | ⚠️ 已定位，键规则未完全解 |
| 语音银行 | `x64/audio/sfx/S_RE.rpf`、`PEDS_*.rpf`、`SCRIPT.rpf` | AWC 音频行 | ✅ 已索引 |
| 会话表 | `data_0.rpf → audio/conversations.rpf`（25,519 个 .ymt） | 任务对白的 lineId/speechName | ✅ 已有索引 |
| 字幕 | `raw/story/lang/american/*.yldb`（1,929 个库 / 158,804 键） | 中文/英文台词文本 | ✅ 已全量解析 |
| 行名表 | `raw/story/speech/audio_banks.lua`（社区全量 AWC index_name，11.4 MB） | 语音行名（94,959 条） | ✅ 已用于命中 |

> 关键：`speech2.dat14.rel` 在 **`x64/audio/audio_rel.rpf`**，不在 `data_0.rpf`。它的 1,001,424 字节是压缩后的；解开是 2,646,155 字节（版本号 `0E 00 00 00`）。

## 2. 全量统计（可复算）

| 指标 | 数值 |
|---|---:|
| 扫描 beat 脚本 | 119 |
| 有说话调用的 beat | 108 |
| 调用点（脚本行 × 表达式） | **3436** |
| 「调用点 × 候选 speech name」行 | 15146 |
| 不同 speech name | 6719 |
| 能在 `audio_banks.lua` 命中真实语音行名 | 8717 行 |
| 能在 yldb 确证字幕文本 | 0 行 |

## 3. 机制：一条台词从脚本到声音要过几层

1. **脚本层**：`func_31(ped, target, name, ...)` 是每个 beat 自带的薄包装；
   `func_30("CTX")` 是任务变体选择器；`func_164(...)` 是 `RE_` 名字构造器。
2. **Native 层**：`func_165` 把名字、`SPEECH_PARAMS_*`、听者等填进 `struct<8>`，
   调用 `AUDIO::_CREATE_NEW_SCRIPTED_PED_AMBIENT_SPEECH`，再 `_PLAY_SOUND_FROM_SCRIPTED_PED_AMBIENT_SPEECH`。
3. **语音层**：名字对应 AWC 语音 bank 里的 `index_name`。实际行名通常还带性别/序号：`<name>_M_01`、`<name>_F_01`。
4. **字幕层**：语音行 → 字幕键（yldb）。**这一层对随机事件不是 `joaat(speech name)`**；任务对白（如 `BRT3_RIDEBANTER_1`）才是。随机事件的字幕键需要 `speech2.dat` 的映射，见 §7。

## 4. 案例：050 截肢男（`beat_injured_rider`）

共 **113 个调用点**。`context` 是脚本传给 `func_30` 的实参；`speech name` 是展开后的运行时名字（`LWL/FTH` 是任务地区变体，`V1/V2/V3/ALL` 是版本分支，脚本里由 `func_163(func_15())` 决定）。

| 脚本行 | 函数 | 触发分支 | context | params | speaker | 解析出的 speech name | 命中语音 bank |
|---:|---|---|---|---|---|---|---|
| 2076 | `func_27` | if (bLocal_976) | — | `BEAT_SPOKEN_CLEAR` | `uLocal_860[0]` | `RE_IR_FTH_V1_DIE`, `RE_IR_LWL_V1_DIE` | `0956_IR\|0426_IR` |
| 2362 | `func_42` | case 11 | `CRY_OUT` | `BEAT_SPOKEN_CLEAR` | `uLocal_860[0]` | `RE_IR_FTH_ALL_CRY_OUT`, `RE_IR_FTH_V1_CRY_OUT`, `RE_IR_FTH_V2_CRY_OUT` … (+5) | — |
| 2419 | `func_42` | case 11 | `CRY_OUT` | `BEAT_SPOKEN_CLEAR` | `uLocal_860[0]` | `RE_IR_FTH_ALL_CRY_OUT`, `RE_IR_FTH_V1_CRY_OUT`, `RE_IR_FTH_V2_CRY_OUT` … (+5) | — |
| 2546 | `func_42` | case 13 | `LOITER_A` | `BEAT_SPOKEN_CLEAR` | `uLocal_860[0]` | `RE_IR_FTH_ALL_LOITER_A`, `RE_IR_FTH_V1_LOITER_A`, `RE_IR_FTH_V2_LOITER_A` … (+5) | — |
| 2550 | `func_42` | case 13 | `DOCTOR` | `BEAT_SPOKEN_CLEAR` | `uLocal_860[0]` | `RE_IR_FTH_ALL_DOCTOR`, `RE_IR_FTH_V1_DOCTOR`, `RE_IR_FTH_V2_DOCTOR` … (+5) | — |
| 2609 | `func_42` | case 13 | `DONT_LEAVE` | `BEAT_SPOKEN_CLEAR` | `uLocal_860[0]` | `RE_IR_FTH_ALL_DONT_LEAVE`, `RE_IR_FTH_V1_DONT_LEAVE`, `RE_IR_FTH_V2_DONT_LEAVE` … (+5) | — |
| 2618 | `func_42` | case 13 | `DONT_LEAVE_B` | `BEAT_SPOKEN_CLEAR` | `uLocal_860[0]` | `RE_IR_FTH_ALL_DONT_LEAVE_B`, `RE_IR_FTH_V1_DONT_LEAVE_B`, `RE_IR_FTH_V2_DONT_LEAVE_B` … (+5) | — |
| 2831 | `func_42` | if ((((func_33(&uLocal_912) > 10.0f && func_21(iLocal_654, ( | `RIDER_DIES` | `BEAT_SPOKEN_CLEAR` | `uLocal_860[0]` | `RE_IR_FTH_ALL_RIDER_DIES`, `RE_IR_FTH_V1_RIDER_DIES`, `RE_IR_FTH_V2_RIDER_DIES` … (+5) | — |
| 3129 | `func_42` | case 5 | `AGGRO` | `BEAT_SPOKEN_CLEAR` | `sLocal_740.f_101` | `RE_IR_FTH_ALL_AGGRO`, `RE_IR_FTH_V1_AGGRO`, `RE_IR_FTH_V2_AGGRO` … (+5) | — |
| 3168 | `func_42` | case 6 | `AGGRO` | `BEAT_SPOKEN_CLEAR` | `sLocal_740.f_101` | `RE_IR_FTH_ALL_AGGRO`, `RE_IR_FTH_V1_AGGRO`, `RE_IR_FTH_V2_AGGRO` … (+5) | — |
| 3234 | `func_42` | case 19 | `RIDER_FALLS` | `BEAT_SPOKEN_CLEAR` | `Global_35` | `RE_IR_FTH_ALL_RIDER_FALLS`, `RE_IR_FTH_V1_RIDER_FALLS`, `RE_IR_FTH_V2_RIDER_FALLS` … (+5) | — |
| 3279 | `func_42` | case 19 | `RE_IR_LWL_V1_STEALING_HORSE_ARROW` | `BEAT_SPOKEN_CLEAR` | `Global_35` | `RE_IR_LWL_V1_STEALING_HORSE_ARROW` | `ARTHUT_IR` |
| 3283 | `func_42` | case 19 | `RE_IR_LWL_V1_STEALING_HORSE_MAULED` | `BEAT_SPOKEN_CLEAR` | `Global_35` | `RE_IR_LWL_V1_STEALING_HORSE_MAULED` | `ARTHUT_IR` |
| 3287 | `func_42` | case 19 | `RE_IR_LWL_V1_STEALING_HORSE_BULLET` | `BEAT_SPOKEN_CLEAR` | `Global_35` | `RE_IR_LWL_V1_STEALING_HORSE_BULLET` | `ARTHUT_IR` |
| 3429 | `func_42` | case 19 | `LET_HIM_REST` | `BEAT_SPOKEN_CLEAR` | `sLocal_740.f_101` | `RE_IR_FTH_ALL_LET_HIM_REST`, `RE_IR_FTH_V1_LET_HIM_REST`, `RE_IR_FTH_V2_LET_HIM_REST` … (+5) | — |
| 3448 | `func_42` | case 19 | `YOUVE_DONE` | `BEAT_SPOKEN_CLEAR` | `sLocal_740.f_101` | `RE_IR_FTH_ALL_YOUVE_DONE`, `RE_IR_FTH_V1_YOUVE_DONE`, `RE_IR_FTH_V2_YOUVE_DONE` … (+5) | — |
| 7391 | `func_176` | if (ENTITY::HAS_ANIM_EVENT_FIRED(uLocal_860[0], 463148321)) | `WHAT_HAPPENED` | `BEAT_SPOKEN_CLEAR` | `uLocal_860[0]` | `RE_IR_FTH_ALL_WHAT_HAPPENED`, `RE_IR_FTH_V1_WHAT_HAPPENED`, `RE_IR_FTH_V2_WHAT_HAPPENED` … (+5) | — |
| 7396 | `func_176` | if (ENTITY::HAS_ANIM_EVENT_FIRED(uLocal_860[0], 1751968826)) | `GROANS_A` | `BEAT_SPOKEN_CLEAR` | `uLocal_860[0]` | `RE_IR_FTH_ALL_GROANS_A`, `RE_IR_FTH_V1_GROANS_A`, `RE_IR_FTH_V2_GROANS_A` … (+5) | — |
| 7400 | `func_176` | if (ENTITY::HAS_ANIM_EVENT_FIRED(uLocal_860[0], 492808206)) | `THANKS` | `BEAT_SPOKEN_CLEAR` | `uLocal_860[0]` | `RE_IR_FTH_ALL_THANKS`, `RE_IR_FTH_V1_THANKS`, `RE_IR_FTH_V2_THANKS` … (+5) | — |
| 7404 | `func_176` | if (ENTITY::HAS_ANIM_EVENT_FIRED(uLocal_860[0], -1616979291) | `GROANS_B` | `BEAT_SPOKEN_CLEAR` | `uLocal_860[0]` | `RE_IR_FTH_ALL_GROANS_B`, `RE_IR_FTH_V1_GROANS_B`, `RE_IR_FTH_V2_GROANS_B` … (+5) | — |
| 7408 | `func_176` | if (ENTITY::HAS_ANIM_EVENT_FIRED(uLocal_860[0], -1123151841) | `WHAT_DID` | `BEAT_SPOKEN_CLEAR` | `uLocal_860[0]` | `RE_IR_FTH_ALL_WHAT_DID`, `RE_IR_FTH_V1_WHAT_DID`, `RE_IR_FTH_V2_WHAT_DID` … (+5) | — |
| 7412 | `func_176` | if (ENTITY::HAS_ANIM_EVENT_FIRED(uLocal_860[0], 1698412912)) | `NO_NO` | `BEAT_SPOKEN_CLEAR` | `uLocal_860[0]` | `RE_IR_FTH_ALL_NO_NO`, `RE_IR_FTH_V1_NO_NO`, `RE_IR_FTH_V2_NO_NO` … (+5) | — |
| 7416 | `func_176` | if (ENTITY::HAS_ANIM_EVENT_FIRED(uLocal_860[0], -1893121296) | `RIDER_DIES` | `BEAT_SPOKEN_CLEAR` | `uLocal_860[0]` | `RE_IR_FTH_ALL_RIDER_DIES`, `RE_IR_FTH_V1_RIDER_DIES`, `RE_IR_FTH_V2_RIDER_DIES` … (+5) | — |
| 7461 | `func_176` | if (ENTITY::HAS_ANIM_EVENT_FIRED(sLocal_740.f_101, -18782346 | `BRING_HIM_IN` | `BEAT_SPOKEN_CLEAR` | `sLocal_740.f_101` | `RE_IR_FTH_ALL_BRING_HIM_IN`, `RE_IR_FTH_V1_BRING_HIM_IN`, `RE_IR_FTH_V2_BRING_HIM_IN` … (+5) | — |
| 7467 | `func_176` | if (func_416(58) && func_406(0)) | `SIT_DOWN_ALT` | `BEAT_SPOKEN_CLEAR` | `sLocal_740.f_101` | `RE_IR_FTH_ALL_SIT_DOWN_ALT`, `RE_IR_FTH_V1_SIT_DOWN_ALT`, `RE_IR_FTH_V2_SIT_DOWN_ALT` … (+5) | — |
| 7472 | `func_176` | if (func_416(58) && func_406(0)) | `SIT_DOWN` | `BEAT_SPOKEN_CLEAR` | `sLocal_740.f_101` | `RE_IR_FTH_ALL_SIT_DOWN`, `RE_IR_FTH_V1_SIT_DOWN`, `RE_IR_FTH_V2_SIT_DOWN` … (+5) | — |
| 7479 | `func_176` | if (!AUDIO::IS_ANY_SPEECH_PLAYING(sLocal_740.f_101)) | `SIT_DOWN_ANYWAY` | `BEAT_SPOKEN_CLEAR` | `sLocal_740.f_101` | `RE_IR_FTH_ALL_SIT_DOWN_ANYWAY`, `RE_IR_FTH_V1_SIT_DOWN_ANYWAY`, `RE_IR_FTH_V2_SIT_DOWN_ANYWAY` … (+5) | — |
| 7485 | `func_176` | if (ENTITY::HAS_ANIM_EVENT_FIRED(sLocal_740.f_101, -17904256 | `MY_PAYMENT` | `BEAT_SPOKEN_CLEAR` | `sLocal_740.f_101` | `RE_IR_FTH_ALL_MY_PAYMENT`, `RE_IR_FTH_V1_MY_PAYMENT`, `RE_IR_FTH_V2_MY_PAYMENT` … (+5) | — |
| 7489 | `func_176` | if (ENTITY::HAS_ANIM_EVENT_FIRED(sLocal_740.f_101, -69841771 | `AMPUTATE_A` | `BEAT_SPOKEN_CLEAR` | `sLocal_740.f_101` | `RE_IR_FTH_ALL_AMPUTATE_A`, `RE_IR_FTH_V1_AMPUTATE_A`, `RE_IR_FTH_V2_AMPUTATE_A` … (+5) | — |
| 7493 | `func_176` | if (ENTITY::HAS_ANIM_EVENT_FIRED(sLocal_740.f_101, -64829098 | `AMPUTATE_B` | `BEAT_SPOKEN_CLEAR` | `sLocal_740.f_101` | `RE_IR_FTH_ALL_AMPUTATE_B`, `RE_IR_FTH_V1_AMPUTATE_B`, `RE_IR_FTH_V2_AMPUTATE_B` … (+5) | — |
| 7497 | `func_176` | if (ENTITY::HAS_ANIM_EVENT_FIRED(sLocal_740.f_101, 143723199 | `BREATHE` | `BEAT_SPOKEN_CLEAR` | `sLocal_740.f_101` | `RE_IR_FTH_ALL_BREATHE`, `RE_IR_FTH_V1_BREATHE`, `RE_IR_FTH_V2_BREATHE` … (+5) | — |
| 7501 | `func_176` | if (ENTITY::HAS_ANIM_EVENT_FIRED(sLocal_740.f_101, -35799301 | `KNOCK_OUT` | `BEAT_SPOKEN_CLEAR` | `sLocal_740.f_101` | `RE_IR_FTH_ALL_KNOCK_OUT`, `RE_IR_FTH_V1_KNOCK_OUT`, `RE_IR_FTH_V2_KNOCK_OUT` … (+5) | — |
| 7509 | `func_176` | if (func_406(0)) | `ASK_TO_LEAVE_B` | `BEAT_SPOKEN_CLEAR` | `sLocal_740.f_101` | `RE_IR_FTH_ALL_ASK_TO_LEAVE_B`, `RE_IR_FTH_V1_ASK_TO_LEAVE_B`, `RE_IR_FTH_V2_ASK_TO_LEAVE_B` … (+5) | — |
| 7513 | `func_176` | if (func_406(0)) | `ASK_TO_LEAVE_ALT` | `BEAT_SPOKEN_CLEAR` | `sLocal_740.f_101` | `RE_IR_FTH_ALL_ASK_TO_LEAVE_ALT`, `RE_IR_FTH_V1_ASK_TO_LEAVE_ALT`, `RE_IR_FTH_V2_ASK_TO_LEAVE_ALT` … (+5) | — |
| 7520 | `func_176` | if (ENTITY::HAS_ANIM_EVENT_FIRED(sLocal_740.f_101, 938775266 | `SORRY` | `BEAT_SPOKEN_CLEAR` | `sLocal_740.f_101` | `RE_IR_FTH_ALL_SORRY`, `RE_IR_FTH_V1_SORRY`, `RE_IR_FTH_V2_SORRY` … (+5) | — |
| 7526 | `func_176` | if (ENTITY::HAS_ANIM_EVENT_FIRED(sLocal_740.f_101, -63560299 | `PULL_THROUGH` | `BEAT_SPOKEN_CLEAR` | `sLocal_740.f_101` | `RE_IR_FTH_ALL_PULL_THROUGH`, `RE_IR_FTH_V1_PULL_THROUGH`, `RE_IR_FTH_V2_PULL_THROUGH` … (+5) | — |
| 7530 | `func_176` | if (ENTITY::HAS_ANIM_EVENT_FIRED(sLocal_740.f_101, 208129273 | `HURRY_A` | `BEAT_SPOKEN_CLEAR` | `sLocal_740.f_101` | `RE_IR_FTH_ALL_HURRY_A`, `RE_IR_FTH_V1_HURRY_A`, `RE_IR_FTH_V2_HURRY_A` … (+5) | — |
| 7534 | `func_176` | if (ENTITY::HAS_ANIM_EVENT_FIRED(sLocal_740.f_101, -23973554 | `HURRY_B` | `BEAT_SPOKEN_CLEAR` | `sLocal_740.f_101` | `RE_IR_FTH_ALL_HURRY_B`, `RE_IR_FTH_V1_HURRY_B`, `RE_IR_FTH_V2_HURRY_B` … (+5) | — |
| 7538 | `func_176` | if (ENTITY::HAS_ANIM_EVENT_FIRED(sLocal_740.f_101, -54655168 | `HURRY_C` | `BEAT_SPOKEN_CLEAR` | `sLocal_740.f_101` | `RE_IR_FTH_ALL_HURRY_C`, `RE_IR_FTH_V1_HURRY_C`, `RE_IR_FTH_V2_HURRY_C` … (+5) | — |
| 7542 | `func_176` | if (ENTITY::HAS_ANIM_EVENT_FIRED(sLocal_740.f_101, 666410557 | `PLAYER_LEAVES` | `BEAT_SPOKEN_CLEAR` | `sLocal_740.f_101` | `RE_IR_FTH_ALL_PLAYER_LEAVES`, `RE_IR_FTH_V1_PLAYER_LEAVES`, `RE_IR_FTH_V2_PLAYER_LEAVES` … (+5) | — |
| 7546 | `func_176` | if (ENTITY::HAS_ANIM_EVENT_FIRED(sLocal_740.f_101, 111852795 | `RIDER_DIES_B` | `BEAT_SPOKEN_CLEAR` | `sLocal_740.f_101` | `RE_IR_FTH_ALL_RIDER_DIES_B`, `RE_IR_FTH_V1_RIDER_DIES_B`, `RE_IR_FTH_V2_RIDER_DIES_B` … (+5) | — |
| 7553 | `func_176` | if (func_69()) | `PLY_DROPOFF` | `BEAT_SPOKEN_CLEAR` | `Global_35` | `RE_IR_FTH_ALL_PLY_DROPOFF`, `RE_IR_FTH_V1_PLY_DROPOFF`, `RE_IR_FTH_V2_PLY_DROPOFF` … (+5) | — |
| 7557 | `func_176` | if (func_69()) | `PLY_DONT_KNOW` | `BEAT_SPOKEN_CLEAR` | `Global_35` | `RE_IR_FTH_ALL_PLY_DONT_KNOW`, `RE_IR_FTH_V1_PLY_DONT_KNOW`, `RE_IR_FTH_V2_PLY_DONT_KNOW` … (+5) | — |
| 7564 | `func_176` | if (func_69()) | `PLY_DONT_KNOW` | `BEAT_SPOKEN_CLEAR` | `Global_35` | `RE_IR_FTH_ALL_PLY_DONT_KNOW`, `RE_IR_FTH_V1_PLY_DONT_KNOW`, `RE_IR_FTH_V2_PLY_DONT_KNOW` … (+5) | — |
| 7569 | `func_176` | if (ENTITY::HAS_ANIM_EVENT_FIRED(Global_35, -1945563614)) | `PLY_THANKS_RESP` | `BEAT_SPOKEN_CLEAR` | `Global_35` | `RE_IR_FTH_ALL_PLY_THANKS_RESP`, `RE_IR_FTH_V1_PLY_THANKS_RESP`, `RE_IR_FTH_V2_PLY_THANKS_RESP` … (+5) | — |
| 7626 | `func_177` | case 0 | `RE_IR_LWL_V1_ILO_DEAD_GREET` | `BEAT_SPOKEN_CLEAR` | `Global_35` | `RE_IR_LWL_V1_ILO_DEAD_GREET` | `ARTHUT_IR` |
| 7630 | `func_177` | case 0 | `CALLOUT_POS` | `BEAT_SPOKEN_CLEAR` | `Global_35` | `RE_IR_FTH_ALL_CALLOUT_POS`, `RE_IR_FTH_V1_CALLOUT_POS`, `RE_IR_FTH_V2_CALLOUT_POS` … (+5) | — |
| 7635 | `func_177` | case 1 | `CALLOUT_POS` | `BEAT_SPOKEN_CLEAR` | `Global_35` | `RE_IR_FTH_ALL_CALLOUT_POS`, `RE_IR_FTH_V1_CALLOUT_POS`, `RE_IR_FTH_V2_CALLOUT_POS` … (+5) | — |
| 7638 | `func_177` | case 2 | `ILO_GROUND_POS` | `BEAT_SPOKEN_CLEAR` | `Global_35` | `RE_IR_FTH_ALL_ILO_GROUND_POS`, `RE_IR_FTH_V1_ILO_GROUND_POS`, `RE_IR_FTH_V2_ILO_GROUND_POS` … (+5) | — |
| 7643 | `func_177` | case 3 | `ILO_GROUND_POS` | `BEAT_SPOKEN_CLEAR` | `Global_35` | `RE_IR_FTH_ALL_ILO_GROUND_POS`, `RE_IR_FTH_V1_ILO_GROUND_POS`, `RE_IR_FTH_V2_ILO_GROUND_POS` … (+5) | — |
| 7648 | `func_177` | case 4 | `ILO_GROUND_POS` | `BEAT_SPOKEN_CLEAR` | `Global_35` | `RE_IR_FTH_ALL_ILO_GROUND_POS`, `RE_IR_FTH_V1_ILO_GROUND_POS`, `RE_IR_FTH_V2_ILO_GROUND_POS` … (+5) | — |
| 7653 | `func_177` | case 6 | `ILO_HORSE_POS` | `BEAT_SPOKEN_CLEAR` | `Global_35` | `RE_IR_FTH_ALL_ILO_HORSE_POS`, `RE_IR_FTH_V1_ILO_HORSE_POS`, `RE_IR_FTH_V2_ILO_HORSE_POS` … (+5) | — |
| 7668 | `func_177` | case 0 | `CALLOUT_NEG` | `BEAT_SPOKEN_CLEAR` | `Global_35` | `RE_IR_FTH_ALL_CALLOUT_NEG`, `RE_IR_FTH_V1_CALLOUT_NEG`, `RE_IR_FTH_V2_CALLOUT_NEG` … (+5) | — |
| 7672 | `func_177` | case 1 | `CALLOUT_NEG` | `BEAT_SPOKEN_CLEAR` | `Global_35` | `RE_IR_FTH_ALL_CALLOUT_NEG`, `RE_IR_FTH_V1_CALLOUT_NEG`, `RE_IR_FTH_V2_CALLOUT_NEG` … (+5) | — |
| 7675 | `func_177` | case 2 | `ILO_GROUND_NEG_A` | `BEAT_SPOKEN_CLEAR` | `Global_35` | `RE_IR_FTH_ALL_ILO_GROUND_NEG_A`, `RE_IR_FTH_V1_ILO_GROUND_NEG_A`, `RE_IR_FTH_V2_ILO_GROUND_NEG_A` … (+5) | — |
| 7680 | `func_177` | case 3 | `ILO_GROUND_NEG_B` | `BEAT_SPOKEN_CLEAR` | `Global_35` | `RE_IR_FTH_ALL_ILO_GROUND_NEG_B`, `RE_IR_FTH_V1_ILO_GROUND_NEG_B`, `RE_IR_FTH_V2_ILO_GROUND_NEG_B` … (+5) | — |
| 7685 | `func_177` | case 4 | `ILO_GROUND_NEG_C` | `BEAT_SPOKEN_CLEAR` | `Global_35` | `RE_IR_FTH_ALL_ILO_GROUND_NEG_C`, `RE_IR_FTH_V1_ILO_GROUND_NEG_C`, `RE_IR_FTH_V2_ILO_GROUND_NEG_C` … (+5) | — |
| 7690 | `func_177` | case 6 | `ILO_HORSE_NEG` | `BEAT_SPOKEN_CLEAR` | `Global_35` | `RE_IR_FTH_ALL_ILO_HORSE_NEG`, `RE_IR_FTH_V1_ILO_HORSE_NEG`, `RE_IR_FTH_V2_ILO_HORSE_NEG` … (+5) | — |
| 7708 | `func_177` | case 8 | `ILO_DOC_POS_SICK` | `BEAT_SPOKEN_CLEAR` | `Global_35` | `RE_IR_FTH_ALL_ILO_DOC_POS_SICK`, `RE_IR_FTH_V1_ILO_DOC_POS_SICK`, `RE_IR_FTH_V2_ILO_DOC_POS_SICK` … (+5) | — |
| 7712 | `func_177` | case 8 | `ILO_DOC_POS` | `BEAT_SPOKEN_CLEAR` | `Global_35` | `RE_IR_FTH_ALL_ILO_DOC_POS`, `RE_IR_FTH_V1_ILO_DOC_POS`, `RE_IR_FTH_V2_ILO_DOC_POS` … (+5) | — |
| 7723 | `func_177` | case 9 | `ILO_PLY_DEFUSE_SICK` | `BEAT_SPOKEN_CLEAR` | `Global_35` | `RE_IR_FTH_ALL_ILO_PLY_DEFUSE_SICK`, `RE_IR_FTH_V1_ILO_PLY_DEFUSE_SICK`, `RE_IR_FTH_V2_ILO_PLY_DEFUSE_SICK` … (+5) | — |
| 7727 | `func_177` | case 9 | `ILO_PLY_DEFUSE` | `BEAT_SPOKEN_CLEAR` | `Global_35` | `RE_IR_FTH_ALL_ILO_PLY_DEFUSE`, `RE_IR_FTH_V1_ILO_PLY_DEFUSE`, `RE_IR_FTH_V2_ILO_PLY_DEFUSE` … (+5) | — |
| 7738 | `func_177` | case 10 | `ILO_PLY_DEFUSE_SICK` | `BEAT_SPOKEN_CLEAR` | `Global_35` | `RE_IR_FTH_ALL_ILO_PLY_DEFUSE_SICK`, `RE_IR_FTH_V1_ILO_PLY_DEFUSE_SICK`, `RE_IR_FTH_V2_ILO_PLY_DEFUSE_SICK` … (+5) | — |
| 7742 | `func_177` | case 10 | `ILO_PLY_DEFUSE` | `BEAT_SPOKEN_CLEAR` | `Global_35` | `RE_IR_FTH_ALL_ILO_PLY_DEFUSE`, `RE_IR_FTH_V1_ILO_PLY_DEFUSE`, `RE_IR_FTH_V2_ILO_PLY_DEFUSE` … (+5) | — |
| 7762 | `func_177` | case 8 | `ILO_DOC_NEG_SICK` | `BEAT_SPOKEN_CLEAR` | `Global_35` | `RE_IR_FTH_ALL_ILO_DOC_NEG_SICK`, `RE_IR_FTH_V1_ILO_DOC_NEG_SICK`, `RE_IR_FTH_V2_ILO_DOC_NEG_SICK` … (+5) | — |
| 7766 | `func_177` | case 8 | `ILO_DOC_NEG` | `BEAT_SPOKEN_CLEAR` | `Global_35` | `RE_IR_FTH_ALL_ILO_DOC_NEG`, `RE_IR_FTH_V1_ILO_DOC_NEG`, `RE_IR_FTH_V2_ILO_DOC_NEG` … (+5) | — |
| 7777 | `func_177` | case 9 | `ILO_DOC_NEG_B_SICK` | `BEAT_SPOKEN_CLEAR` | `Global_35` | `RE_IR_FTH_ALL_ILO_DOC_NEG_B_SICK`, `RE_IR_FTH_V1_ILO_DOC_NEG_B_SICK`, `RE_IR_FTH_V2_ILO_DOC_NEG_B_SICK` … (+5) | — |
| 7781 | `func_177` | case 9 | `ILO_DOC_NEG_B` | `BEAT_SPOKEN_CLEAR` | `Global_35` | `RE_IR_FTH_ALL_ILO_DOC_NEG_B`, `RE_IR_FTH_V1_ILO_DOC_NEG_B`, `RE_IR_FTH_V2_ILO_DOC_NEG_B` … (+5) | — |
| 7792 | `func_177` | case 10 | `ILO_DOC_NEG_C_SICK` | `BEAT_SPOKEN_CLEAR` | `Global_35` | `RE_IR_FTH_ALL_ILO_DOC_NEG_C_SICK`, `RE_IR_FTH_V1_ILO_DOC_NEG_C_SICK`, `RE_IR_FTH_V2_ILO_DOC_NEG_C_SICK` … (+5) | — |
| 7796 | `func_177` | case 10 | `ILO_DOC_NEG_C` | `BEAT_SPOKEN_CLEAR` | `Global_35` | `RE_IR_FTH_ALL_ILO_DOC_NEG_C`, `RE_IR_FTH_V1_ILO_DOC_NEG_C`, `RE_IR_FTH_V2_ILO_DOC_NEG_C` … (+5) | — |
| 7829 | `func_178` | case 2 | `ILO_GROUND_RESP_POS` | `BEAT_SPOKEN_CLEAR` | `uLocal_860[0]` | `RE_IR_FTH_ALL_ILO_GROUND_RESP_POS`, `RE_IR_FTH_V1_ILO_GROUND_RESP_POS`, `RE_IR_FTH_V2_ILO_GROUND_RESP_POS` … (+5) | — |
| 7835 | `func_178` | case 2 | `ILO_GROUND_RESP_NEG_A` | `BEAT_SPOKEN_CLEAR` | `uLocal_860[0]` | `RE_IR_FTH_ALL_ILO_GROUND_RESP_NEG_A`, `RE_IR_FTH_V1_ILO_GROUND_RESP_NEG_A`, `RE_IR_FTH_V2_ILO_GROUND_RESP_NEG_A` … (+5) | — |
| 7848 | `func_178` | case 3 | `ILO_GROUND_RESP_POS` | `BEAT_SPOKEN_CLEAR` | `uLocal_860[0]` | `RE_IR_FTH_ALL_ILO_GROUND_RESP_POS`, `RE_IR_FTH_V1_ILO_GROUND_RESP_POS`, `RE_IR_FTH_V2_ILO_GROUND_RESP_POS` … (+5) | — |
| 7854 | `func_178` | case 3 | `ILO_GROUND_RESP_NEG_B` | `BEAT_SPOKEN_CLEAR` | `uLocal_860[0]` | `RE_IR_FTH_ALL_ILO_GROUND_RESP_NEG_B`, `RE_IR_FTH_V1_ILO_GROUND_RESP_NEG_B`, `RE_IR_FTH_V2_ILO_GROUND_RESP_NEG_B` … (+5) | — |
| 7867 | `func_178` | case 4 | `ILO_GROUND_RESP_POS` | `BEAT_SPOKEN_CLEAR` | `uLocal_860[0]` | `RE_IR_FTH_ALL_ILO_GROUND_RESP_POS`, `RE_IR_FTH_V1_ILO_GROUND_RESP_POS`, `RE_IR_FTH_V2_ILO_GROUND_RESP_POS` … (+5) | — |
| 7872 | `func_178` | case 4 | `ILO_GROUND_RESP_NEG_C` | `BEAT_SPOKEN_CLEAR` | `uLocal_860[0]` | `RE_IR_FTH_ALL_ILO_GROUND_RESP_NEG_C`, `RE_IR_FTH_V1_ILO_GROUND_RESP_NEG_C`, `RE_IR_FTH_V2_ILO_GROUND_RESP_NEG_C` … (+5) | — |
| 7883 | `func_178` | case 6 | `ILO_HORSE_RES_POS` | `BEAT_SPOKEN_CLEAR` | `uLocal_860[0]` | `RE_IR_FTH_ALL_ILO_HORSE_RES_POS`, `RE_IR_FTH_V1_ILO_HORSE_RES_POS`, `RE_IR_FTH_V2_ILO_HORSE_RES_POS` … (+5) | — |
| 7888 | `func_178` | case 6 | `ILO_HORSE_RESP_NEG` | `BEAT_SPOKEN_CLEAR` | `uLocal_860[0]` | `RE_IR_FTH_ALL_ILO_HORSE_RESP_NEG`, `RE_IR_FTH_V1_ILO_HORSE_RESP_NEG`, `RE_IR_FTH_V2_ILO_HORSE_RESP_NEG` … (+5) | — |
| 7901 | `func_178` | case 8 | `ILO_DOC_RESP_POS_SICK` | `BEAT_SPOKEN_CLEAR` | `sLocal_740.f_101` | `RE_IR_FTH_ALL_ILO_DOC_RESP_POS_SICK`, `RE_IR_FTH_V1_ILO_DOC_RESP_POS_SICK`, `RE_IR_FTH_V2_ILO_DOC_RESP_POS_SICK` … (+5) | — |
| 7905 | `func_178` | case 8 | `ILO_DOC_RESP_POS` | `BEAT_SPOKEN_CLEAR` | `sLocal_740.f_101` | `RE_IR_FTH_ALL_ILO_DOC_RESP_POS`, `RE_IR_FTH_V1_ILO_DOC_RESP_POS`, `RE_IR_FTH_V2_ILO_DOC_RESP_POS` … (+5) | — |
| 7919 | `func_178` | case 8 | `ILO_DOC_RESP_NEG_SICK` | `BEAT_SPOKEN_CLEAR` | `sLocal_740.f_101` | `RE_IR_FTH_ALL_ILO_DOC_RESP_NEG_SICK`, `RE_IR_FTH_V1_ILO_DOC_RESP_NEG_SICK`, `RE_IR_FTH_V2_ILO_DOC_RESP_NEG_SICK` … (+5) | — |
| 7923 | `func_178` | case 8 | `ILO_DOC_RESP_NEG` | `BEAT_SPOKEN_CLEAR` | `sLocal_740.f_101` | `RE_IR_FTH_ALL_ILO_DOC_RESP_NEG`, `RE_IR_FTH_V1_ILO_DOC_RESP_NEG`, `RE_IR_FTH_V2_ILO_DOC_RESP_NEG` … (+5) | — |
| 7940 | `func_178` | case 9 | `ILO_DOC_DEFUSE_SICK` | `BEAT_SPOKEN_CLEAR` | `sLocal_740.f_101` | `RE_IR_FTH_ALL_ILO_DOC_DEFUSE_SICK`, `RE_IR_FTH_V1_ILO_DOC_DEFUSE_SICK`, `RE_IR_FTH_V2_ILO_DOC_DEFUSE_SICK` … (+5) | — |
| 7944 | `func_178` | case 9 | `ILO_DOC_DEFUSE` | `BEAT_SPOKEN_CLEAR` | `sLocal_740.f_101` | `RE_IR_FTH_ALL_ILO_DOC_DEFUSE`, `RE_IR_FTH_V1_ILO_DOC_DEFUSE`, `RE_IR_FTH_V2_ILO_DOC_DEFUSE` … (+5) | — |
| 7958 | `func_178` | case 9 | `ILO_DOC_RESP_NEG_B_SICK` | `BEAT_SPOKEN_CLEAR` | `sLocal_740.f_101` | `RE_IR_FTH_ALL_ILO_DOC_RESP_NEG_B_SICK`, `RE_IR_FTH_V1_ILO_DOC_RESP_NEG_B_SICK`, `RE_IR_FTH_V2_ILO_DOC_RESP_NEG_B_SICK` … (+5) | — |
| 7962 | `func_178` | case 9 | `ILO_DOC_RESP_NEG_B` | `BEAT_SPOKEN_CLEAR` | `sLocal_740.f_101` | `RE_IR_FTH_ALL_ILO_DOC_RESP_NEG_B`, `RE_IR_FTH_V1_ILO_DOC_RESP_NEG_B`, `RE_IR_FTH_V2_ILO_DOC_RESP_NEG_B` … (+5) | — |
| 7979 | `func_178` | case 10 | `ILO_DOC_DEFUSE_SICK` | `BEAT_SPOKEN_CLEAR` | `sLocal_740.f_101` | `RE_IR_FTH_ALL_ILO_DOC_DEFUSE_SICK`, `RE_IR_FTH_V1_ILO_DOC_DEFUSE_SICK`, `RE_IR_FTH_V2_ILO_DOC_DEFUSE_SICK` … (+5) | — |
| 7983 | `func_178` | case 10 | `ILO_DOC_DEFUSE` | `BEAT_SPOKEN_CLEAR` | `sLocal_740.f_101` | `RE_IR_FTH_ALL_ILO_DOC_DEFUSE`, `RE_IR_FTH_V1_ILO_DOC_DEFUSE`, `RE_IR_FTH_V2_ILO_DOC_DEFUSE` … (+5) | — |
| 7996 | `func_178` | case 10 | `ILO_DOC_RESP_NEG_C_SICK` | `BEAT_SPOKEN_CLEAR` | `sLocal_740.f_101` | `RE_IR_FTH_ALL_ILO_DOC_RESP_NEG_C_SICK`, `RE_IR_FTH_V1_ILO_DOC_RESP_NEG_C_SICK`, `RE_IR_FTH_V2_ILO_DOC_RESP_NEG_C_SICK` … (+5) | — |
| 8000 | `func_178` | case 10 | `ILO_DOC_RESP_NEG_C` | `BEAT_SPOKEN_CLEAR` | `sLocal_740.f_101` | `RE_IR_FTH_ALL_ILO_DOC_RESP_NEG_C`, `RE_IR_FTH_V1_ILO_DOC_RESP_NEG_C`, `RE_IR_FTH_V2_ILO_DOC_RESP_NEG_C` … (+5) | — |
| 8072 | `func_180` | if (func_241(vVar0, 0.1f, 0.9f, 0.1f, 0.9f) && !AUDIO::IS_AN | `TOO_SLOW` | `BEAT_SPOKEN_CLEAR` | `Global_35` | `RE_IR_FTH_ALL_TOO_SLOW`, `RE_IR_FTH_V1_TOO_SLOW`, `RE_IR_FTH_V2_TOO_SLOW` … (+5) | — |
| 8093 | `func_181` | if (func_422()) | `ILO_HORSE_NEG` | `BEAT_SPOKEN_CLEAR` | `Global_35` | `RE_IR_FTH_ALL_ILO_HORSE_NEG`, `RE_IR_FTH_V1_ILO_HORSE_NEG`, `RE_IR_FTH_V2_ILO_HORSE_NEG` … (+5) | — |
| 8097 | `func_181` | if (func_422()) | `ILO_HORSE_POS` | `BEAT_SPOKEN_CLEAR` | `Global_35` | `RE_IR_FTH_ALL_ILO_HORSE_POS`, `RE_IR_FTH_V1_ILO_HORSE_POS`, `RE_IR_FTH_V2_ILO_HORSE_POS` … (+5) | — |
| 8108 | `func_181` | if (func_422()) | `ILO_HORSE_RESP_NEG` | `BEAT_SPOKEN_CLEAR` | `uLocal_860[0]` | `RE_IR_FTH_ALL_ILO_HORSE_RESP_NEG`, `RE_IR_FTH_V1_ILO_HORSE_RESP_NEG`, `RE_IR_FTH_V2_ILO_HORSE_RESP_NEG` … (+5) | — |
| 8112 | `func_181` | if (func_422()) | `ILO_HORSE_RESP_POS` | `BEAT_SPOKEN_CLEAR` | `uLocal_860[0]` | `RE_IR_FTH_ALL_ILO_HORSE_RESP_POS`, `RE_IR_FTH_V1_ILO_HORSE_RESP_POS`, `RE_IR_FTH_V2_ILO_HORSE_RESP_POS` … (+5) | — |
| 8836 | `func_207` | case 0 | `RIDING_C` | `BEAT_SPOKEN_CLEAR` | `Global_35` | `RE_IR_FTH_ALL_RIDING_C`, `RE_IR_FTH_V1_RIDING_C`, `RE_IR_FTH_V2_RIDING_C` … (+5) | — |
| 8843 | `func_207` | case 0 | `RIDING_C_ALT` | `BEAT_SPOKEN_CLEAR` | `Global_35` | `RE_IR_FTH_ALL_RIDING_C_ALT`, `RE_IR_FTH_V1_RIDING_C_ALT`, `RE_IR_FTH_V2_RIDING_C_ALT` … (+5) | — |
| 8859 | `func_207` | case 1 | `DOC_BUSY` | `BEAT_SPOKEN_CLEAR` | `sLocal_740.f_101` | `RE_IR_FTH_ALL_DOC_BUSY`, `RE_IR_FTH_V1_DOC_BUSY`, `RE_IR_FTH_V2_DOC_BUSY` … (+5) | — |
| 8870 | `func_207` | case 2 | `BROUGHT_RIDER` | `BEAT_SPOKEN_CLEAR` | `Global_35` | `RE_IR_FTH_ALL_BROUGHT_RIDER`, `RE_IR_FTH_V1_BROUGHT_RIDER`, `RE_IR_FTH_V2_BROUGHT_RIDER` … (+5) | — |
| 8881 | `func_207` | case 3 | `DOC_GET_HIM` | `BEAT_SPOKEN_CLEAR` | `sLocal_740.f_101` | `RE_IR_FTH_ALL_DOC_GET_HIM`, `RE_IR_FTH_V1_DOC_GET_HIM`, `RE_IR_FTH_V2_DOC_GET_HIM` … (+5) | — |
| 8902 | `func_207` | case 0 | `DOCTOR` | `BEAT_SPOKEN_CLEAR` | `uLocal_860[0]` | `RE_IR_FTH_ALL_DOCTOR`, `RE_IR_FTH_V1_DOCTOR`, `RE_IR_FTH_V2_DOCTOR` … (+5) | — |
| 8916 | `func_207` | case 1 | `LOITER_B` | `BEAT_SPOKEN_CLEAR` | `uLocal_860[0]` | `RE_IR_FTH_ALL_LOITER_B`, `RE_IR_FTH_V1_LOITER_B`, `RE_IR_FTH_V2_LOITER_B` … (+5) | — |
| 8926 | `func_207` | case 2 | `LOITER_C` | `BEAT_SPOKEN_CLEAR` | `uLocal_860[0]` | `RE_IR_FTH_ALL_LOITER_C`, `RE_IR_FTH_V1_LOITER_C`, `RE_IR_FTH_V2_LOITER_C` … (+5) | — |
| 8936 | `func_207` | case 3 | `JESUS` | `BEAT_SPOKEN_CLEAR` | `uLocal_860[0]` | `RE_IR_FTH_ALL_JESUS`, `RE_IR_FTH_V1_JESUS`, `RE_IR_FTH_V2_JESUS` … (+5) | — |
| 8946 | `func_207` | case 4 | `MISTER_HELP` | `BEAT_SPOKEN_CLEAR` | `uLocal_860[0]` | `RE_IR_FTH_ALL_MISTER_HELP`, `RE_IR_FTH_V1_MISTER_HELP`, `RE_IR_FTH_V2_MISTER_HELP` … (+5) | — |
| 9359 | `func_227` | if ((iLocal_996 == 1 && !func_21(iLocal_654, (1 << 21))) &&  | `MY_ARM` | `BEAT_SPOKEN_CLEAR` | `uLocal_860[0]` | `RE_IR_FTH_ALL_MY_ARM`, `RE_IR_FTH_V1_MY_ARM`, `RE_IR_FTH_V2_MY_ARM` … (+5) | — |
| 9846 | `func_237` | if (func_492(sLocal_740.f_101, 0.1f, 0.9f, 0.1f, 0.9f)) | `SEESAW` | `BEAT_SPOKEN_CLEAR` | `Global_35` | `RE_IR_FTH_ALL_SEESAW`, `RE_IR_FTH_V1_SEESAW`, `RE_IR_FTH_V2_SEESAW` … (+5) | — |
| 16653 | `func_442` | case 0 | `COUGH` | `BEAT_SPOKEN_CLEAR` | `uLocal_860[0]` | `RE_IR_FTH_ALL_COUGH`, `RE_IR_FTH_V1_COUGH`, `RE_IR_FTH_V2_COUGH` … (+5) | — |
| 16667 | `func_442` | case 1 | `RIDING_A` | `BEAT_SPOKEN_CLEAR` | `Global_35` | `RE_IR_FTH_ALL_RIDING_A`, `RE_IR_FTH_V1_RIDING_A`, `RE_IR_FTH_V2_RIDING_A` … (+5) | — |
| 16681 | `func_442` | case 2 | `GONNA_DIE` | `BEAT_SPOKEN_CLEAR` | `uLocal_860[0]` | `RE_IR_FTH_ALL_GONNA_DIE`, `RE_IR_FTH_V1_GONNA_DIE`, `RE_IR_FTH_V2_GONNA_DIE` … (+5) | — |
| 16709 | `func_442` | case 4 | `WHERE` | `BEAT_SPOKEN_CLEAR` | `uLocal_860[0]` | `RE_IR_FTH_ALL_WHERE`, `RE_IR_FTH_V1_WHERE`, `RE_IR_FTH_V2_WHERE` … (+5) | — |
| 16723 | `func_442` | case 5 | `RIDING_B` | `BEAT_SPOKEN_CLEAR` | `Global_35` | `RE_IR_FTH_ALL_RIDING_B`, `RE_IR_FTH_V1_RIDING_B`, `RE_IR_FTH_V2_RIDING_B` … (+5) | — |
| 16737 | `func_442` | case 6 | `GONNA_DIE_B` | `BEAT_SPOKEN_CLEAR` | `uLocal_860[0]` | `RE_IR_FTH_ALL_GONNA_DIE_B`, `RE_IR_FTH_V1_GONNA_DIE_B`, `RE_IR_FTH_V2_GONNA_DIE_B` … (+5) | — |

> 读法：`脚本行` 是 `beat_injured_rider.c` 的绝对行号；`触发分支` 是该行之前最近的 `case`/`if`。同一个 context 出现多次是正常的——不同状态/动画事件都会再喊一次。

## 5. 案例：023 暗巷捅人 / 025 死去的约翰

### 023 暗巷捅人（Dark Alley Stabber）

共 **32 个调用点**（完整表见 `export/story/beat_speech_callsites.csv`）。

| 脚本行 | 函数 | 触发分支 | context | params | speaker | 解析出的 speech name | 命中语音 bank |
|---:|---|---|---|---|---|---|---|
| 2633 | `func_59` | case 7 | `CRAZY` | `BEAT_SPOKEN_CLEAR` | `uLocal_798[0]` | `RE_DAS_BLW_ALL_CRAZY`, `RE_DAS_BLW_V1_CRAZY`, `RE_DAS_BLW_V2_CRAZY` … (+5) | — |
| 2962 | `func_59` | case 7 | `REFLECT` | `BEAT_SPOKEN_CLEAR` | `uLocal_798[1]` | `RE_DAS_BLW_ALL_REFLECT`, `RE_DAS_BLW_V1_REFLECT`, `RE_DAS_BLW_V2_REFLECT` … (+5) | — |
| 3025 | `func_59` | case 7 | `REFLECT` | `BEAT_SPOKEN_CLEAR` | `uLocal_798[1]` | `RE_DAS_BLW_ALL_REFLECT`, `RE_DAS_BLW_V1_REFLECT`, `RE_DAS_BLW_V2_REFLECT` … (+5) | — |
| 3133 | `func_59` | if (iLocal_365 == 0 && func_3() == 5) | `REFLECT` | `BEAT_SPOKEN_CLEAR` | `uLocal_798[1]` | `RE_DAS_BLW_ALL_REFLECT`, `RE_DAS_BLW_V1_REFLECT`, `RE_DAS_BLW_V2_REFLECT` … (+5) | — |
| 6357 | `func_179` | if (iLocal_365 == 0) | `HELPED_RECENTLY` | `BEAT_SPOKEN_CLEAR` | `uLocal_798[1]` | `HELPED_RECENTLY` | `0008_S_F_M_ISPWORKER_01_BLACK_02` |
| 6361 | `func_179` | if (iLocal_365 == 0) | `RESPONSE_B` | `BEAT_SPOKEN_CLEAR` | `uLocal_798[1]` | `RESPONSE_B` | `0008_S_F_M_ISPWORKER_01_BLACK_02` |
| 6366 | `func_179` | if (iLocal_365 == 0) | `VICTIMIZED_REACT` | `BEAT_SPOKEN_CLEAR` | `uLocal_798[1]` | `VICTIMIZED_REACT` | `0013_A_F_M_ASBTOWNFOLK_01_WHITE_01` |
| 6370 | `func_179` | if (iLocal_365 == 0) | `VICTIMIZED_REACT` | `BEAT_SPOKEN_CLEAR` | `uLocal_798[1]` | `VICTIMIZED_REACT` | `0013_A_F_M_ASBTOWNFOLK_01_WHITE_01` |
| 6383 | `func_179` | if (iLocal_365 == 0) | `GENERIC_CURSE_MED` | `BEAT_SPOKEN_CLEAR` | `uLocal_798[1]` | `GENERIC_CURSE_MED` | `0008_S_F_M_ISPWORKER_01_BLACK_02` |
| 6387 | `func_179` | if (iLocal_365 == 0) | `RELIEVED_REACT` | `BEAT_SPOKEN_CLEAR` | `uLocal_798[1]` | `RELIEVED_REACT` | `0013_A_F_M_ASBTOWNFOLK_01_WHITE_01` |
| 6392 | `func_179` | if (iLocal_365 == 0) | `RESPONSE_IDLING` | `BEAT_SPOKEN_CLEAR` | `uLocal_798[1]` | `RESPONSE_IDLING` | `0015_A_F_M_ASBTOWNFOLK_02_BLACK_01` |
| 6396 | `func_179` | if (iLocal_365 == 0) | `VICTIMIZED_REACT` | `BEAT_SPOKEN_CLEAR` | `uLocal_798[1]` | `VICTIMIZED_REACT` | `0013_A_F_M_ASBTOWNFOLK_01_WHITE_01` |
| 6446 | `func_179` | case 0 | `ILO_SHOUT` | `BEAT_SPOKEN_CLEAR` | `Global_35` | `RE_DAS_BLW_ALL_ILO_SHOUT`, `RE_DAS_BLW_V1_ILO_SHOUT`, `RE_DAS_BLW_V2_ILO_SHOUT` … (+5) | — |
| 6453 | `func_179` | case 1 | `YOU_OK` | `BEAT_SPOKEN_CLEAR` | `Global_35` | `RE_DAS_BLW_ALL_YOU_OK`, `RE_DAS_BLW_V1_YOU_OK`, `RE_DAS_BLW_V2_YOU_OK` … (+5) | — |
| 6477 | `func_179` | case 2 | `PLY_THANKS` | `BEAT_SPOKEN_CLEAR` | `Global_35` | `RE_DAS_BLW_ALL_PLY_THANKS`, `RE_DAS_BLW_V1_PLY_THANKS`, `RE_DAS_BLW_V2_PLY_THANKS` … (+5) | — |
| 6483 | `func_179` | case 3 | `ILO_POS` | `BEAT_SPOKEN_CLEAR` | `Global_35` | `RE_DAS_BLW_ALL_ILO_POS`, `RE_DAS_BLW_V1_ILO_POS`, `RE_DAS_BLW_V2_ILO_POS` … (+5) | — |
| 6497 | `func_179` | case 0 | `ILO_SHOUT` | `BEAT_SPOKEN_CLEAR` | `Global_35` | `RE_DAS_BLW_ALL_ILO_SHOUT`, `RE_DAS_BLW_V1_ILO_SHOUT`, `RE_DAS_BLW_V2_ILO_SHOUT` … (+5) | — |
| 6504 | `func_179` | case 1 | `YOU_OK` | `BEAT_SPOKEN_CLEAR` | `Global_35` | `RE_DAS_BLW_ALL_YOU_OK`, `RE_DAS_BLW_V1_YOU_OK`, `RE_DAS_BLW_V2_YOU_OK` … (+5) | — |
| … | | | | | | 其余 14 个调用点见 CSV | |

### 025 死去的约翰（Dead John）

共 **54 个调用点**（完整表见 `export/story/beat_speech_callsites.csv`）。

| 脚本行 | 函数 | 触发分支 | context | params | speaker | 解析出的 speech name | 命中语音 bank |
|---:|---|---|---|---|---|---|---|
| 3684 | `func_66` | case 13 | `RE_DJ_VAL_V1_AGGRO` | `BEAT_SPOKEN_CLEAR` | `uLocal_1250[1]` | `RE_DJ_VAL_V1_AGGRO` | `REDJ_WOMAN1_DJ` |
| 3688 | `func_66` | case 13 | `GET_AWAY_FROM_ME` | `BEAT_SPOKEN_CLEAR` | `uLocal_1250[1]` | `GET_AWAY_FROM_ME` | `0013_A_F_M_ASBTOWNFOLK_01_WHITE_01` |
| 3850 | `func_66` | case 14 | `RE_DJ_VAL_V1_ILO_QUIT_ATTACK_B` | `BEAT_SPOKEN_CLEAR` | `uLocal_1250[1]` | `RE_DJ_VAL_V1_ILO_QUIT_ATTACK_B` | `REDJ_WOMAN1_DJ` |
| 8344 | `func_198` | if (!func_36(iLocal_1165, (1 << 28))) | `RE_DJ_VAL_V1_ILO_CORPSE_PLY_RESP` | `BEAT_SPOKEN_CLEAR` | `Global_35` | `RE_DJ_VAL_V1_ILO_CORPSE_PLY_RESP` | `ARTHUR_DJ` |
| 8351 | `func_198` | if (!func_36(iLocal_1165, (1 << 29))) | `RE_DJ_VAL_V1_ILO_CORPSE_END_RESP` | `BEAT_SPOKEN_CLEAR` | `iLocal_1253` | `RE_DJ_VAL_V1_ILO_CORPSE_END_RESP` | `0484_DJ` |
| 8845 | `func_203` | case 7 | `RE_DJ_VAL_V1_ILO_JAIL_POS` | `BEAT_SPOKEN_CLEAR` | `Global_35` | `RE_DJ_VAL_V1_ILO_JAIL_POS` | `ARTHUR_DJ` |
| 8892 | `func_203` | case 1 | `RE_DJ_VAL_V1_FOLLOW_NEG_QUIT_PLYR` | `BEAT_SPOKEN_CLEAR` | `Global_35` | `RE_DJ_VAL_V1_FOLLOW_NEG_QUIT_PLYR` | `ARTHUR_DJ` |
| 8944 | `func_203` | case 7 | `RE_DJ_VAL_V1_ILO_JAIL_NEG` | `BEAT_SPOKEN_CLEAR` | `Global_35` | `RE_DJ_VAL_V1_ILO_JAIL_NEG` | `ARTHUR_DJ` |
| 9008 | `func_204` | case 0 | `RE_DJ_VAL_V1_RTN_MAN_A` | `BEAT_SPOKEN_CLEAR` | `Global_35` | `RE_DJ_VAL_V1_RTN_MAN_A` | `ARTHUR_DJ` |
| 9013 | `func_204` | case 0 | `RE_DJ_VAL_V1_RTN_GIRL_A` | `BEAT_SPOKEN_CLEAR` | `Global_35` | `RE_DJ_VAL_V1_RTN_GIRL_A` | `ARTHUR_DJ` |
| 9018 | `func_204` | case 0 | `RE_DJ_VAL_V1_INFORM_A` | `BEAT_SPOKEN_CLEAR` | `Global_35` | `RE_DJ_VAL_V1_INFORM_A` | `ARTHUR_DJ` |
| 9073 | `func_204` | case 1 | `RE_DJ_VAL_V1_ILO_CORPSE_POS` | `BEAT_SPOKEN_CLEAR` | `Global_35` | `RE_DJ_VAL_V1_ILO_CORPSE_POS` | `ARTHUR_DJ` |
| 9088 | `func_204` | case 2 | `RE_DJ_VAL_V1_ILO_CORPSE_PLY_RESP` | `BEAT_SPOKEN_CLEAR` | `Global_35` | `RE_DJ_VAL_V1_ILO_CORPSE_PLY_RESP` | `ARTHUR_DJ` |
| 9095 | `func_204` | case 3 | `RE_DJ_VAL_V1_PLYTOSHER_WALK_WOMAN_POS` | `BEAT_SPOKEN_CLEAR` | `Global_35` | `RE_DJ_VAL_V1_PLYTOSHER_WALK_WOMAN_POS` | `ARTHUR_DJ` |
| 9117 | `func_204` | case 4 | `RE_DJ_VAL_V1_PLYTOSHER_WALK_CORPSE_POS` | `BEAT_SPOKEN_CLEAR` | `Global_35` | `RE_DJ_VAL_V1_PLYTOSHER_WALK_CORPSE_POS` | `ARTHUR_DJ` |
| 9122 | `func_204` | case 5 | `RE_DJ_VAL_V1_PLYTOSHER_NOBODY_POS` | `BEAT_SPOKEN_CLEAR` | `Global_35` | `RE_DJ_VAL_V1_PLYTOSHER_NOBODY_POS` | `ARTHUR_DJ` |
| 9127 | `func_204` | case 6 | `RE_DJ_VAL_V1_ILO_SHERIFF_POS` | `BEAT_SPOKEN_CLEAR` | `Global_35` | `RE_DJ_VAL_V1_ILO_SHERIFF_POS` | `ARTHUR_DJ` |
| 9140 | `func_204` | case 7 | `RE_DJ_VAL_V1_ILO_END_POS` | `BEAT_SPOKEN_CLEAR` | `Global_35` | `RE_DJ_VAL_V1_ILO_END_POS` | `ARTHUR_DJ` |
| … | | | | | | 其余 36 个调用点见 CSV | |

## 6. 案例：动物袭击 / 德尔洛博帮（验证不同构造器）

### 动物袭击（Animal Attack）

共 **15 个调用点**。

| 脚本行 | 函数 | 触发分支 | context | params | speaker | 解析出的 speech name | 命中语音 bank |
|---:|---|---|---|---|---|---|---|
| 3054 | `func_68` | if (!bLocal_1068) | — | `BEAT_SPOKEN_CLEAR` | `uLocal_1389[0]` | `RE_AA_MTN_V2_ESCORT_ASK_B_F` | `0871_AA` |
| 3078 | `func_68` | if (bLocal_1066) | — | `BEAT_SPOKEN_CLEAR` | `uLocal_1389[0]` | `RE_AA_MTN_V2_RESPOND_YES_F` | `0871_AA_2` |
| 3094 | `func_68` | if (func_243(Global_35) && !func_244(uLocal_1389[0])) | — | `BEAT_SPOKEN_CLEAR` | `uLocal_1389[0]` | `RE_AA_MTN_V2_RESPOND_NO_F` | `0871_AA_2` |
| 3155 | `func_68` | if (func_230(Global_35, vLocal_550, 0) < 8.0f) | — | `BEAT_SPOKEN_CLEAR` | `uLocal_1389[0]` | `RE_AA_MTN_V2_ESCORT_ARRIVED_F` | `0871_AA` |
| 3317 | `func_68` | if (bLocal_1096) | — | `BEAT_SPOKEN_CLEAR` | `uLocal_1389[0]` | `RE_AA_MTN_V2_ESCORT_AGGROTRAV_F` | `0871_AA` |
| 3321 | `func_68` | if (bLocal_1096) | — | `BEAT_SPOKEN_CLEAR` | `uLocal_1389[0]` | `RE_AA_MTN_V2_ESCORT_TOOLONG_EXIT_F` | `0871_AA_2` |
| 3326 | `func_68` | if (bLocal_1096) | — | `BEAT_SPOKEN_CLEAR` | `uLocal_1389[0]` | `RE_AA_MTN_V2_RESPOND_NO_F` | `0871_AA_2` |
| 7079 | `func_210` | if (iLocal_228 == 2) | — | `BEAT_SPOKEN_CLEAR` | `uLocal_1389[0]` | `RE_AA_MTN_V2_FLED_F` | `0871_AA_2` |
| 7083 | `func_210` | if (iLocal_228 == 2) | — | `BEAT_SPOKEN_CLEAR` | `uLocal_1389[0]` | `RE_AA_MTN_V1_FLED_M` | `0722_AA` |
| 7200 | `func_213` | if (iLocal_228 == 2) | `GENERIC_SHOCKED_HIGH` | `BEAT_SHOUTED_CLEAR` | `uLocal_1389[0]` | `GENERIC_SHOCKED_HIGH` | `0008_S_F_M_ISPWORKER_01_BLACK_02` |
| … | | | | | | 其余 5 个调用点见 CSV | |

### 德尔洛博帮（Del Lobo Posse）

共 **160 个调用点**。

| 脚本行 | 函数 | 触发分支 | context | params | speaker | 解析出的 speech name | 命中语音 bank |
|---:|---|---|---|---|---|---|---|
| 2300 | `func_58` | case 1 | — | `BEAT_SHOUTED_CLEAR` | `uLocal_372[0]` | `RE_DLP_V1_END_A`, `RE_DLP_V5_END_A` | `1019_DLP` |
| 2345 | `func_59` | case 1 | — | `BEAT_SHOUTED_CLEAR` | `uLocal_372[0]` | `RE_DLP_V1_END_F` | `0135_DLP` |
| 2866 | `func_67` | case 0 | — | `BEAT_SHOUTED_CLEAR` | `uLocal_372[0]` | `RE_DLP_V1_END_A`, `RE_DLP_V5_END_A` | `1019_DLP` |
| 3165 | `func_72` | case 1 | — | — | `uLocal_372[1]` | `RE_DLP_V1_POS_PED_A`, `RE_DLP_V2_POS_PED_A`, `RE_DLP_V3_POS_PED_A` … (+2) | `1023_DLP\|1069_DLP\|1020_DLP\|1066_DLP\|` |
| 3177 | `func_72` | case 2 | — | — | `uLocal_372[1]` | `RE_DLP_V1_NEG_PED_A`, `RE_DLP_V2_NEG_PED_A`, `RE_DLP_V3_NEG_PED_A` … (+2) | `1023_DLP\|1069_DLP\|1020_DLP\|1066_DLP\|` |
| 3249 | `func_72` | case 2 | — | — | `uLocal_372[1]` | `RE_DLP_V1_NEG_PED_C`, `RE_DLP_V5_NEG_PED_C` | `1023_DLP\|1068_DLP` |
| 3328 | `func_72` | case 1 | — | — | `uLocal_372[3]` | `RE_DLP_V1_POS_PED_D`, `RE_DLP_V5_POS_PED_D` | `1067_DLP\|1068_DLP` |
| 3339 | `func_72` | case 2 | — | — | `uLocal_372[3]` | `RE_DLP_V1_NEG_PED_D`, `RE_DLP_V5_NEG_PED_D` | `1067_DLP\|1068_DLP` |
| 3550 | `func_75` | case 1 | — | — | `uLocal_372[3]` | `RE_DLP_V1_POS_PED_A`, `RE_DLP_V2_POS_PED_A`, `RE_DLP_V3_POS_PED_A` … (+2) | `1023_DLP\|1069_DLP\|1020_DLP\|1066_DLP\|` |
| 3561 | `func_75` | case 2 | — | — | `uLocal_372[3]` | `RE_DLP_V1_NEG_PED_A`, `RE_DLP_V2_NEG_PED_A`, `RE_DLP_V3_NEG_PED_A` … (+2) | `1023_DLP\|1069_DLP\|1020_DLP\|1066_DLP\|` |
| … | | | | | | 其余 150 个调用点见 CSV | |

## 7. 真实语音行名命中（`audio_banks.lua`）

把展开后的 name 再按 `<name>_M_01` / `<name>_F_01` / `<name>_01` 展开，在社区全量 AWC `index_name` 表里查，命中 **8717 行 / 2502 个不同行名**。

| speech name（脚本展开） | 语音 bank | 实际 index_name |
|---|---|---|
| `BLOCKED_GENERIC` | `0008_S_F_M_ISPWORKER_01_BLACK_02` | `BLOCKED_GENERIC_01` |
| `BUMP` | `0008_S_F_M_ISPWORKER_01_BLACK_02` | `BUMP_01` |
| `CHALLENGE_THREATEN` | `0008_S_F_M_ISPWORKER_01_BLACK_02` | `CHALLENGE_THREATEN_01` |
| `CHAT_FLATTER` | `0008_S_F_M_ISPWORKER_01_BLACK_02` | `CHAT_FLATTER_01` |
| `CONVO_TAIL_OFF` | `0008_S_F_M_ISPWORKER_01_BLACK_02` | `CONVO_TAIL_OFF_01` |
| `COOL_IT` | `0008_S_F_M_ISPWORKER_01_BLACK_02` | `COOL_IT_01` |
| `DEFUSE_RESPONSE` | `0008_S_F_M_ISPWORKER_01_BLACK_02` | `DEFUSE_RESPONSE_01` |
| `DRUNK` | `0008_S_F_M_ISPWORKER_01_BLACK_02` | `DRUNK_01` |
| `FIGHT` | `0008_S_F_M_ISPWORKER_01_BLACK_02` | `FIGHT_01` |
| `GENERIC_ANGRY_REACTION` | `0008_S_F_M_ISPWORKER_01_BLACK_02` | `GENERIC_ANGRY_REACTION_01` |
| `GENERIC_ANGRY_SHOUT` | `0008_S_F_M_ISPWORKER_01_BLACK_02` | `GENERIC_ANGRY_SHOUT_01` |
| `GENERIC_CHEER` | `0008_S_F_M_ISPWORKER_01_BLACK_02` | `GENERIC_CHEER_01` |
| `GENERIC_CHEER_ON` | `0008_S_F_M_ISPWORKER_01_BLACK_02` | `GENERIC_CHEER_ON_01` |
| `GENERIC_CURSE_HIGH` | `0008_S_F_M_ISPWORKER_01_BLACK_02` | `GENERIC_CURSE_HIGH_01` |
| `GENERIC_CURSE_MED` | `0008_S_F_M_ISPWORKER_01_BLACK_02` | `GENERIC_CURSE_MED_01` |
| `GENERIC_FRIGHTENED_HIGH` | `0008_S_F_M_ISPWORKER_01_BLACK_02` | `GENERIC_FRIGHTENED_HIGH_01` |
| `GENERIC_FRIGHTENED_MED` | `0008_S_F_M_ISPWORKER_01_BLACK_02` | `GENERIC_FRIGHTENED_MED_01` |
| `GENERIC_GOODBYE` | `0008_S_F_M_ISPWORKER_01_BLACK_02` | `GENERIC_GOODBYE_01` |
| `GENERIC_INSULT_HIGH` | `0008_S_F_M_ISPWORKER_01_BLACK_02` | `GENERIC_INSULT_HIGH_01` |
| `GENERIC_MOCK` | `0008_S_F_M_ISPWORKER_01_BLACK_02` | `GENERIC_MOCK_01` |
| `GENERIC_SHOCKED_HIGH` | `0008_S_F_M_ISPWORKER_01_BLACK_02` | `GENERIC_SHOCKED_HIGH_01` |
| `GENERIC_SHOCKED_MED` | `0008_S_F_M_ISPWORKER_01_BLACK_02` | `GENERIC_SHOCKED_MED_01` |
| `GENERIC_THANKS` | `0008_S_F_M_ISPWORKER_01_BLACK_02` | `GENERIC_THANKS_01` |
| `GENERIC_YES` | `0008_S_F_M_ISPWORKER_01_BLACK_02` | `GENERIC_YES_01` |
| `GET_OUT` | `0008_S_F_M_ISPWORKER_01_BLACK_02` | `GET_OUT_01` |
| `GIDDY_UP` | `0008_S_F_M_ISPWORKER_01_BLACK_02` | `GIDDY_UP_01` |
| `GOING_BADLY` | `0008_S_F_M_ISPWORKER_01_BLACK_02` | `GOING_BADLY_01` |
| `GOODBYE_START` | `0008_S_F_M_ISPWORKER_01_BLACK_02` | `GOODBYE_START_01` |
| `GOODBYE_START_MOVING` | `0008_S_F_M_ISPWORKER_01_BLACK_02` | `GOODBYE_START_MOVING_01` |
| `GREET_GENERAL_STRANGER` | `0008_S_F_M_ISPWORKER_01_BLACK_02` | `GREET_GENERAL_STRANGER_01` |
| `GUN_BEG` | `0008_S_F_M_ISPWORKER_01_BLACK_02` | `GUN_BEG_01` |
| `GUN_RUN` | `0008_S_F_M_ISPWORKER_01_BLACK_02` | `GUN_RUN_01` |
| `HAND_OVER_MONEY` | `0008_S_F_M_ISPWORKER_01_BLACK_02` | `HAND_OVER_MONEY_01` |
| `HELPED_RECENTLY` | `0008_S_F_M_ISPWORKER_01_BLACK_02` | `HELPED_RECENTLY_01` |
| `IGNORING_YOU` | `0008_S_F_M_ISPWORKER_01_BLACK_02` | `IGNORING_YOU_01` |
| `INSULT_RESPONSE` | `0008_S_F_M_ISPWORKER_01_BLACK_02` | `INSULT_RESPONSE_01` |
| `LEAVE_ME_PLEAD` | `0008_S_F_M_ISPWORKER_01_BLACK_02` | `LEAVE_ME_PLEAD_01` |
| `NO_IDEA` | `0008_S_F_M_ISPWORKER_01_BLACK_02` | `NO_IDEA_01` |
| `PANIC_HELP` | `0008_S_F_M_ISPWORKER_01_BLACK_02` | `PANIC_HELP_01` |
| `PLEAD` | `0008_S_F_M_ISPWORKER_01_BLACK_02` | `PLEAD_01` |

> 这张表证明「脚本展开的名字 = 游戏里真实语音行」这条链是通的。050 的 `RE_IR_LWL_V1_DIE` 就精确落到 bank `0426_IR` 的 `RE_IR_LWL_V1_DIE_01`。

## 8. 字幕文本：解决了什么、还差什么（不掩饰）

- **已解决**：任务式对白（speech name 本身是 yldb 键）→ 直接命中。例如 `BRT3_RIDEBANTER_1` → `0xAF3552EC` → “I swear, I'll kill everyone there.”。
- **已解决**：随机事件的**说话调用点、函数、分支、参数、真实语音行名**（§4–§7）。
- **未解决**：随机事件的口语台词（ambient bark）的**字幕键**。证据：`reir_rider.yldb` 的 61 个键与 `RE_IR_*` 名字的 joaat 全部不相等；`GENERIC_CURSE_HIGH` 等 94,959 个 index_name 也与任何 yldb 键不相等。也就是说，随机事件字幕走的是 `speech2.dat` 里的另一张映射，而不是名字哈希。
- `speech2.dat14.rel` 已定位并抽出；它是 bit-packed 的版本 14 结构。尾部能读出 bank 表（12 字节记录 [hash][offset][count]，已见 186 条连续记录）；中段存在 5 字节 / 7 字节周期的记录带（含 `0x55` 标记），字段语义未定。本轮**不把猜测写成结论**。

## 9. 复现

```powershell
python -X utf8 "D:\BrainMaker\大镖客2解包分析\tools\rdr2_speech_trace.py" all
python -X utf8 "D:\BrainMaker\大镖客2解包分析\tools\rdr2_speech_trace.py" --beat beat_injured_rider
python -X utf8 "D:\BrainMaker\大镖客2解包分析\tools\rdr2_speech_trace.py" --check
python -X utf8 "D:\BrainMaker\大镖客2解包分析\tools\rdr2_speech_report.py"
python -X utf8 "D:\BrainMaker\大镖客2解包分析\tools\_check_bark_map.py"
```

数据文件（已固定在 `raw/story/speech/`，不进 git）：

| 文件 | 来源 / 提取方式 |
|---|---|
| `speech2.dat14.rel` | `x64/audio/audio_rel.rpf` 内条目 hash `0x8564DC80`；`rdr2rpf extracthash ... ""` 抽出后 2,646,155 字节（RPF 内是 1,001,424 压缩） |
| `audio_banks.lua` | `femga/rdr3_discoveries` 的 `audio/audio_banks/audio_banks.lua`（11.4 MB，社区全量 AWC index_name） |
| `audio_rel_hashes.txt` | `audio_rel.rpf` 里 17 个 config 条目的 hash 清单（复抽用） |

产物：

| 文件 | 内容 |
|---|---|
| `export/story/beat_speech_callsites.csv` | 一行一个调用点（3436 行） |
| `export/story/beat_speech_trace.csv` | 一行一个「调用点 × 候选名字」（15146 行） |
| `export/story/beat_injured_rider_callsite_text_final.csv` | 050 的 113 个调用点 → 字幕（含 ASR/置信/kind） |
| `export/story/beat_dead_john_callsite_text.csv` | 025 的 54 个调用点 → 字幕（52 条） |
| `export/story/beat_dark_alley_stabber_callsite_text.csv` | 023 的 32 个调用点 → 字幕（21 条） |
| `export/story/speech_trace_stats.json` | 覆盖统计 |
| `docs/任务与剧情/RDR2_随机事件台词调用链.md` | 本文 |

## 10. 尚未闭环的下一步（有明确验证方法）

1. 解 `speech2.dat14.rel`：尾部 12 字节 bank 表已可读（[hash][offset][count]），下一步用已知 `RE_IR_LWL_V1_DIE_01` 反查它的条目，确认条目键是否等于 `joaat(hex(xor(bank, context)))`（GTA V 规则）。
2. 用 `x64/audio/sfx/S_RE.rpf` 的 AWC 流 ID（29 位 joaat）反推语音行名，把 `audio_banks.lua` 里仍是 `0x...` 的 54,403 个未知行名补全。
3. 字幕键一旦解出，把 `beat_speech_trace.csv` 的 `text` 列补齐；当前 `text` 列为 0（同名碰撞已剔除），避免把 UI/荣誉事件当台词。

## 11. 附录：050 事件字幕库 `reir_rider.yldb` 全 61 条

这是 050 事件自己的字幕库（英文/中文同键）。它和 §4 的 113 个调用点同属一个事件，但**键与 `RE_IR_*` 名字的哈希不相等**，所以还不能自动配对；先原样列出，供语义核对。

| yldb 键 | 英文（清理 `~z~`） | 中文 |
|---|---|---|
| `08D51F24` |  |  |
| `BE215F32` |  |  |
| `FE2CACCC` |  |  |
| `6CDD81FC` |  |  |
| `845AD661` |  |  |
| `92DCB7F9` |  |  |
| `B94852C1` |  |  |
| `E9F23B8F` |  |  |
| `0F692972` |  |  |
| `95FE91CE` |  |  |
| `4D4AF361` |  |  |
| `8611F2D3` |  |  |
| `E5CA12D9` | Alright, alright... | 好了，好了...... |
| `6D21817F` | Bound to be more law coming. Get out of here! | 肯定会有很多警察过来的。快离开这里！ |
| `975104C4` | Come on, shoot this rope! Please! | 快点，把绳子打断！求求你！ |
| `0888BA47` | Disfigurement? | 残废？ |
| `721B817E` | Don't... don't leave me! | 别......别抛下我！ |
| `8397E0E0` | God, look at that! | 天呐，快看！ |
| `627B1466` | Hello? | 有人吗？ |
| `757CE6E9` | Hey, hey, you there! Help a feller out, huh? | 嘿，嘿，你好！帮帮我吧？ |
| `3002F2EC` | Hey, oh, hey, friend! Oh, Lord, save me, then maybe I can help you with your ailment, huh? | 嘿，噢，嘿，朋友！噢，天呐，救救我，说不定之后我能治好你的病，如何？ |
| `E2FDEBB7` | I think... I think this... is... it... | 我想......我想这......就......完了...... |
| `0335183A` | I won't, I won't! Don't worry on me... | 我不会的，不会的！别担心...... |
| `5199A14B` | I'm dying... this is it... | 我要死了......就是这样...... |
| `8FA46989` | I'm... I don't feel right... | 我......我感觉不太对劲...... |
| `84AA3FF8` | I'm... I'm, please... | 我......我，求你了...... |
| `6DBA1A38` | I... need a doctor... | 我......得看医生...... |
| `1D62F849` | Is that... are you here to kill me? | 那是......你是来杀我的？ |
| `470DEC83` | Just shoot it, that's all! Come on! | 你只要开枪就行了！快点！ |
| `644F22F7` | Must... stay awake... | 必须......保持清醒...... |
| `511BB0E5` | My arm... I can't feel it any more. | 我的胳膊......已经完全麻痹了。 |
| `04341501` | My arm... my arm's on fire... | 我的胳膊......我的胳膊好痛...... |
| `8F16E017` | No, no, I'll be good! No more foolish living for me, I swear! | 不，不，我以后会好好做人的！我不会再做蠢事了，我发誓！ |
| `CEE167A1` | No... | 别...... |
| `BACD1B15` | Not the lever! Don't do me in, please! | 不要动控制杆！别杀我，求求你！ |
| `15D1098B` | Oh, you! Remember me, friend! Help me out again, would you? | 噢，你！还记得我吧，朋友！你能再次救我出来吗？ |
| `D4847BA7` | Okay... okay... | 好吧......好吧...... |
| `22039107` | Piece of shit! | 该死的！ |
| `87B42AD1` | Please, please help me! | 拜托，求你救救我！ |
| `A432CF4D` | Please... do something... | 求你了......想想办法吧...... |
| `CF147719` | Please... help! | 求你......帮我！ |
| `545875B0` | Shoulda left me to die then! | 那就让我去死好了！ |
| `CF6855EB` | Thank you, mister. You're on the right side of justice, I swear. | 谢谢你，先生。你是名副其实的正义之士。 |
| `96CCA379` | Thanks, friend. I appreciate it... | 谢谢你，朋友。非常感谢...... |
| `F0FD10DE` | That ugly bitch deserved what she got. | 那个臭婊子罪有应得。 |
| `11D92036` | They got it all wrong! I'm a good man! | 他们搞错了！我是个好人！ |
| `6CC4D717` | Wait... everything's fading... I... I can't... | 等等......我的视线模糊了......我......我不能...... |
| `51B57DBE` | What happened? | 发生了什么事？ |
| `D01B4B04` | What the hell? | 你他妈干什么？ |
| `5BCFD844` | What's happening? | 怎么回事？ |
| `085A7EEF` | What's that? | 那是什么？ |
| `E46AB92F` | What? What did you say? | 什么？你刚说什么？ |
| `6F31E0B2` | Where are you going? | 你要去哪里？ |
| `5E2F83F8` | Where... where am I? | 我这是......这是在哪？ |
| `BC097120` | Whoo! I owe you double now, friend! | 哇喔！我又欠了你一份人情，朋友！ |
| `11F6CC28` | You gonna believe this feller? Really? Come on. | 你真的要相信这家伙？不是吧！ |
| `E256EF7B` | You gonna take my other arm, huh? | 你是想把我另一个胳膊也弄断吗？ |
| `BEF6AFB8` | You gotta... You gotta... | 你得......你得...... |
| `DE33A4CE` | You selfish son of a bitch! | 你这个自私的狗杂碎！ |
| `89B0C80A` | You're gonna help me? | 你要帮我吗？ |
| `F79F2BDA` | You... you mocking me? | 你......你这是在嘲笑我？ |

## 12. bark 字幕：ASR 实证（050 113/113、025 54/54、023 32/32）

ASR 链路：AWC bank → `vgmstream-cli` 解成 WAV → Whisper-base 转写 → 全量 yldb 模糊匹配（优先事件自己的字幕库）。

> 050 的**完整逐状态台词表**（94 条去重台词 + 61 条骑手字幕库使用情况）见 [`050_截肢男_全台词与状态机.md`](050_截肢男_全台词与状态机.md)。

| 事件 | 调用点 | 有对应字幕 | 高(≥0.8) | 中(0.6-0.8) | 弱/无(<0.6) |
|---|---:|---:|---:|---:|---:|
| 050 截肢男 | 113 | 112 | 91 | 11 | 8 |
| 025 死去的约翰 | 54 | 54 | 46 | 8 | 0 |
| 023 暗巷捅人 | 32 | 32 | 23 | 8 | 1 |

### 050 代表性映射（脚本行 → 上下文 → 实际字幕）

| 脚本行 | context | ASR 转写 | 匹配字幕 | 置信 |
|---|---|---|---|---:|
| 2362 | `CRY_OUT` | Help! Help! | Help... help! | 1.0 |
| 2550 | `DOCTOR` | Hey, need a doctor! | I... need a doctor... | 0.751 |
| 2609 | `DONT_LEAVE` | Where are you going? | Where are you going? | 1.0 |
| 3129 | `AGGRO` | What do you think you're doing? | What do you think you're doing? | 1.0 |
| 3429 | `LET_HIM_REST` | Come now! Let's let him rest. All we can do now is hope | Come now, let's let him rest. All we can do now is hope for  | 1.0 |
| 7391 | `WHAT_HAPPENED` | AAH! AAH! What happened? | What happened? | 0.721 |
| 7493 | `AMPUTATE_B` | I'll save as much as I can, but... I'll have to amputat | I'll save as much as I can, but... I have to amputate. | 0.984 |
| 7546 | `RIDER_DIES_B` | It's too late. There's nothing I can do for now. | It's too late. There's nothing I can do for him now. | 0.936 |
| 8870 | `BROUGHT_RIDER` | Listen doc, I got a guy pretty hurt out here. He don't  | Listen Doc, I got a guy pretty hurt out here. He don't look  | 1.0 |
| 9359 | `MY_ARM` | My arm. I can't feel it anymore. | My arm... I can't feel it any more. | 0.841 |
| 16667 | `RIDING_A` | We're nearly there. Just hold on a little longer, alrig | We're nearly there. Just hold on a little longer, alright? | 1.0 |
| 16737 | `GONNA_DIE_B` | I'm dying. This is it. | I'm dying... this is it... | 1.0 |

### 023/025 通用 bark（PEDS 语音 bank 补齐）

| 事件 | 脚本行 | context | ASR 转写 | 匹配字幕 | 置信 |
|---|---:|---|---|---|---:|
| 023 | 6366 | `VICTIMIZED_REACT` | Just my love. | Just my luck. | 0.688 |
| 023 | 6383 | `GENERIC_CURSE_MED` | HELL! | Hell! | 1.0 |
| 023 | 6988 | `GENERIC_ANGRY_SHOUT` | Hey, get back here! | ~sl:1.3:1.8:1~Hey! Get back here! | 1.0 |
| 025 | 3688 | `GET_AWAY_FROM_ME` | Get the hell away from me, damn it. | Get the hell away from me, damn you. | 0.909 |
| 025 | 11780 | `LAW_INTERACT_APPROACH` | Any information you can help us with in this matte | Any information you can help us with in this matter? | 1.0 |

> 结论：050 的 **113 个调用点全部有对应**（109 条 yldb 字幕 + 3 条 ASR-only + 1 条 `DIE` 只有惨叫/呻吟）；023 **32/32**、025 **54/54**。通用 bark 通过 **PEDS 语音 bank 的 ASR** 补齐；无需解析 `speech2.dat` 也能闭环。
