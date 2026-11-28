# RDR2 的 beat（环境随机事件）是怎么写的：状态机、玩家自由度、可移植架构

> 写于 2026-11-26。主案例 = `beat_injured_rider`（“受伤的骑手/截肢男”），
> 外加 `raw/script_full/1491.50/beat_*.c` 全量 116 个事件的横向统计。
>
> 配套产物：
> - **可读版**（变量对照表 + 逐状态伪代码 + 节点-边图）：[`RDR2_beat_injured_rider_可读版.md`](RDR2_beat_injured_rider_可读版.md)
> - 全量骨架目录：[`export/story/beats_ambient.md`](../../export/story/beats_ambient.md)
> - 结构化数据：[`export/story/beats_ambient.json`](../../export/story/beats_ambient.json)
> - 解析器：[`tools/parse_beats.py`](../../tools/parse_beats.py)
>
> 说明：脚本是反编译产物，函数名是 `func_N` 这种通用名，变量语义靠调用点推断；
> 本文把“能确证的”和“看起来像”的分开写。

---

## 0. 一句话结论

RDR2 的 beat **不是一个按剧本逐句演出的任务**，而是：

> **一个很短的事件控制器（外层生命周期 + 内层阶段机）**
> **＋ 一整套“观察引擎信号”的判定器**
> **＋ 可选的动画场景（anim scene）**
> **＋ 一条很小的持久化记录**

玩家能“乱来”，不是因为脚本为每种乱来写了分支，而是因为脚本**不接管世界**：
它把“人死了 / 被搜刮了 / 被扛起来了 / 医生被打断了 / 玩家跑远了”当成**通用信号**，
每个信号都有对应的收尾路径。自由度来自**世界模拟**，事件只负责**分类和收尾**。

---

## 1. beat 与 rcm 的区别

| | `rcm_*` 任务 | `beat_*` 环境事件 |
|---|---|---|
| 入口 | 任务调度器、任务标记 | beat 调度器，玩家路过时选点启动 |
| 结构 | 多阶段任务，有 UI 目标、失败/重试 | 短事件，通常 1~3 分钟，失败就收尾 |
| 状态 | 任务状态机 + 检查点 | 外层 4 阶段 + 内层十几阶段 |
| 复用 | 每个任务独立脚本 | 大量共享“运行时骨架”（见 §3） |
| 例子 | 陌生人、赏金、物品请求 | 受伤骑手、公开绞刑、熊夹、马车抢劫 |

`beat_*` 脚本一共有 **119 个 `.c`**，其中 3 个是工具脚本（`beat_author` / `beat_diagnostics` /
`beat_layout_editor`），真正的环境事件是 **116 个**。总行数 **3,040,548** 行。

---

## 2. 主案例：`beat_injured_rider`

文件：[`raw/script_full/1491.50/beat_injured_rider.c`](../../raw/script_full/1491.50/beat_injured_rider.c)（28,862 行）

### 2.1 启动器：先选点，再选变体

