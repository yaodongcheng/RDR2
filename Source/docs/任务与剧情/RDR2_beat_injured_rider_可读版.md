# 截肢男（Injured Rider）：可读版状态机与伪代码

> 这是 `beat_injured_rider` 的“去掉反编译噪音”版本。
> 原脚本里的 `func_33(&uLocal_912)`、`iLocal_886` 这种名字，在下面统一换成语义名。
> 图中每个节点、每条边都对应源码里的一个 `case` / 一个 `if`。
>
> 配套：
> - 节点-边图：`_scratch/beat_graph/injured_rider_inner.png`
> - 原脚本：`raw/script_full/1491.50/beat_injured_rider.c`
> - 通用分析：`docs/任务与剧情/RDR2_beat系统与状态机.md`

---

## 0. 先认名字：源码 → 可读名

| 源码里的写法 | 可读名 | 含义 |
|---|---|---|
| `iLocal_887` | `outer_phase` | 外层生命周期：0 初始化 / 1 启动 / 3 生成 / 4 运行 |
| `iLocal_886` | `state` | 内层状态：17 个 case |
| `iLocal_654` | `milestones` | 一次性里程碑位（喊过话、场景开始、每段对白、医生坐下、荣誉给过……） |
| `iLocal_310` | `armed_variant` | 0 = 普通；1 = 武装版（手枪/金表/诱饵） |
| `iLocal_659` | `aux_state` | 辅助子机：马/医生异常时写 `state` |
| `uLocal_860[0]` | `rider` | 受伤的骑手 |
| `uLocal_860[1]` | `horse` | 他的马 |
| `sLocal_740.f_101` | `doctor` | 诊所医生 |
| `sLocal_126.f_0` | `surgery_scene` | 诊所 anim scene |
| `Global_35` | `player` | 玩家 |
| `uLocal_912` | `chair_timer` | “到椅子边”计时器 |
| `uLocal_963` | `transport_timer` | 送医途中的计时器 |
| `uLocal_966` | `drop_timer` | “放下”动作计时器 |
| `uLocal_927` | `aftercare_timer` | 善后阶段的计时器 |
| `uLocal_942` | `loot_timer` | 搜刮后的收尾计时器 |
| `func_33(&t)` | `elapsed(t)` | 计时器走了几秒 |
| `func_168(&t)` | `is_running(t)` | 计时器是否在跑 |
| `func_36(&t, 0)` | `restart(t)` | 重置并启动计时器 |
| `func_173(&t)` | `stop(t)` | 停掉计时器 |
| `func_22(x, 0, 1)` | `can_act(x)` | 存在、没死、没重伤、没被绑 |
| `func_205(player, x)` | `is_carrying(player, x)` | 玩家正扛着 x |
| `func_199(-7, 1, 0, 0)` | `player_within(7)` | 玩家进入交互距离 |
| `func_200(x, TASK)` | `has_task(x, TASK)` | ped 正在跑某个任务 |
| `func_186(x, coord, 1)` | `dist(x, coord)` | 到某点的距离 |
| `func_26(a, b, 1, 1)` | `dist(a, b)` | 两个实体距离 |
| `func_249(rider)` | `fully_looted(rider)` | 身上能搜的都搜完了 |
| `func_240()` | `doctor_interrupted()` | 医生被打断/不在场景里 |
| `func_179()` | `player_in_surgery_scene()` | 玩家正在手术 anim scene 里 |
| `func_231(...)` | `prompt_pressed("set_down")` | 玩家按了“放下” |
| `func_235(...)` | `dropoff_anim_done()` | dropoff 动画就绪/完成 |

> 记住这三个就够读全文：
> **`elapsed(timer)` 是秒数；`milestones & bit` 是“这件事发生过没有”；`can_act(x)` 是“这个人还能互动吗”。**

### 0.1 一个例子：同一段代码的前后

源码：

