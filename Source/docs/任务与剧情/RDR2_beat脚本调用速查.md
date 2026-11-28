# RDR2 beat 脚本原生调用速查（复刻学习用）

> 实测日期：**2026-11-28**　｜　范围：`大镖客2随机事件分析/01_原材料/01_游戏脚本/beat_*.c`（**116 个**）
> 工具：`tools/rdr2_beat_call_catalog.py`　｜　数据：`export/story/beat_native_calls.csv`、`export/story/beat_native_summary.csv`

---

## 0. 一张表看全貌

| 指标 | 数字 |
|---|---:|
| beat 脚本 | **116** |
| 原生调用点（`NS::FUNC` 形式） | **184,156** |
| 本地函数调用（`func_NNN`） | 391,818（1,891 个不同函数） |
| 命名空间 | **48** |
| 单个 beat 平均原生调用 | 1,588 |

按类（前 18）：

| 命名空间 | 类别 | 调用 | 不同函数 | 出现 beat | 复刻时它管什么 |
|---|---|---:|---:|---:|---|
| `ENTITY` | 实体 | 43,132 | 105 | 116 | 坐标/朝向/死活/可见性（**判定用最多**） |
| `PED` | 人物 | 33,938 | 219 | 116 | 生成、装备、表情、受伤、坐骑、感知 |
| `MISC` | 杂项 | 25,086 | 53 | 116 | 计时、随机、位标记、`GET_HASH_KEY` |
| `TASK` | **移动/行为** | 12,587 | 201 | 116 | 走位、跟随、逃跑、搜刮、瞄准、动画 |
| `PLAYER` | 玩家 | 10,694 | 41 | 116 | 玩家 ped、自由瞄准、交互目标 |
| `WEAPON` | 武器 | 6,275 | 34 | 115 | 给枪、开火、弹道 |
| `ANIMSCENE` | **演出/动画场景** | 6,021 | 30 | 97 | 整段演出（`*.ycd` 场景）播放与绑定 |
| `AUDIO` | **语音/音效** | 4,016 | 45 | 116 | 说话函数、音频场景、语音查询（见另一份文档） |
| `MAP` | 地图数据 | 3,986 | 21 | 116 | 地图标记/地名 |
| `VOLUME` | 区域 | 3,597 | 14 | 116 | 触发体/搜索区/禁行区 |
| `PAD` | **输入** | 3,251 | 11 | 114 | 屏蔽按键、读输入（与 UI 提示成对） |
| `STREAMING` | 流式加载 | 1,949 | 27 | 116 | 请求/释放模型 |
| `CAMERA` | 镜头 | 1,380 | 52 | 116 | 过场/跟随/镜头提示 |
| `SCRIPT` | 脚本工具 | 1,345 | 12 | 116 | 计时器、脚本事件参数 |
| `NETWORK` | 网络 | 1,336 | 8 | 116 | 联机判定（SP 里恒 false） |
| `OBJECT` | 道具 | 1,154 | 27 | 111 | 造/删道具、门的状态 |
| `HUD` | **任务提示/UI** | 544 | 9 | 116 | 屏幕坐标、字符串长度、雷达开关 |
| `UIFEED` | **通知栏** | 625 | 2 | 116 | 清/查左上角通知 |

> 完整 48 类见 `export/story/beat_native_summary.csv`。

---

## 1. 复刻主线 A：怎么让 NPC「动起来」= `TASK` + `TASK::OPEN_SEQUENCE_TASK`

| 调用 | 次数 | 作用 | 真实样例 |
|---|---:|---|---|
| `TASK::OPEN_SEQUENCE_TASK` | 1,365 | 开一个**任务序列**（后续 TASK 都塞进它） | `beat_animal_attack.c:2770` |
| `TASK::CLOSE_SEQUENCE_TASK` | 625 | 关序列 | `beat_animal_attack.c:2776` |
| `TASK::CLEAR_SEQUENCE_TASK` | 923 | 清空 | `beat_animal_attack.c:2778` |
| `TASK::TASK_PLAY_ANIM` | 591 | 播动画片段 | `beat_animal_attack.c:2828` |
| `TASK::TASK_FOLLOW_NAV_MESH_TO_COORD` | 463 | 沿导航网格走到点 | `beat_animal_attack.c:7180` |
| `TASK::TASK_FLEE_PED` | 462 | 逃跑 | `beat_animal_attack.c:646` |
| `TASK::TASK_LOOK_AT_ENTITY` | 439 | 转头看 | `beat_animal_attack.c:6983` |
| `TASK::CLEAR_PED_TASKS` | 507 | 清任务 | `beat_animal_attack.c:644` |