脚本入口是 `void __SCRIPT()`（[L352](../../raw/script_full/1491.50/beat_injured_rider.c#L352)）。
它拿到的 `vScriptParam_0` 是 beat 调度器传进来的**位置/区域参数**，不是固定坐标。

```c
sLocal_309 = "SCRIPT_RE@INJURED_RIDER";   // clip set
sLocal_618 = "Injured Rider";             // 显示名
```

启动阶段做三件事：

1. **选点**：`func_92` 从 38 个预设路边点里拿一个（`func_12` 的 0~37），
   检查周围有没有人/车，必要时 `CLEAR_AREA`、`PERSISTENCE_REMOVE_ALL_ENTITIES_IN_AREA`；
2. **选变体**：`func_15()` 返回变体号 0~12，决定“枪伤 / 野兽咬伤 / 已死·箭伤 / 衣服 / 战利品”；
3. **决定武装版**：`func_79`（[L4653](../../raw/script_full/1491.50/beat_injured_rider.c#L4653)）：
   变体 0/2 且之前没在 0/2 状态完成过 → `iLocal_310 = 1`（带手枪、金怀表、掠食者诱饵）；
   否则 `iLocal_310 = 0`（普通）。

所以“同一个事件”在数据上是 **38 个点 × 十几套出场 × 2 种武装状态** 的组合。

### 2.2 外层：只有 4 个阶段

外层变量是 `iLocal_887`（[L406](../../raw/script_full/1491.50/beat_injured_rider.c#L406)），
`while (true)` 里一个大 `switch`：

| 外层 | 做什么 | 出口 |
|---|---|---|
| 0 | `func_10`：请求模型/动画/音频，预留 ambient ped | → 1 |
| 1 | `func_11`：找点、清场、`func_12/14` 置 spawn、`func_15` 置变体 | → 3；`f_160` 启动失败 → 清理 |
| 3 | `func_17/18/19`：生成 ped/马/道具，套衣服、加伤、放马上 | → 4 |
| 4 | 主循环：`func_20` 运行时 tick、`func_42` 内层、`func_43` 中止判定 | 任一返回 true → `func_8()` 清理 |

外层只回答一个问题：**资源准备好了没有、玩家还在不在附近、事件该不该活**。
它不关心“玩家现在在搜刮还是在扛人”。

### 2.3 外层还有两道“保险”

**(a) 运行时 tick `func_20`**（[L1477](../../raw/script_full/1491.50/beat_injured_rider.c#L1477)）

它把检查分摊到 4 帧一轮（`f_1 = (f_1 % 4)`），其中：

- 每轮检查 `func_123`：玩家离事件点太远（70/150 m）→ 返回 false；
- 如果玩家**正扛着另一具尸体/被绑的人** → 返回 false；
- 返回 false → 外层直接 `func_8()` 收尾。

这是“玩家跑去干别的事”时的自动脱钩：不是失败动画，是**事件直接蒸发**。

**(b) 中止判定 `func_43`**（[L3514](../../raw/script_full/1491.50/beat_injured_rider.c#L3514)）

它检查的是更硬的全局条件：

- 玩家上了火车 → 收尾；
- 玩家死亡 / 被逮捕 / 强制 cleanup → 收尾；
- 所有事件 ped 都死了 → 收尾；
- 玩家离 spawn 超过 leash（70 / 125 / 215 / 250 / 300 m，按模式）→ 收尾。

外层最后两行是固定的：

```c
if (func_42()) { sLocal_423.f_50 = 1; func_8(); }
if (func_43(...)) { sLocal_423.f_50 = 1; func_8(); }
```

这就是“事件的生命周期”和“玩家的流程”解耦的地方。

### 2.4 内层：玩家看到的流程

内层变量是 `iLocal_886`（[L2331](../../raw/script_full/1491.50/beat_injured_rider.c#L2331)）。
它是一张 **17 个节点、24 条边的判定图**，不是“动画段落表”：

![截肢男内层状态机](../../_scratch/beat_graph/injured_rider_inner.png)

> 图里实线 = 主流程/收尾，虚线 = 辅助子机 `iLocal_659` 写入；
> 边上文字是源码里的判定条件。完整可读版（含逐状态伪代码、变量对照表）见
> [`RDR2_beat_injured_rider_可读版.md`](RDR2_beat_injured_rider_可读版.md)。

| 状态 | 一句话 | 主要入口 | 主要出口 |
|---|---|---|---|
| 0 | 待机，播地面/受伤动画 | 启动 | 1 |
| 1 | 玩家接近：25 m 喊话、16 m 判定 | 0 | 3 |
| 3 | 到身边，判定死/活 | 1 | 11（活人）/ 19（已死变体） |
| 11 | 摔下/可扛：ragdoll、被拽下马 | 3、辅助子机 | 18（普通）/ 12（武装） |
| 12 | 扛起，等搬运动画 | 11 | 13 |
| 13 | 送医途中：马背/扛着 | 12 | 14（到诊所）/ 18（死/超 45 m） |
| 14 | 到诊所，等医生空闲 | 13 | 15 |
| 15 | 放椅子：6 s 对白、10 s 超时 | 14 | 9（按放下）/ 8（超时死） |
| 9 | dropoff 动画 | 15 | 16 |
| 16 | 手术中，8 种 breakout | 9 | 17 |
| 17 | 手术退出，截肢完成 | 16 | 19 |
| 8 | 死在椅子上 | 15 | 19 |
| 18 | 放在地上 | 11、13 | 19 |
| 4 | 医生被打断 | 辅助子机 | 5 / 6 |
| 5 | 医生着火/敌对 | 4 | 19 |
| 6 | 医生逃跑 | 4 | 19 |
| 19 | 善后：5 s / 50 m 后收尾 | 3、5、6、8、17、18 | 结束 |

源码里的转移（和上图一一对应）：

```
0→1, 1→3, 3→11, 3→19
11→18, 11→12, 12→13
13→18, 13→14
14→15, 15→8, 15→9
9→16, 16→17, 17→19
8→19, 18→19
4→5, 4→6, 5→19, 6→19
辅助子机→4, 辅助子机→11
```

注意这个图**不是一棵树**：`13` 可以到 `18`（玩家把人在半路放下/摔了），
`15` 可以到 `8`（放椅子超时，人死了），`3` 可以到 `19`（来晚了他已经死了）。
每一个“意外”都只是一条**额外的边**，不是另一套剧本。

还有一个容易忽略的点：`4/5/6` 不是主状态机自己进的，而是外层 `iLocal_659` 这个
**辅助子机**在“医生被瞄准/攻击/ragdoll/着火”时写 `iLocal_886 = 4`。所以一个状态变量
可以有多个写入者，只要每个写入者的职责清楚。

### 2.5 内层的关键超时：放椅子 10 秒

`case 15` 里有一段很能说明设计思路。源码是：

```c
if (func_33(&uLocal_912) > 10.0f && ... )
{
    func_31(rider, player, "RIDER_DIES", ...);
    func_16(&iLocal_654, (1 << 15));
    ...
    func_24(2, 0, 0, "RE_HONOR_REFUSED_HELP", rider, ...);
    iLocal_886 = 8;
}
```

换成语义名就是：

```text
if elapsed(chair_timer) > 10
   and milestones.chair_beat_1
   and milestones.chair_beat_2
   and doctor_is_idle()
   and player_within(6):
    rider.say("RIDER_DIES")
    give_honor("RE_HONOR_REFUSED_HELP", -1)
    state = DEAD_ON_CHAIR
```

其中 `func_33(&uLocal_912)` = `elapsed(chair_timer)`，`uLocal_912` 就是“到椅子边”的计时器。
它不是在“演拒绝”，而是在**等一个玩家动作**（把人在椅子上放好）。
10 秒没等到 → 走“人死了 + 袖手旁观”这条边。
玩家的“犹豫/不救/走开”被统一成一个**超时判定**。

### 2.6 手术为什么能演出 8 种意外

手术不是脚本逐帧演，而是一个 **anim scene**（`script@beat@town@injuredRider@drOffice@dr_main`；
脚本里做 anim 判断时还能看到动画字典名 `script_re@injured_rider@dr_office`）。
脚本只做三件事：

1. `REQUEST/SET_ANIM_SCENE_PLAY_LIST` 切阶段；
2. `HAS_ANIM_EVENT_FIRED(ped, hash)` 监听动画事件；
3. 根据事件切对白、显隐道具、开关玩家控制、给荣誉。

正常阶段是：

```
PBL_DIA_01..06 → PBL_SURGERY_DROPOFF → PBL_SURGERY_IDLE_VAR_01/02
→ PBL_SURGERY_EXIT（截肢完成，S_ARMLEFT_AMPUTATED01X 显形）
```

“意外”阶段是 8 个 `PBL_BRKOUT_*`：

| PBL | 触发（动画事件 hash） | 含义 |
|---|---|---|
| `PBL_BRKOUT_STOOL` | `-1208465554` / `-803148548` | 挣扎踢凳 |
| `PBL_BRKOUT_SYRINGE_01` | `-1863112583` / `-671543776` | 打针 1 |
| `PBL_BRKOUT_SYRINGE_02` | `-2095018796` / `1304610528` | 打针 2 |
| `PBL_BRKOUT_PREPARE` | `6327608` / `1224482456` | 重新准备 |
| `PBL_BRKOUT_SAW` | `-916305648` / `2115864578` | 锯的过程 |
| `PBL_BRKOUT_BANDAGE` | `-1868438055` / `-1152544219` | 包扎 |
| `PBL_BRKOUT_HAND` | `433905139` / `-1144507304` | 断手/手臂掉落 |
| `PBL_BRKOUT_DEAD` | `2013857415` / `1442352109` | 死在台上 |

`func_240`（[L9879](../../raw/script_full/1491.50/beat_injured_rider.c#L9879)）就是“播放列表选择器”：
它监听这些 hash，把场景切到对应 PBL；如果医生着火，还会把医生 ragdoll、移出场景。

**这是一个很重要的分工**：
“手术会怎么出意外”是**动画团队在 anim scene 里排的**，
脚本只负责“听事件、切列表、收尾”。所以 8 种意外不需要 8 段脚本。

### 2.7 玩家乱来，脚本到底怎么接

这是你最关心的问题。RDR2 的做法可以总结成一张“信号 → 处理”表：

| 玩家动作 | 引擎信号 | 脚本怎么接 | 结果 |
|---|---|---|---|
| 不救，先搜刮 | `_IS_ENTITY_FULLY_LOOTED(ped)` | `func_249`；满足条件时把 beat 记成完成，否则只是 `f_44=1` 收尾 | 事件可收尾；可能掉“Loot Innocent”荣誉 |
| 喂鳄鱼 / 被野兽咬死 | `IS_ENTITY_DEAD(ped)` | 死亡判定（`case 3/8/18` 等） | 走“人死了”边 → 收尾 |
| 提前杀医生 | `IS_ENTITY_DEAD(doctor)` / 医生不在 anim scene | `func_240` 的 `iVar2==1` 分支 | 手术中断 → 病人死/收尾 |
| 手术中打医生 | `HAS_ENTITY_BEEN_DAMAGED_BY_ENTITY` / `IS_PED_RAGDOLL` | `case 4/5/6`：`AGGRO`、医生逃跑、移除 Stool/Rag、病人 ragdoll | 手术中断 |
| 烧医生/烧病人 | `IS_ENTITY_ON_FIRE` | `case 5`：移除场景实体、ragdoll、`f_44=1` | 直接收尾 |
| 把人扔地上/扔水里 | carriable state / `IS_PED_RAGDOLL` / `IS_PED_ON_MOUNT` | `case 11/18`：重新可扛或走“放下” | 继续/收尾 |
| 骑马摔了 | `HAS_ANIM_EVENT_FIRED("KILL_PED")` / ragdoll | `case 11` | 走“摔下”边 |
| 把人带到很远 | `GET_DISTANCE_BETWEEN_COORDS` | `func_43` leash | 事件直接收尾 |
| 玩家上火车 | `IS_PLAYER_RIDING_TRAIN` | `func_43` | 收尾 |
| 玩家扛着别的尸体 | `IS_PED_CARRYING_SOMETHING` | `func_20` | 收尾 |
| 玩家死亡/被捕/接任务 | `HAS_FORCE_CLEANUP_OCCURRED(523)` | `__SCRIPT` 开头 | 收尾 |
| 医生逃跑 | `TASK_FLEE_PED` / `IS_PED_RAGDOLL` | `case 6` | 收尾 |

关键点：**没有“鳄鱼分支”“水分支”“火车分支”这种代码**。
脚本只认 `DEAD / LOOTED / RAGDOLL / ON_FIRE / CARRIED / DISTANCE / FORCE_CLEANUP`
这几个**通用谓词**。鳄鱼只是“让 ped 变成 DEAD 的一种原因”，脚本不需要知道原因。

这就是“玩法自由度”的来源：
**世界负责模拟所有动词，事件负责把结果归类。**

### 2.8 事件最终只维护什么

`beat_injured_rider` 的运行时是一个 193 字段的结构 `sLocal_423`，但真正有语义的只有几类：

| 字段 | 作用 |
|---|---|
| `f_3` | beat id（30） |
| `f_44` | **已解决/可收尾**（死亡、搜刮完、手术完成、着火等都会置 1） |
| `f_45` | 通用收尾里的“不计成功”标志（本事件里主要被清零） |
| `f_46` | **医生被打断/敌对**（中断手术） |
| `f_50` | 终止线程 |
| `f_48` | 区域已激活 |
| `f_51` | spawn 点/朝向 |
| `f_161` | 由特定触发器启动 |
| `f_162` | 交互 prompt group |
| `iLocal_886/887` | 内层/外层状态号 |
| `iLocal_654` | **进度位域**（喊过话、场景开始、每段对白、死亡、医生坐下、荣誉给过……） |
| `iLocal_310` | 武装/普通变体 |
| `Global_1310750[30].f_1` | **跨事件的持久化位**（`func_281` 置位） |
| `Global_17504.f_2205` | 事件计数（首次武装版判定） |

它**不维护**：ped 的血量、ragdoll、手上拿什么、马在哪、通缉度、战利品、医生是否在场景里。
这些全是**实时查询**引擎，不复制到事件状态里。

这就是为什么 116 个 beat 能共用一套骨架：
**事件状态 = 阶段 + 少量里程碑位 + 一个结果枚举 + 一组句柄**。
剩下的都是世界的。

---

## 3. 116 个 beat 的横向统计（从目录里直接算）

| 指标 | 数值 |
|---|---:|
| 事件脚本 | 116 |
| 总行数 | 3,040,548 |
| 外层 switch case 数（中位） | 4 |
| 内层状态数（中位） | 10 |
| 有动画场景/动画字典（带 `@` 的资源） | 87% |
| 有 PBL 播放列表 | 53% |
| 有荣誉事件 | 97% |
| 有目标/提示 | 93% |
| 有显式 `状态 = N` 转移 | 90% |

**所有 116 个脚本都有**：外层 `while(true)+switch`、`HAS_FORCE_CLEANUP_OCCURRED(523)`、
`TERMINATE_THIS_THREAD`。这是模板，不是巧合。

类型分布（按文件名/语义粗分）：

```
crime 23 · rescue 22 · town 19 · encounter 15 · animal 6 · camp 6
chase 5 · execution 4 · ambush 4 · robbery 4 · duel 4 · attack 2 · transport 2
```

**8 条可复用的“RDR2 模板”**：

1. **外层 0/1/3/4**：初始化 → 启动/清场 → 生成/装配 → 主循环。
   （多数事件是这四个；少数如 `beat_bear_trap` 用 1/2/3，但骨架相同。）
2. **强制 cleanup 523**：玩家死亡/被捕/接任务时无条件收尾。
3. **`TERMINATE_THIS_THREAD`**：收尾只做“删线程”，不做复杂演出。
4. **运行时 tick 分帧**（`f_1 % 4`）：重检查分摊到多帧。
5. **leash**：本案例是 70/125/215/250/300 m 几档，按事件类型配。
6. **动画场景 + PBL + anim event**：演出与逻辑解耦。
7. **carriable 系统**：扛人/放马背/放下，不自己写搬运。
8. **全局 beat 记录**：`Global_1310750[beat]` 存位/状态，用来做“后续事件”。

---

## 4. 移植到自己的游戏：一套可落地的架构

下面这套不是“RDR2 原样”，而是把它的**分工**抽象出来。

### 4.1 四层

```
┌─────────────────────────────────────────┐
│ Director（全局）                         │
│ 选事件、选点、冷却、并发上限、预留 NPC    │
└───────────────┬─────────────────────────┘
                │ 启动 BeatRuntime(def, spawn, variant)
┌───────────────▼─────────────────────────┐
│ EventController（每个事件一个）           │
│ 外层 Phase：Init→Spawn→Intro→Run→Cleanup │
│ 只维护：phase / flags / outcome / handles│
└───────────────┬─────────────────────────┘
                │ 每帧 Tick
┌───────────────▼─────────────────────────┐
│ EncounterState（内层）                    │
│ 接近→搬运→送达→演出→结果                  │
│ 每个状态只做：检查退出条件、切下一个状态   │
└───────────────┬─────────────────────────┘
                │ 可选
┌───────────────▼─────────────────────────┐
│ Cinematic（动画场景/过场）                │
│ 可中断；中断时移除实体、ragdoll、回事件层  │
└─────────────────────────────────────────┘
```

### 4.2 数据：把“变化”放进定义，不放进代码

```yaml
id: injured_rider
type: rescue
weight: 1
cooldown_sec: 3600
spawn:
  points: [road_01, road_02, ...]   # 38 个点
  region: lemoyne
  clear_radius: 30
variants:
  - id: gunshot
    weight: 3
    ped: RE_INJUREDRIDER_MALES_01
    damage: bullet
    loot: [gold_tooth, predator_bait]
  - id: mauled
    weight: 3
    damage: animal
  - id: dead_arrow
    weight: 1
    damage: arrow
    dead_on_spawn: true
armed_variant:
  when: [first_time, variant_in: [gunshot, mauled]]
  loot: [gold_watch, predator_bait]
  weapon: pistol
prerequisites:
  world_flags: []
  not_seen: []
leash_m: 150
outcomes:
  helped:  { honor: +1, set_flags: [saved_injured_rider] }
  refused: { honor: -1 }
  killed:  { honor: -1 }
  looted:  { honor: -1 }
  aborted: {}
```

**原则**：所有“内容差异”（伤情、衣服、战利品、是否武装）都是数据；
代码只写“怎么根据伤情选动画/台词”。

### 4.3 运行时的最小状态

```csharp
enum BeatPhase { Init, Spawn, Intro, Run, Cleanup }

class BeatRuntime {
    BeatDef def;
    BeatPhase phase;
    int variant;
    ulong flags;          // 里程碑位
    Outcome outcome;      // None / Helped / Refused / Killed / Looted / Aborted
    Entity rider, horse, doctor;
    float leash;
}
```

- `phase` 只走 5 个值，不把“演出第 3 段”塞进外层。
- `flags` 只记“喊过话/场景开始/每段对白/医生坐下/荣誉给过”这种**一次性里程碑**。
- `outcome` 只有一个值，别用 5 个 bool 互相打架。

### 4.4 玩家自由度：写“判定器”，不写“动词分支”

给事件一个 `IEventObserver`，只暴露通用信号：

```csharp
interface IEventSignals {
    bool IsDead(Entity e);
    bool IsFullyLooted(Entity e);
    bool IsRagdoll(Entity e);
    bool IsOnFire(Entity e);
    bool IsCarried(Entity e);
    bool IsOnHorse(Entity e);
    bool IsCarryingOtherBody(Player p);
    float Distance(Player p, Entity e);
    bool HasBeenDamagedBy(Entity e, Player p);
    bool ForceCleanup();
}
```

每个状态只问这些问题：

```csharp
switch (inner) {
case Ground:
    if (signals.IsDead(rider)) { inner = Dead; break; }
    if (signals.IsFullyLooted(rider)) { outcome = Looted; inner = Cleanup; break; }
    if (playerNear) inner = Approach;
    break;
case Carry:
    if (signals.IsDead(rider)) { inner = Dropped; break; }
    if (signals.IsOnHorse(rider)) inner = Ride;
    break;
case Ride:
    if (signals.Distance(player, doctor) < 8) inner = Arrive;
    if (signals.Distance(player, spawn) > leash) { outcome = Aborted; inner = Cleanup; }
    break;
case Chair:
    if (placedInChair) inner = Surgery;
    else if (timer > 10s) { outcome = Refused; honor(-1); inner = Dead; }
    break;
case Surgery:
    if (signals.IsDead(doctor)) { inner = Interrupted; break; }
    if (signals.HasBeenDamagedBy(doctor, player) || signals.IsOnFire(doctor))
        { inner = Interrupted; break; }
    if (scene.IsPhase("DEAD")) { outcome = Refused; inner = Dead; break; }
    if (scene.IsPhase("EXIT")) { outcome = Helped; honor(+1); inner = Done; }
    break;
}
```

**没有 `if (playerFedToAlligator)`**。
鳄鱼咬死 → `IsDead` 为真 → 走 `Dead` 边。熊、火车、坠落、溺水都一样。

### 4.5 失败保护：每个状态必须能“无演出退出”

RDR2 的收尾函数 `func_8` 只做这些：

- 删 blip；
- 把 ped 设为 no longer needed；
- 复位世界状态/场景道具；
- `TERMINATE_THIS_THREAD()`。

没有“失败动画”，也没有“重试”。这对玩家是好事：**事件不粘人**。

移植时建议每条状态至少配 4 个出口：

1. **死亡**（ped 或医生）；
2. **被搜刮完**（`FullyLooted`）；
3. **玩家离开**（leash）；
4. **强制 cleanup**（死亡/被捕/切场景/接任务）。

再加两个可选的：

5. **超时**（关键交互点，比如放椅子 10 秒）；
6. **演出中断**（动画被打断/实体被移除）。

### 4.6 持久化：只存“世界记得的东西”

RDR2 用 `Global_1310750[beat].f_1` 的位 + 计数表。
移植时建议：

```csharp
class BeatRecord {
    int seenCount;
    Outcome lastOutcome;
    HashSet<string> worldFlags;   // saved_rider, killed_doctor...
    DateTime cooldownUntil;
}
```

- **不要存实体句柄**（跨存档会失效）；
- **不要存“当前在第 7 阶段”**（读档后重新 spawn 更稳）；
- 只存“下次生成时要用的东西”：见过几次、上次结果、世界旗标、冷却。

后续事件（比如绞刑）只查 `worldFlags.Contains("saved_injured_rider")`。
这和 RDR2 的 `func_55(30,3)==3` 是同一个思路。

### 4.7 测试矩阵：把“乱来”变成用例

对每个 beat，至少跑这张表：

| 状态 \ 动作 | 帮 | 搜刮 | 杀 | 离开 | 烧 | 喂动物 | 杀医生 |
|---|---|---|---|---|---|---|---|
| 地面 | 进入搬运 | 结束（Looted） | 结束（Killed） | Aborted | 结束（Killed） | 结束（Killed） | — |
| 搬运 | — | 结束（Looted） | 结束（Killed） | Aborted | 结束（Killed） | 结束（Killed） | — |
| 诊所 | 进入手术 | 结束（Looted） | 结束（Killed） | Aborted | 结束（Killed） | — | 中断 |
| 手术 | 完成（Helped） | 结束（Looted） | 结束（Killed） | Aborted | 中断 | — | 中断 |

再加 6 个“混沌测试”：

1. 救到一半存档/读档；
2. 救到一半接主线/被逮捕/死亡；
3. 把 NPC 扛到另一个事件点上；
4. 两个事件同时抢同一个 spawn 点；
5. 医生被别的 AI 打死（不是你）；
6. 玩家用载具/火车/船离开。

每个用例断言：**最终 outcome 唯一、事件线程结束、没有残留 blip/场景实体**。

---

## 5. 这套做法的“代价”和“边界”

### 代价

- **状态语义靠约定**：反编译后全是 `iLocal_886`，没有 `enum`。自己写时一定要用**命名枚举 + 转移表**，
  否则三个月后没人看得懂。
- **动画与逻辑强耦合**：PBL 名字、anim event hash 是硬编码的；动画一改，脚本要跟着改。
  移植时把“动画事件名”做成常量表/代码生成，别散落。
- **自由度不是无限的**：RDR2 能接住“喂鳄鱼”，是因为鳄鱼会让 ped 变 `DEAD`；
  如果某个动词不产生任何通用信号（比如“给 NPC 戴帽子”），事件就看不见。
  设计时要先定义**通用信号集**，再定义动词。

### 边界

- 本文的“全量解析”是**结构骨架**：116 个事件的外层/内层 switch、case、转移、模型/道具/PBL/目标/荣誉。
- **12 个事件**的状态写在共享结构体字段里（`sLocal_14.f_389` 这种），转移由 helper 函数改，
  行级解析器抓不到；目录里会显示“有状态、无转移”。
- `func_N` 的语义是推断的，不能保证每个都 100% 准确；关键结论都以主案例的源码为准。

---

## 6. 下一步（如果你要继续挖）

1. 用 `tools/parse_beats.py --only <name>` 单独看某个事件，再对照 `raw/script_full/.../<name>.c` 的行号；
2. 给目录加一个 HTML 查看器（按类型/状态数/API 过滤）；
3. 把 12 个“helper 驱动”的事件补成数据流解析（跟踪 `func_XX(&sLocal_14)` 里的 `uParam0->f_N` 写入）；
4. 选 3 个不同类型的 beat（`beat_bear_trap` / `beat_coach_robbery` / `beat_public_hanging`）做逐状态拆解，
   和本文的 injured rider 并排看，就能看出“同一套骨架怎么长出不同玩法”。
