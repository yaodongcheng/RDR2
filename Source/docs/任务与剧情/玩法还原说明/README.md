# RDR2 随机事件 · 玩法还原说明

> **目的**：把 116 个 RDR2 随机事件，从「源码 / 状态机 / 台词 / 视频」翻译成**其他引擎可以直接照着做**的玩法规格。
>
> **读者**：关卡策划、系统程序、动画/音频、QA。
>
> **边界**：本文不复刻 RDR2 引擎内部，也不把反编译变量名当玩法名；只回答五件事：
> 1. 什么时候、在哪里触发；
> 2. 玩家看到什么、能做什么；
> 3. 选择/失败/超时分别发生什么；
> 4. 需要哪些角色、道具、动画、语音、字幕；
> 5. 怎么清理、存档、避免卡死。
>
> 每个事件一份 `<编号>_<中文名>.md`；本文件是**共性架构 + 数据契约 + 验收标准**，单事件文档只写该事件的差异。索引见 [`索引.csv`](索引.csv)。

---

## 0. 文档状态与证据等级

每份事件文档开头都有一张口径卡，至少包含：

| 项 | 说明 |
|---|---|
| 事件 | 编号 / 中文名 / 英文名 / `beat_*.c` |
| 版本 | 源码行数 / SHA256（若有） |
| 图 | 多状态机 JSON 路径、机/节点/边数 |
| 文档状态 | `自动草案` / `人工补充` / `已按源码核对` |
| 对白覆盖 | 有中文的调用点 / 全部调用点 |
| 视频 | 对应的 B 站分P（若有） |

**证据等级（写进表格，不许混用）**：

| 等级 | 含义 | 允许写法 |
|---|---|---|
| `源码` | 直接读到赋值/条件/调用 | 可下确定结论 |
| `解析` | 解析器抽取并对过行号 | 可下结构结论，注明口径 |
| `视频` | 视频 OCR / 画面看到，未绑定源码 | 只能写“视频可见” |
| `人工补录` | 解析器没抓到，逐行核对后补 | 必须给行号/理由 |
| `待核` | 目前无法证明 | 只能写“待核”，不能补剧情 |

> `自动草案` = 从状态机 JSON / 台词表批量生成，未逐条做演出语义审阅；
> 它适合当**实现底稿**，不能当“已经验收的玩法说明”。

---

## 1. 五层还原架构

把 RDR2 的一个 beat 拆成五层，其他引擎按同样分层实现即可：

```text
┌──────────────────────────────────────────────────────┐
│ 1. World Director（世界调度）                          │
│    区域/时间/章节/概率/冷却/前置 → 决定“刷不刷”          │
└───────────────────────┬──────────────────────────────┘
                        ▼
┌──────────────────────────────────────────────────────┐
│ 2. Event Controller（事件状态机）                      │
│    阶段推进 / 计时 / 距离 / 死亡 / 外部写入 / 监视器      │
└───────────────────────┬──────────────────────────────┘
                        ▼
┌──────────────────────────────────────────────────────┐
│ 3. Interaction（交互提示）                             │
│    lock-on prompt / POS·NEG / 物品检查 / 禁用/灰显       │
└───────────────────────┬──────────────────────────────┘
                        ▼
┌──────────────────────────────────────────────────────┐
│ 4. Presentation（演出）                                │
│    anim scene / task / 语音 / 字幕 / 镜头 / VFX          │
└───────────────────────┬──────────────────────────────┘
                        ▼
┌──────────────────────────────────────────────────────┐
│ 5. Result & Cleanup（结果与清理）                       │
│    荣誉 / 奖励 / 关系 / 通缉 / 尸体 / 冷却 / 存档         │
└──────────────────────────────────────────────────────┘
```

**关键原则**：