**复刻顺序**（beat 里的标准套路）：

```c
TASK::OPEN_SEQUENCE_TASK(&seq);
    TASK::TASK_FOLLOW_NAV_MESH_TO_COORD(0, x, y, z, 1.0f, -1, 0.0f, 0, 0.0f);   // 0 = 用序列里最新那个 ped
    TASK::TASK_PLAY_ANIM(0, "amb@...", "idle", ...);
TASK::CLOSE_SEQUENCE_TASK(seq);
AI::TASK_PERFORM_SEQUENCE(ped, seq);   // 真正下发
TASK::CLEAR_SEQUENCE_TASK(&seq);       // 下发完就清，防泄漏
```

---

## 2. 复刻主线 B：整段演出 = `ANIMSCENE`（97/116 个 beat 用）

| 调用 | 次数 | 作用 | 样例 |
|---|---:|---|---|
| `ANIMSCENE::REQUEST_ANIM_SCENE_PLAY_LIST` | 836 | 预载演出清单 | `beat_animal_attack.c:7530` |
| `ANIMSCENE::SET_ANIM_SCENE_ENTITY` | 600 | 把 ped/道具绑进场景的槽位 | `beat_animal_attack.c:4905` |
| `ANIMSCENE::SET_ANIM_SCENE_PLAY_LIST` | 575 | 选播哪一段 | `beat_animal_attack.c:2738` |
| `ANIMSCENE::DOES_ANIM_SCENE_EXIST` | 568 | 是否加载好 | `beat_animal_attack.c:1011` |
| `ANIMSCENE::SET_ANIM_SCENE_BOOL` | 487 | 给场景传布尔参数（分支演出） | `beat_animal_attack.c:7331` |
| `ANIMSCENE::IS_ANIM_SCENE_RUNNING` | 381 | 是否在播 | `beat_animal_attack.c:2730` |

**复刻要点**：`SET_ANIM_SCENE_ENTITY(scene, "槽位名", ped, 0)` 里的槽位名（如 `"Dr"`、`"Player"`）
必须和 `.ycd` 里一致；槽位名在脚本里是**字符串字面量**，可直接搜。

---

## 3. 复刻主线 C：提示 / UI / 输入

### 3.1 `HUD`（544 次 / 9 个函数）

| 调用 | 次数 | 样例 |
|---|---:|---|
| `HUD::GET_LENGTH_OF_LITERAL_STRING` | 358 | `beat_animal_attack.c:18606` |
| `HUD::GET_HUD_SCREEN_POSITION_FROM_WORLD_POSITION` | 117 | `beat_animal_attack.c:6903` |
| `HUD::GET_STRING_FROM_HASH_KEY` | 25 | `beat_animal_attack.c:34495` |
| `HUD::IS_RADAR_HIDDEN` | 23 | `beat_animal_attack.c:34138` |
| `HUD::TEXT_BLOCK_IS_LOADED` / `TEXT_BLOCK_REQUEST` | 7 / 5 | `beat_bounty_transport.c:1592` |
| `HUD::DISPLAY_HUD` | 7 | `beat_disabled_beggar.c:588` |

> ⚠️ **重要观察**：116 个随机事件脚本里**没有任何 `UILOG::` / 目标文字更新调用**，
> `HUD` 只有上面这 9 个（且 `GET_LENGTH_OF_LITERAL_STRING` 占 2/3）。
> 也就是说**随机事件不写任务目标 HUD** —— 目标文字是**任务（mission）**才有的。
> 这正是"随机事件在 UI 上只有提示条/通知"的原因。

### 3.2 `UIFEED`（625 次 / 2 个函数）

| 调用 | 次数 | 样例 |
|---|---:|---|
| `UIFEED::UI_FEED_CLEAR_CHANNEL` | 599 | `beat_animal_attack.c:3652` |
| `UIFEED::UI_FEED_GET_CURRENT_MESSAGE` | 26 | `beat_animal_attack.c:36054` |

### 3.3 `PAD`（3,251 次 / 11 个函数）

| 调用 | 次数 | 样例 |
|---|---:|---|
| `PAD::DISABLE_CONTROL_ACTION` | 2,403 | `beat_animal_attack.c:8416` |
| `PAD::IS_CONTROL_PRESSED` | 532 | `beat_animal_attack.c:18932` |
| `PAD::IS_CONTROL_JUST_PRESSED` | 119 | `beat_animal_attack.c:18986` |
| `PAD::GET_CONTROL_NORMAL` | 112 | `beat_campfire_ambush.c:24568` |
| `PAD::ENABLE_CONTROL_ACTION` | 57 | `beat_consequence.c:7280` |