```c
if (((func_33(&uLocal_912) > 10.0f && func_21(iLocal_654, (1 << 11))) &&
     func_21(iLocal_654, (1 << 12))) && func_199(-6.0f, 1, 0, 0))
{
    func_31(uLocal_860[0], Global_35, func_30("RIDER_DIES"), ...);
    func_24(2, 0, 0, "RE_HONOR_REFUSED_HELP", ...);
    iLocal_886 = 8;
}
```

可读版：

```text
if elapsed(chair_timer) > 10
   and milestones.chair_beat_1
   and milestones.chair_beat_2
   and player_within(6):
    rider.say("RIDER_DIES")
    give_honor("RE_HONOR_REFUSED_HELP", -1)
    state = DEAD_ON_CHAIR
```

区别只有三件事：**计时器有名字、位域有名字、状态有名字。**

---

## 1. 外层：只做生命周期，不碰玩法

```text
on_start:
    outer_phase = INIT
    force_cleanup = HAS_FORCE_CLEANUP_OCCURRED(523)

    while true:
        switch outer_phase:

        case INIT:
            load models / anims / audio
            reserve ambient ped
            outer_phase = LAUNCH

        case LAUNCH:
            spawn_point = pick_one_of_38_road_points()
            variant     = choose_variant()        # 0..12
            armed_variant = choose_armed_variant() # 首次 0/2 变体才为 1
            if launch_failed: cleanup()
            outer_phase = SPAWN

        case SPAWN:
            spawn rider, horse, props
            dress_wounds(variant)
            put_rider_on_horse()
            outer_phase = RUN

        case RUN:
            # 1) 运行时 tick：每 4 帧检查一次“还该不该活”
            if not runtime_tick_ok():
                cleanup()

            # 2) 内层状态机：玩家看到的流程
            if encounter_tick():
                cleanup()

            # 3) 硬中止：死亡/被捕/火车/leash/所有 ped 死
            if abort_check():
                cleanup()

        wait(1 frame)
```

### `runtime_tick_ok()`：玩家跑远/扛着别人时自动脱钩

```text
every 4th frame:
    if dist(player, event_spawn) > 70 or 150 m:
        return false
    if player.is_carrying_another_body():
        return false
    return true
```

### `abort_check()`：最后一道保险

```text
if player.is_dead or player.is_arrested or force_cleanup:
    return true
if player.is_on_train():
    return true
if all_event_peds_are_dead():
    return true
if dist(player, event_spawn) > leash:   # 本事件 70/125/215/250/300 m
    return true
return false
```

`cleanup()` 只做四件事：删 blip、释放 ped、复位世界状态、结束线程。
**没有失败动画，也没有重试。**

---

## 2. 内层：17 个状态，一张节点-边图

![截肢男内层状态机](../../_scratch/beat_graph/injured_rider_inner.png)

> 图片在 `_scratch/beat_graph/`（不进 git）；下面附一份可渲染的 Mermaid 源，
> 拷到支持 Mermaid 的编辑器/GitHub 里就能重新出图。

<details>
<summary>Mermaid 源（点开）</summary>

```mermaid
flowchart TD
    S0["S0 待机"] -->|初始化| S1["S1 玩家接近"]
    S1 -->|进入 7m 可交互| S3["S3 到身边"]
    S3 -->|活人变体| S11["S11 摔下/可扛"]
    S3 -.->|已死变体| S19["S19 善后"]
    S11 -->|普通变体| S18["S18 放在地上"]
    S11 -->|武装变体| S12["S12 扛起"]
    S12 -->|搬运动画开始| S13["S13 送医途中"]
    S13 -->|到诊所| S14["S14 到诊所"]
    S13 -->|死/超45m| S18
    S14 -->|医生 idle| S15["S15 放椅子"]
    S15 -->|按放下| S9["S9 放下"]
    S15 -->|10s 超时| S8["S8 死在椅子"]
    S9 -->|dropoff 完成| S16["S16 手术中"]
    S16 -->|手术相位 > 0.975| S17["S17 手术退出"]
    S17 -->|exit 播完| S19
    S8 -->|2s| S19
    S18 -->|2s| S19
    S4["S4 医生被打断"] -->|中断确认| S5["S5 医生着火/敌对"]
    S4 -->|医生离场| S6["S6 医生逃跑"]
    S5 -->|着火| S19
    S6 -->|逃跑| S19
    AUX["辅助子机 iLocal_659"] -.->|医生异常| S4
    AUX -.->|马异常| S11
    S19 -->|5s/50m| END["END 清理线程"]
```