1. **状态机只描述“事件阶段”**，不要把动画片段、UI 提示、镜头段落当成状态。
2. **触发器不在 beat 脚本里**。RDR2 的随机事件由 world/region 调度系统放置；本套文档能确认的触发器很少，绝大多数标 `待核`，不要凭空补“概率 5% / 夜晚 / 第三章”。
3. **交互提示与状态机分离**。提示是“玩家能按什么”，状态机是“事件走到哪”；两者不要互相硬编码。
4. **演出可替换**。RDR2 的 anim scene / speech name 是资产名，不是玩法；其他引擎可以用自己的动画/语音，但**时序、时长、打断条件**要保留。
5. **所有外部写入都要有出口**。死亡、玩家离开、超时、任务打断、流式卸载，都必须能回到清理层。

---

## 2. 数据契约（建议其他引擎直接吃这份 JSON）

单事件定义建议落成如下结构（字段可按引擎裁剪，但语义别丢）：

```json
{
  "event_id": "re_002_animal_mauling",
  "source": {
    "beat": "beat_animal_mauling",
    "script": "大镖客2随机事件分析/01_原材料/01_游戏脚本/beat_animal_mauling.c",
    "sha256": "…"
  },
  "type": "animal",
  "trigger": {
    "region_tags": ["wilderness", "roadside"],
    "position": { "mode": "random_near_road", "radius_m": 50 },
    "time_window": null,
    "chapter": null,
    "weather": null,
    "chance": null,
    "cooldown_s": null,
    "prerequisites": []
  },
  "actors": [
    { "role": "victim", "model": "RE_ANIMALMAULING_MALES_01", "voice_bank": "0465_A_M_M_ValTownfolk_01_WHITE_01", "count": 1 },
    { "role": "wolf", "model": "A_C_WOLF", "count": 1 }
  ],
  "props": ["dead_horse", "whiskey", "health_cure"],
  "stages": [
    { "id": "0", "name": "到达现场", "wait": "玩家进入 55m", "exits": [{ "to": "1", "when": "进入范围" }] }
  ],
  "choices": [
    { "id": "give_whiskey", "input": "POS", "requires": ["whiskey"], "result": "victim_saved" },
    { "id": "give_medicine", "input": "NEG", "requires": ["health_cure"], "result": "victim_saved" }
  ],
  "outcomes": [
    { "id": "helped", "honor": "HONOR_EVENT_STRANGER_HELPED", "reward": "thanks" },
    { "id": "left", "honor": null, "reward": null }
  ],
  "assets": {
    "anim_scenes": ["PBL_TRANS_FROM_RAGDOLL", "PBL_GIVE_WHISKEY_F"],
    "audio_banks": ["ARTHUR_AM", "0465_A_M_M_ValTownfolk_01_WHITE_01"],
    "subtitles": ["RE_AM_FTH_V1_GIVE_MEDICINE", "RE_AM_FTH_V1_SWIGOFTHIS"]
  },
  "cleanup": ["delete prompt", "release ped", "clear blip", "restore player control"]
}
```

字段口径：

| 字段 | 必须写清 |
|---|---|
| `trigger` | 区域、位置、时间、章节、概率、冷却、前置；不知道写 `null` + `待核`，不要猜 |
| `actors` | 角色/动物/载具的**职责**（victim/wolf/law…），模型和语音库分开写 |
| `stages` | 玩家能感知的阶段；每个阶段写“在等什么 / 出口 / 超时” |
| `choices` | 输入键、物品条件、结果；没有选项就空数组 |
| `outcomes` | 荣誉/奖励/关系/通缉/失败；不要编“优先级”，按源码独立分支列 |
| `assets` | anim scene / 语音 bank / speech name / 字幕键；缺资源时写替代方案 |
| `cleanup` | 提示、标记、控制权、NPC、尸体、冷却、存档 |

> 单事件文档里的 JSON 是**底稿**：已知值来自源码/解析，未知值写 `null` 并标 `待核`，不要为了“看起来完整”填假值。

---