**复刻要点**：`DISABLE_CONTROL_ACTION(0, joaat("INPUT_..."), true)` 通常和
**演出/搜刮/对话**成对出现（禁玩家乱动），演出结束 `ENABLE_*` 放开。

---

## 4. 其他常用类（各取前 6）

| 类 | 代表调用（次数） |
|---|---|
| `ENTITY` | `DOES_ENTITY_EXIST`(10,948)、`IS_ENTITY_DEAD`(9,074)、`GET_ENTITY_COORDS`(4,759)、`HAS_ENTITY_CLEAR_LOS_TO_ENTITY`(1,483) |
| `PED` | `SET_PED_CONFIG_FLAG`(7,222)、`IS_PED_HUMAN`(1,742)、`GET_PED_CONFIG_FLAG`(1,544)、`IS_PED_RAGDOLL`(1,319)、`IS_PED_INJURED`(1,220)、`GET_MOUNT`(999) |
| `PLAYER` | `PLAYER_ID`(3,643)、`PLAYER_PED_ID`(1,456)、`GET_PLAYER_INTERACTION_TARGET_ENTITY`(467)、`IS_PLAYER_FREE_AIMING_AT_ENTITY`(356) |
| `WEAPON` | `IS_WEAPON_VALID`(1,753)、给枪/开火（见 CSV） |
| `VOLUME` | `DOES_VOLUME_EXIST`(2,167)、`CREATE_VOLUME_AGGREGATE`(282)、`IS_POINT_IN_VOLUME`(171)、`CREATE_VOLUME_BOX`(65) |
| `OBJECT` | `GET_OFFSET_FROM_COORD_AND_HEADING_IN_WORLD_COORDS`(564)、`CREATE_OBJECT`(158)、`DOOR_SYSTEM_SET_DOOR_STATE`(59) |
| `CAMERA` | `IS_FIRST_PERSON_CAMERA_ACTIVE`(179)、`IS_GAMEPLAY_HINT_ACTIVE`(175)、`STOP_GAMEPLAY_HINT`(119) |
| `LAW` | `IS_LAW_INCIDENT_ACTIVE`(115)、`GET_PLAYER_REGISTERED_CRIME`(115)、`SUPPRESS_CRIME_THIS_FRAME`(18) |
| `EVENT` | `IS_SHOCKING_EVENT_IN_SPHERE`(583)、`ADD_SHOCKING_EVENT_FOR_ENTITY`(120) |

---

## 5. 怎么查自己关心的事件

```powershell
# 某个 beat 里所有 TASK:: 调用（按次数）
Import-Csv export\story\beat_native_calls.csv |
  Where-Object { $_.beat -eq 'beat_injured_rider' -and $_.namespace -eq 'TASK' } |
  Sort-Object { [int]$_.count } -Descending |
  Select-Object native, count, first_line -First 20

# 哪些事件用了某个函数
Import-Csv export\story\beat_native_calls.csv |
  Where-Object { $_.native -eq 'SET_ANIM_SCENE_BOOL' } |
  Sort-Object { [int]$_.count } -Descending |
  Select-Object beat, count, first_line
```

---

## 6. 已知坑（读这些 `.c` 时的通用注意事项）

1. **`func_NNN` 不是原生**：1,891 个本地函数，占全部调用点的 2/3；它们多是反编译出的"库函数"
   （`func_60` 说话、`func_76` 说话、`func_444` 转头…）。要看某个 `func_` 干什么，直接跳到它的定义。
2. **`BUILTIN::` 是 VM 层**：`TO_FLOAT` / `VDIST2` / `VAR_STRING` 这类不是游戏 API，
   是脚本虚拟机的算术/字符串拼装，复刻时可忽略。
3. **`DECORATOR::` 是跨脚本变量**：`DECOR_EXIST_ON` / `DECOR_SET_*`，事件常用来做"已触发"标记。
4. **`MISC::GET_HASH_KEY` 是字符串→哈希**：等价于我们文档里的 `joaat()`，
   所以脚本里 `GET_HASH_KEY("RE_...")` 和 `joaat("RE_...")` 是一回事。
5. **同一函数在不同 beat 里次数差 10 倍是正常的**：`IS_PED_INJURED` 在截肢男里几十次、在赛马里 0 次。

---

## 7. 复现

```powershell
cd D:\BrainMaker\大镖客2解包分析
python -X utf8 tools\rdr2_beat_call_catalog.py --top 40
```

产物：`export/story/beat_native_calls.csv`（逐 beat 逐函数，含 `first_line`）、
`export/story/beat_native_summary.csv`（48 类汇总）。