</details>

> 图里实线 = 主流程/收尾，虚线 = 辅助子机 `aux_state` 写入；
> 边上文字是源码里的判定条件，不是“动画第几段”。

### 2.1 边表（和上图一一对应）

| # | 边 | 条件（可读） | 源码依据 |
|---|---|---|---|
| 1 | 0 → 1 | 初始化完成 | 无条件 |
| 2 | 1 → 3 | 玩家进入 ~16 m 且可交互 | `func_186(...) < 16` + `func_198(...)` |
| 3 | 3 → 11 | 活人变体 | outfit hash ≠ `-187303136` |
| 4 | 3 → 19 | 已是尸体变体 | outfit hash = `-187303136` |
| 5 | 11 → 18 | 普通变体，摔下/放下 | `armed_variant == 0` + ragdoll/off horse |
| 6 | 11 → 12 | 武装变体，重新可扛 | `armed_variant == 1` + `TASK_CARRIABLE` |
| 7 | 12 → 13 | 搬运动画相位 > 0.1 | `func_203(&uLocal_303, 0.1)` |
| 8 | 13 → 14 | 到诊所且医生就绪 | `func_205(player, rider)` + 医生条件 |
| 9 | 13 → 18 | 骑手死亡或距离 > 45 m | `!can_act(rider)` / `func_214(...) > 45` |
| 10 | 14 → 15 | 医生进入等待 idle | `waiting_idle_doc` / anim event |
| 11 | 15 → 9 | 玩家按“放下” | `prompt_pressed("set_down")` |
| 12 | 15 → 8 | 10 秒没放椅子 | `elapsed(chair_timer) > 10` |
| 13 | 9 → 16 | dropoff 动画就绪/完成 | `func_235(...)` / ragdoll |
| 14 | 16 → 17 | 手术相位 > 0.975 | `GET_ANIM_SCENE_PHASE > 0.975` |
| 15 | 17 → 19 | surgery_exit 播完 | `PBL` 加载 |
| 16 | 8 → 19 | DEAD 列表播完 + 2 秒 | `elapsed > 2` |
| 17 | 18 → 19 | 放下 2 秒 | `elapsed > 2` |
| 18 | 4 → 5 | 中断确认 | `doctor_interrupted()` |
| 19 | 4 → 6 | 医生离场/有场景任务 | `has_task(doctor, USE_SCENARIO)` |
| 20 | 5 → 19 | 着火/敌对处理完 | `IS_ENTITY_ON_FIRE` 等 |
| 21 | 6 → 19 | 医生逃跑 | 无条件 |
| 22 | aux → 4 | 医生被瞄准/攻击/ragdoll/着火 | `aux_state` case 1/2 |
| 23 | aux → 11 | 马被攻击/骑手摔下 | `aux_state` case 0 |
| 24 | 19 → END | 5 s / 50 m / 骑手不存在 | `return true` → `func_8` |

> **别把 S18 看成医生分支**：S18 是“普通变体不能扛”的落点（`armed_variant == 0`），
> 和医生无关；“医生被瞄准/攻击”那条是辅助子机的虚线，只进 **S4**。
> 上一版图里这条虚线标签压到了 S18 节点上，看起来像 S18 的说明，已修正。

### 2.2 为什么 4/5/6 是“另一个子机”写进来的

`state = 4` 不在 `case 1` 里，而是在外层的 `aux_state`（`iLocal_659`）里：