## 3. 触发器还原

RDR2 的 beat 脚本**只负责事件开始后的逻辑**；`beat_*.c` 里通常没有“在哪个坐标、几点、多少概率刷”的数据。触发器在 world/region 调度、ymap、人口系统或任务前置里。因此：

### 3.1 必须分开写的两类条件

| 类型 | 例子 | 数据来源 |
|---|---|---|
| **世界调度** | 区域、道路距离、时间窗、天气、章节、概率、冷却 | 多数 `待核`；视频说明只能标 `视频` |
| **事件内前置** | 玩家是否带物品、是否骑马、是否被通缉、NPC 是否死亡 | 源码条件 / `func_*` |

### 3.2 触发器实现建议

```text
每帧/每 0.5s：
  if event_instance_active: return
  if cooldown_remaining > 0: return
  if chapter/time/weather not match: return
  if player not in region_volume: return
  candidates = query_spawn_points(region, type, min_distance, max_distance)
  if candidates empty: return
  if random() > chance: return
  if prerequisites not met: return
  spawn_event(candidates.random(), seed)
```

必须处理：

- **同区域多事件竞争**：同一刷点不要同时刷两个；用事件优先级/占位。
- **玩家速度**：骑马高速经过时，触发器要有“减速/回头”宽容，否则玩家看不到。
- **流式加载**：事件实体未加载时不要判定“玩家离开”，先等加载。
- **存档**：已触发/已完成/冷却中的事件要写进存档，避免读档重复刷。
- **失败重试**：玩家离开/死亡/事件超时后，按设计决定“立即冷却/延迟/永久关闭”。

> 单事件文档的「触发与前置」表里，`待核` 就是**还不能实现**的字段；程序不要用默认值硬填，先找 world 数据或问策划。

---

## 4. 事件状态机还原

### 4.1 状态 = 事件阶段，不是动画片段

RDR2 反编译里的 `switch (iLocal_XXX)` 是**事件局部状态变量**；`case` 数字是源码阶段，不一定是玩家能理解的阶段。其他引擎实现时：

- 用**语义状态**（到达/对话/选择/搬运/交付/收尾），不要照抄 `case 3`；
- 每个状态写：`进入条件 / 在等什么 / 全部出口 / 超时 / 清理`；
- 状态机 JSON 里的 `title`/`details` 是人工整理，优先用；`自动草案` 的标题要复核。

### 4.2 迁移的四种来源

| 来源 | 例子 | 实现 |
|---|---|---|
| 主状态机写入 | `iLocal_677 = 4` | 正常 transition |
| 外部写入 | 监视器/helper 写 `iLocal_659 = 4` | 独立 `external_write` 通道，不画成普通边 |
| 计时/距离 | `timer > 3s`、`distance < 55m` | 条件轮询，注意重置 |
| 动画/交互事件 | `HAS_ANIM_EVENT_FIRED("GIVE_MEDS")` | 订阅动画事件，不要轮询字符串 |

### 4.3 伪代码

```text
on_update(dt):
  switch state:
    case ARRIVE:
      if player_distance < 55: state = CONFRONT
    case CONFRONT:
      if victim_dead: state = CLEANUP
      if player_left: state = CLEANUP
      if anim_scene_phase > 0.44: state = OFFER
    case OFFER:
      create_prompts()
      if player_pressed(POS): play_give_whiskey(); state = GIVE
      if player_pressed(NEG): play_give_medicine(); state = GIVE
      if timeout: state = CLEANUP
    case GIVE:
      if anim_event("GIVE_WHISKEY"): consume("whiskey"); play_player_line(); state = THANKS
      if anim_event("GIVE_MEDS"): consume("health_cure"); play_player_line(); state = THANKS
      if anim_scene_end or interrupt: state = CLEANUP
    case CLEANUP:
      delete_prompts(); release_actors(); clear_blips(); restore_control(); finish()
```

> 单事件文档的「玩家流程」表来自 curated JSON 的根机节点/forks；`自动草案` 的边可能只是词法写入，不等于玩家可见分支，程序实现前要人工复核。

---

## 5. 交互提示还原（lock-on prompt）

RDR2 的随机事件大量使用 **lock-on interaction prompt**：锁定目标后，屏幕上出现 1–2 个按键提示（POS/NEG），不是传统对话轮盘。

### 5.1 实现模型

```text
PromptGroup {
  target_entity
  radius_m
  prompts: [
    { slot: POS, label: "GIVE_WHISKEY", action: "give_whiskey", requires: ["whiskey"], enabled: true },
    { slot: NEG, label: "GIVE_MEDS", action: "give_medicine", requires: ["health_cure"], enabled: true }
  ]
}
```

生命周期：

1. 进入可交互阶段 → `create_group(target, radius)`；
2. 每帧更新可见/可用（距离、目标死亡、玩家状态、物品）；
3. 玩家按键 → 触发 action，**不要在 UI 层直接改事件状态**，交给事件控制器；
4. 离开阶段/中断/死亡 → `destroy_group()`。

### 5.2 物品条件

- 提示可以“显示但灰显”，也可以“没有物品就不显示”；两种都要在文档里写清。
- RDR2 有些脚本**显示前不检查背包**，只在动作触发后扣物品（002 就是这种）；其他引擎如果要做“没药就灰显”，要明确这是**增强**，不是原版行为。

### 5.3 示例：002 的两个提示

```text
sLocal_91[0] = GIVE_WHISKEY, input=INPUT_INTERACT_LOCKON_POS
sLocal_91[1] = GIVE_MEDS,    input=INPUT_INTERACT_LOCKON_NEG
func_106(..., 5.0f)  // 5 米内出现
```

按键后由 anim scene 事件 `GIVE_WHISKEY` / `GIVE_MEDS` 分派；详见 `002_野兽撕咬.md`。

---

## 6. 演出、动画、音频

### 6.1 动画

- RDR2 用 **anim scene**（`PBL_*` / `script@beat@...`）承载演出；其他引擎可以用 Timeline/Sequencer/自研轨道，但保留：
  - 场景进入点/退出点；
  - 角色绑定（谁演谁）；
  - 可打断窗口（玩家按键、受伤、死亡）；
  - 与状态机的同步事件（`GIVE_WHISKEY` 等）。
- 不要把 anim scene 名字当玩法；名字只是资产定位。

### 6.2 语音 / 字幕

- `speech name`（如 `RE_AM_FTH_V1_GIVE_MEDICINE`）是**语音行名**；
- 字幕键通常是 yldb 的 32 位 hash，**不等于** `joaat(speech_name)`（bark 类尤其不是）；
- 其他引擎实现时，建议用自己的 `line_id`，但保留：
  - 说话人；
  - 语音资产；
  - 字幕文本（中/英）；
  - 触发条件/状态；
  - 是否可重叠/可打断。

### 6.2.1 台词与条件的核验顺序（2026-12-03 补）

“什么情况下说什么台词”不能只看 `speech_by_beat` 的中文文本；按下面顺序核：

1. **源码 callsite**：`line` + `branch` + `nodes`（如 `M3.4`）→ 这是“条件”；
2. **语音资产**：`speech name` → AWC stream → ASR 转写 → 这才是“实际说了什么”；
3. **字幕**：yldb key → 中英文 → 这是“字幕写了什么”；
4. **视频**：P 号 + 时间 → 只能标 `视频`，用来交叉验证；
5. 四者不一致时：**以源码 callsite + 音频为准**，ASR 文本只是候选，不能当定稿。

当前 `speech_by_beat` 的 3,525 条中文台词里：