```text
aux_state case 0:   # 骑手上马前
    if horse_takes_damage_from(player):
        state = 11          # 马被惊，骑手摔下

aux_state case 1:   # 玩家在附近
    if doctor_is_aimed_at_or_damaged_by(player):
        state = 4           # 医生被打断

aux_state case 2:   # 诊所里
    if doctor.is_ragdoll or doctor.is_on_fire or rider.is_on_fire:
        state = 4
```

所以 `state` 这个整数有**两个写入者**：
- 主状态机 `encounter_tick()` 写正常流程；
- 辅助子机 `aux_state` 写“马/医生异常”。

这不是 bug，而是刻意的：**异常可以从任何阶段发生，不必让主状态机的每个 case 都重复检查医生。**

---

## 3. 内层伪代码（逐状态）

```text
enum State {
    IDLE, APPROACH, REACHED,
    FALLEN, CARRIED, TRANSPORT,
    AT_CLINIC, CHAIR, DROPOFF,
    SURGERY, SURGERY_EXIT,
    DEAD_ON_CHAIR, DROPPED,
    DOCTOR_INTERRUPTED, DOCTOR_HOSTILE, DOCTOR_FLEE,
    AFTERCARE
}
```

### S0 IDLE — 播地面动画

```text
case IDLE:
    play_ground_anim()
    state = APPROACH
```

### S1 APPROACH — 玩家靠近

```text
case APPROACH:
    if dist(rider, player) < 25 and not milestones.shouted:
        rider.say("CRY_OUT")
        milestones.shouted = true

    if dist(rider, player) < 16
       and can_act(horse)
       and not horse.is_in_water
       and can_start_interaction():
        state = REACHED
```

### S3 REACHED — 到身边，判定死/活

```text
case REACHED:
    if player_within(7):
        if not milestones.shouted:
            rider.say("CRY_OUT")
            milestones.shouted = true
        if armed_variant == 0:
            outcome.resolved = true       # 普通版：到身边就算“事件可收尾”

    if rider.outfit_hash != DEAD_BODY_OUTFIT:
        state = FALLEN
    else:
        state = AFTERCARE             # 来晚了，直接搜刮/收尾
```

### S11 FALLEN — 摔下 / 可扛

```text
case FALLEN:
    if rider.ragdoll
       or rider.knocked_off_horse
       or not rider.is_on_mount and not rider.has_script_task():

        rider.clear_secondary_task()
        rider.set_config_flag(DontInfluenceWantedLevel)

        if armed_variant == 0:
            state = DROPPED          # 普通版：放下，走收尾
        else:
            rider.task_carriable(INJURED_CARRIABLE_HUMAN)
            add_friendly_blip(rider, "Stranger")
            state = CARRIED
```

### S12 CARRIED — 扛起，等搬运动画

```text
case CARRIED:
    if pickup_scene.phase > 0.1:
        state = TRANSPORT
```

### S13 TRANSPORT — 送医途中

```text
case TRANSPORT:
    # 玩家离骑手太远 / 骑手死了 → 放下
    if not can_act(rider) or dist(rider, player) > 45:
        state = DROPPED

    # 玩家到诊所，医生就绪 → 进诊所
    if player_is_carrying(rider)
       and player_at_doctor
       and doctor_ready():
        state = AT_CLINIC

    # 途中每隔一段时间提示“别走”
    if dist(rider, player) > 7 and milestones.doctor_objective_shown:
        rider.say("DONT_LEAVE")
```

### S14 AT_CLINIC — 等医生空闲

```text
case AT_CLINIC:
    if player_is_carrying(rider)
       and doctor_is_idle():
        state = CHAIR
```

### S15 CHAIR — 放椅子（关键超时）