| 来源 | 数量 | 占比 | 可信度 |
|---|---:|---:|---|
| 逐条实证（050/023/025 等） | 348 | 9.9% | 高 |
| 映射直出 | 1,118 | 31.7% | 中高，需抽查 |
| ASR 补匹配 | 2,059 | 58.4% | **中低，必须复核** |

> 所以“台词↔事件”的映射不能全信：58.4% 是 ASR 相似匹配，可能出现 002 那种 MTN/FTH 变体错位，或把通用 bark 匹配到别的 speech name。单事件文档已把 `触发（节点/分支）` 和 `来源/相似度` 分列；ASR 行不要当定稿。

### 6.3 缺资源时

如果拿不到 anim scene / 语音，文档里必须写替代方案：

- 用占位动画 + 字幕；
- 用通用受伤/死亡 bark 代替专属语音；
- 保留时序和交互窗口，不要为了“能跑”删掉分支。

---

## 7. 结果、荣誉、奖励、失败

RDR2 的结果通常不是单一 `success/fail`，而是多个独立记账：

- 荣誉（honor）；
- 金钱/物品；
- 关系/任务标记；
- 通缉/目击；
- 世界状态（World State）；
- 后续事件解锁。

实现建议：

1. **结果分类器**单独一层，不要在状态机里散落 `if`；
2. 每个结果写“条件 / 实际记录 / 后果 / 源码行”；
3. 不要编“DEAD > LOOTED > LEFT”这种优先级，除非源码有互斥 `if/else`；
4. 失败也要有明确结果（目击死亡、被通缉、事件关闭）。

---

## 8. 存档、清理、重复触发

每个事件实例至少存：

```json
{
  "event_id": "re_002_animal_mauling",
  "state": "COOLDOWN",
  "seed": 12345,
  "spawn_point": "wild_04_02_p12",
  "completed": false,
  "cooldown_until": 0,
  "outcome": "helped"
}
```

清理清单：

- 删除 prompt / blip / 地图标记；
- 释放或恢复 NPC（不要留下无敌/冻结的 actor）；
- 删除临时道具/尸体/车辆；
- 恢复玩家控制、武器、通缉状态；
- 停止 anim scene / 音频；
- 写冷却/完成标记；
- 处理流式卸载中途。

---

## 9. QA 验收

每个事件至少过一遍：

- [ ] 正常路径：触发 → 看到 → 交互 → 结果 → 清理；
- [ ] 每个选择分支都走一遍；
- [ ] 不交互/离开/超时；
- [ ] 目标死亡/玩家死亡/被通缉；
- [ ] 骑马/步行/高速经过；
- [ ] 读档后不重复刷、不卡状态；
- [ ] 同区域多事件竞争；
- [ ] 缺语音/缺动画的降级路径；
- [ ] 字幕/语音/说话人一致；
- [ ] 结果记账（荣誉/奖励/关系）正确；
- [ ] 清理后无残留 prompt/blip/actor。

---

## 10. 目录与索引

```text
docs/任务与剧情/玩法还原说明/
  README.md                 ← 本文件
  _模板.md                  ← 单事件模板
  001_野兽袭击.md
  …
  116_荒野绞刑.md
  索引.csv                  ← 编号/名称/类型/文档/图/对白/视频/状态
```

索引列建议：

| 列 | 说明 |
|---|---|
| `no` | 001–116 |
| `cn` / `en` | 中文名/英文名 |
| `type` | 动物/城镇/犯罪/救援/… |
| `beat` | `beat_*.c` |
| `doc` | 文档路径 |
| `graph` | 多状态机 JSON 路径 |
| `graph_status` | `curated` / `auto` / `canonical` |
| `dialogue_zh` | 有中文的调用点数 |
| `video` | B 站分P（若有） |
| `status` | `自动草案` / `人工补充` / `待核` |

生成器：`tools/rdr2_event_gameplay_docs.py`（读 curated JSON + `speech_by_beat.json` + dossier，批量生成/更新）。改模板后重跑即可；**不要手改生成物**，要改就改生成器或加人工 overlay。

---

## 11. RDR2 概念 → 其他引擎概念

| RDR2 | 其他引擎建议 |
|---|---|
| `beat_*.c` | 一个事件定义 + 一个事件控制器 |
| `iLocal_*` 状态变量 | `EventInstance.state`（枚举/字符串） |
| `switch (iLocal_*)` | 状态机/行为树 |
| `HAS_ANIM_EVENT_FIRED` | 动画通知/事件回调 |
| lock-on prompt | 交互提示系统（POS/NEG 槽） |
| anim scene `PBL_*` | Timeline/Sequencer/动画轨道 |
| speech name | 语音行 ID |
| yldb key | 字幕键（本地化表） |
| honor / world state | 独立记账/世界状态服务 |
| blip | 地图标记 |

---

## 12. 已知边界（先看再开工）

1. **触发器大多未知**：beat 脚本不含刷点/概率/时间窗；单事件文档的 `trigger` 大量 `待核`。
2. **对白覆盖不全**：`speech_by_beat.json` 只有 3,525 条中文；很多通用 bark 在 ped 语音库里，没进事件表。
3. **状态机有自动草案**：`curated` 也有 `自动草案` 标题；`case` 数字≠玩家阶段，实现前复核 forks/nodes。
4. **视频只是旁证**：OCR 只能标 `视频`，不能当源码条件；视频没拍到的分支不代表不存在。
5. **不要用本套文档当“已验收”**：`自动草案` 只适合做实现底稿，交付前要按源码/QA 逐条过。

## 13. 当前批次状态（2026-12-03）

- **116 份事件文档已生成**：92 份 `自动草案` + 24 份 `人工补充`（001 野兽袭击、002 野兽撕咬、009 诡雷陷阱、019 清理尸体的人、021 后巷伏击、024 抛尸现场、027 残疾乞丐、030 营地醉汉、032 吹牛决斗者、033 决斗胜者、045 草药师营地、059 失踪的朋友、060 迷路的人、064 奥德里斯科帮遭遇、068 屋内伏击、071 扒手、078 囚车、080 集会、091 炫耀枪法、096 受困的骑手、102 城镇对峙、105 城镇寡妇、108 受困的女人、110 诡异人声）。
- 图：114 份来自 `export/story/curated/`，2 份来自 canonical（025/050）；**116/116 都有状态机 JSON**。
- 对白：合计 3,525 条有中文 / 5,604 个调用点；**10 个事件 0 中文台词**：`013,040,042,045,071,088,089,099,115,116`。
- 对白来源：逐条实证 348（9.9%）/ 映射直出 1,118（31.7%）/ **ASR 补匹配 2,059（58.4%）**；ASR 行必须按 §6.2.1 复核，不能当定稿。
- 视频：98/116 有 B 站分P；**18 个事件视频未覆盖**：`006,012,022,032,034,040,043,045,062,064,068,084,096,099,102,110,112,115`。
- **全量映射审计**：144 个分P 已逐页过；40 页 `OK-OCR`、87 页 `OK-SOURCE`、17 页 `UNKNOWN`；见 [映射审计_20261203.md](映射审计_20261203.md)。
- 下一批人工优先建议：`050, 023, 025, 103, 077`（玩法/台词最多、用户最常查）；001/002/009/019/021/024/027/030/032/033/045/059/060/064/068/071/078/080/091/096/102/105/108/110 已完成人工补充。再补 10 个 0 台词事件的通用 bark。
- 索引：[`索引.csv`](索引.csv)；模板：[`_模板.md`](_模板.md)。

---

> 维护：新增/修改事件文档请改 `tools/rdr2_event_gameplay_docs.py` 的模板或 `_manual/` overlay，不要直接改 116 份生成物。
> 证据缺口写进单事件文档的「未决项」，不要用“大概”“应该”填空。