```text
case CHAIR:
    # 6 秒后：医生开始指挥，切第一段“放椅子”PBL，并显示目标
    if elapsed(chair_timer) > 6
       and not milestones.chair_beat_1
       and doctor_is_idle()
       and player_within(6):
        play_chair_beat(1)                 # PBL_SURGERY_IDLE_VAR_01
        show_objective("RE_IR_OBJ_CHAIR")
        milestones.chair_beat_1 = true

    # 之后还有两段对白/动画节拍（PBL 5/6），每段一个里程碑
    if milestones.chair_beat_1 and not milestones.chair_beat_2:
        play_chair_beat(2)
        milestones.chair_beat_2 = true

    # 10 秒还没放好 → 人死了 + 袖手旁观
    if elapsed(chair_timer) > 10
       and milestones.chair_beat_1
       and milestones.chair_beat_2
       and doctor_is_idle()
       and player_within(6):
        rider.say("RIDER_DIES")
        give_honor("RE_HONOR_REFUSED_HELP", -1)
        state = DEAD_ON_CHAIR

    # 玩家按“放下”
    if prompt_pressed("set_down"):
        state = DROPOFF
```

### S9 DROPOFF — 放到椅子上

```text
case DROPOFF:
    if dropoff_anim_done() or rider.ragdoll:
        milestones.dropoff_done = true
        state = SURGERY
```

### S16 SURGERY — 手术中

```text
case SURGERY:
    # 8 种 breakout 由 anim scene 的 anim event 驱动；
    # 脚本只负责切 PBL、显隐道具、给对白。
    if surgery_scene.phase > 0.975:
        state = SURGERY_EXIT
```

### S17 SURGERY_EXIT — 手术退出

```text
case SURGERY_EXIT:
    if pbl_loaded("PBL_SURGERY_EXIT"):
        state = AFTERCARE
        # 注意：荣誉不是在这里给的。真正给“助人为乐”的是
        # 后面玩家道谢的 anim event（1519825423）。
```

### S8 DEAD_ON_CHAIR — 死在椅子上

```text
case DEAD_ON_CHAIR:
    if elapsed(dead_timer) > 2
       and not any_speech_playing()
       and pbl_loaded("PBL_BRKOUT_DEAD"):
        rider.place_carried_entity_at_coords(player)
        outcome.resolved = true
        state = AFTERCARE
```

### S18 DROPPED — 放在地上

```text
case DROPPED:
    if elapsed(drop_timer) < 2:
        rider.place_carried_entity_at_coords(player)
    else:
        outcome.resolved = true
        state = AFTERCARE
```

### S4 DOCTOR_INTERRUPTED — 医生被打断

```text
case DOCTOR_INTERRUPTED:
    if doctor_interrupted():
        if stool_exists: delete(stool)
        state = DOCTOR_HOSTILE
    elif has_task(doctor, USE_SCENARIO_POINT):
        doctor.should_flee()
        state = DOCTOR_FLEE
    else:
        state = DOCTOR_FLEE
```

### S5 DOCTOR_HOSTILE — 医生着火/敌对

```text
case DOCTOR_HOSTILE:
    if rider.is_on_fire:
        remove_from_scene(rider)
        doctor.set_ragdoll()
    if doctor.is_on_fire:
        remove_from_scene(stool)
        remove_from_scene(doctor)
        remove_from_scene(rag)
        doctor.set_ragdoll()
        state = AFTERCARE
    else:
        outcome.resolved = true
        if doctor.can_act():
            doctor.say("AGGRO")
            doctor.flee_from(player)
        state = AFTERCARE
```

### S6 DOCTOR_FLEE — 医生逃跑

```text
case DOCTOR_FLEE:
    if doctor.can_act():
        doctor.say("AGGRO")
        doctor.flee_from(player)
    remove_from_scene(rag)
    state = AFTERCARE
```

### S19 AFTERCARE — 善后

```text
case AFTERCARE:
    # 搜刮完成？
    if fully_looted(rider):
        if milestones.variant_3_or_10:
            mark_beat_completed(beat_id, 3)
        outcome.resolved = true
        restart(loot_timer)

    # 5 秒后：附近 / 非武装 → 收尾；否则等玩家走远
    if elapsed(loot_timer) > 5:
        if player_near_or_not_armed:
            cleanup()
        elif dist(player, event_spawn) > 50:
            cleanup()

    # 骑手不存在 / 玩家离太远 → 收尾
    if not exists(rider) or dist(player, rider) > 50:
        cleanup()
```

---

## 4. 玩家乱来，脚本到底怎么接（可读版）

| 玩家动作 | 脚本看到的“世界信号” | 走哪条边 | 结果 |
|---|---|---|---|
| 不救，先搜刮 | `fully_looted(rider)` | S19 内部 | 收尾；可能掉 Loot Innocent |
| 喂鳄鱼 / 被野兽咬死 | `can_act(rider) == false` | S13→S18 / S19 | 走“人死了” |
| 提前杀医生 | `doctor_interrupted()` | S4→S5/S6 | 手术中断 |
| 手术中打医生 | `doctor` 受伤/ragdoll | aux→S4 | 手术中断 |
| 烧医生/烧病人 | `is_on_fire` | S5 | 移除场景实体→S19 |
| 把人扔地上/水里 | `is_carrying == false` / ragdoll | S11→S18 / S13→S18 | 放下/收尾 |
| 骑马摔了 | `KILL_PED` / ragdoll | S11 | 摔下 |
| 带到很远 | `dist > leash` | `abort_check` | 事件蒸发 |
| 上火车 | `is_on_train` | `abort_check` | 收尾 |
| 扛着别的尸体 | `is_carrying_another_body` | `runtime_tick_ok` | 收尾 |
| 死亡/被捕/接任务 | `HAS_FORCE_CLEANUP_OCCURRED` | 外层 | 收尾 |

**没有“鳄鱼分支”。** 鳄鱼只是让 `can_act(rider)` 变成 false 的一种原因。

---

## 5. 事件最终只维护什么

```text
EventRuntime {
    state          : 17 个枚举值
    milestones     : 位域（喊话/场景/对白/医生坐下/荣誉/搜刮）
    outcome        : None / Resolved / Refused / Killed / Looted / Aborted
    armed_variant  : 0 / 1
    handles        : rider, horse, doctor, surgery_scene
    timers         : chair / transport / drop / aftercare / loot
}
```

持久化只存四样：

```text
BeatRecord {
    seen_count
    last_outcome
    world_flags      # saved_injured_rider ...
    cooldown_until
}
```

**不存**：血量、ragdoll、手上拿什么、马在哪、通缉度、战利品、医生是否在场景里。
这些每帧问引擎。

---

## 6. 这套写法最值得抄的 7 条

1. **外层只做生命周期**：init → launch → spawn → run，4 个阶段，不把玩法塞进去。
2. **内层状态是“世界判定”，不是“动画段落”**：每个 case 只问“现在什么是真的”。
3. **允许第二个写入者**：`aux_state` 专门写“医生/马异常”，主状态机不用每个 case 都查医生。
4. **每个状态都有死亡/搜刮/离开/强清四条出口**：所以玩家怎么乱来都能收尾。
5. **关键交互用超时，不用失败动画**：放椅子 10 秒 → 人死 + 袖手旁观。
6. **演出放到 anim scene**：8 种手术意外由 PBL + anim event 驱动，脚本只切列表。
7. **持久化只存“世界记得的东西”**：见过几次、上次结果、世界旗标、冷却。

---

## 7. 一页纸版本

```text
玩家靠近 → 喊话 → 到身边
    ├─ 已经是尸体 → 直接搜刮/收尾
    └─ 活人 → 摔下/可扛
            ├─ 普通版 → 放下 → 收尾
            └─ 武装版 → 扛起 → 送医
                        ├─ 半路死/超距 → 放下 → 收尾
                        └─ 到诊所 → 放椅子
                                ├─ 10 秒没放 → 死 + 袖手旁观
                                ├─ 按放下 → dropoff → 手术
                                │           ├─ 完成 → 截肢 → 助人为乐
                                │           └─ 医生被打断/着火/逃跑 → 中断
                                └─ 医生异常 → 中断
```

这张“一页纸”就是内层状态机的骨架；图只是把它画成了节点和边。
