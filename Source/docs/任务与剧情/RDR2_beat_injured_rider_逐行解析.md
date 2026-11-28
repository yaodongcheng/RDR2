# `beat_injured_rider`（截肢男）逐行解析 + 分类解析

| 项 | 值 |
|---|---|
| 源文件 | `大镖客2随机事件分析/01_原材料/01_游戏脚本/beat_injured_rider.c` |
| 规模 | **28,863 行**、**878 个本地函数**、全局区 **1–627 行** |
| 主驱动 | `func_42()`（**2,249–3,513**，1,265 行）；内部状态机 `switch (iLocal_886)`（**2,331–3,510**，1,180 行，**17 个外层状态**） |
| 版本口径 | RDR2 PC 1.0.1491.50 反编译文本；行号即本文件行号，`0x…` 为脚本里的哈希常量 |
| 逐行覆盖 | 状态机 1,180 行 + 每帧前导 52 行 = **1,232 行逐行注释**（附录 [beat_injured_rider_annotated.md](../../export/story/beat_injured_rider_annotated.md)）；其余 27,631 行按函数归类说明（§1） |
| 标注规则 | 注释只来自「原语 → 人话」的规则表和已读代码；**推断的地方都写"推断"**，没有编的注释 |

---

## 1. 文件骨架：28,863 行是怎么排的

| 区段 | 行号 | 内容 |
|---|---|---|
| 全局区 | 1–627 | `iLocal_*` / `uLocal_*` / `sLocal_*` 声明 + 结构体初始化（`sLocal_423` = `struct<193>` beat 主数据；`sLocal_123`…） |
| 小工具 + 装载 | 628–1,230 | `func_1`–`func_17`：脚本参数解读、**装载链**（`func_10`）、**生成**（`func_17`） |
| 每帧子系统 | 1,231–2,248 | `func_18`–`func_41`：计时器、旗标、距离、语音封装（`func_31`）等 |
| **主驱动** | 2,249–3,513 | `func_42`：10 个 tick + 位标志兜底 + **17 态状态机** |
| 条件/检查器 | 3,514–11,383 | 大量 `func_NNN`：`func_56`(435 行, 事件提示)、`func_235`(245 行, 演出/任务)、`func_25`(304 行, 距离/生成检查) 等 |
| 数据表/访问器 | 11,384–12,440（`func_289`）、23,439–24,669（`func_700`）、以及**十几个 244 行的 `func_2xx`** | 无任何原生调用、纯 `if/return` 分支 → 结构体数组的**访问器/初始化器**（反编译产物，不是玩法逻辑） |
| 生成/演出/清理 | 其余 | `func_78`–`func_100`（装载细节）、`func_221`–`func_239`（演出创建/驱动）、`func_240`（尸体/收尾） |

> 读法建议：**不要从第 1 行读**。先读 `func_42` 的 17 态（§2.D），再回头看 `func_10`（怎么装载）、`func_17`/`func_80`（生成谁），最后按需查 `func_NNN`。

---

## 2. 逐行解析

### A. 每帧入口：`func_42` 前导（2,278–2,330）

```c
2278  func_176();  … 2287  func_185();      // 10 个每帧子系统 tick（检查器/演出/尸体/标记…）
2288  if (iLocal_310 == 1) {                 // iLocal_310 = "玩家接手（送医）"分支
2290    if (func_21(iLocal_654, 1<<16)) {    //   bit16（置位不在状态机内，见 §3.2）
2292      if (func_186(uLocal_860[0], vLocal_969, 1) < 40.0f) func_187(0);  // 距事件点 <40m 做某事
2296      func_188();                        //   每帧维护（推断：标记/提示）
2298    if (iLocal_678 == 0) func_189();     //   某个 map-entity 未固定时
2303  if (iLocal_310 == 0) {                 // 未接手分支
2305    if (func_33(&uLocal_960) >= 3.0f) {  //   3 秒计时到
2307      func_35(&uLocal_960); AUDIO::STOP_PED_SPEAKING(Global_35, false);  // 强制让玩家停止说话
2311  if (iLocal_988 == 1) { if (!PHYSICS::DOES_ROPE_EXIST(iLocal_868)) { TASK::UNCUFF_PED(uLocal_860[0]); iLocal_988 = 0; } }  // 绳子没了就松绑
2319  if (func_22(uLocal_860[0],0,1)) {      // 伤者存在 →
2321    PED::SET_PED_RESET_FLAG(ped, 12 /*UseKinematicPhysics*/, true);      //   每帧开"运动学物理"（防被撞飞）
2322    if (sLocal_358[0].f_3 == -187303136) PED::SET_PED_RESET_FLAG(ped, 269, true);  //   截肢变体再加一个标志
2327  if (!func_21(iLocal_654,64) && !func_21(iLocal_654,1<<15)) func_190();  // 未结束且未播"凶死"→ 兜底维护
2331  switch (iLocal_886) { … }              // 状态机
```

### B. 装载链 `func_10()`（870–948）—— 事件真正"开始"前必须全部就绪

```c
874  switch (iLocal_885)
876   case 0:                                   // 一次性初始化
877    if (func_78(&sLocal_423)) {              //   预留环境 ped（func_78 → _RESERVE_AMBIENT_PEDS）
879      func_79();                             //   决定 iLocal_310（是否"接手送医"，见下）
880      if (iLocal_310 == 0) iLocal_1002 = 0;
884      func_80(); func_81(); func_82(); func_83();   //   变体/外观/道具/位置初始化
888      func_84(&sLocal_740);                  //   医生（sLocal_740）数据
889      STREAMING::REQUEST_CLIP_SET(sLocal_309);     //   请求动画剪辑集
890      func_85(); func_86(); func_87();       //   演出/道具/门
892      TASK::_REQUEST_CARRIABLE_CONFIG(joaat("INJURED_CARRIABLE_HUMAN"));  // 请求"可搬运人"配置
894      iLocal_885 = 1;
897   case 1:                                   // 逐项等待（任何一项没好都 return false）
898    if (!func_88(&uLocal_884, sLocal_618)) return false;   //   资产包
902    if (!func_89(&uLocal_14)) return false;                //   另一组资产
906    if (!func_90(&sLocal_134)) return false;               //   13 个道具模型（§3.5）
910    if (!AUDIO::PREPARE_SOUNDSET("REIR_Sounds", false) && iLocal_663 < 10) { iLocal_663++; return false; }  // 事件音效集，最多重试 10 次
918    if (!STREAMING::HAS_CLIP_SET_LOADED(sLocal_309)) return false;
922    if (!TASK::_HAS_REQUESTED_CARRIABLE_CONFIG_LOADED(...)) return false;
926    while (iVar0 < 2) if (!STREAMING::HAS_MODEL_LOADED(sLocal_358[i].f_1)) return false;  //   伤者 + 马 两个模型
935    if (!func_91(&sLocal_358)) return false;  … 939 再一次（原样重复）
943    PED::_REQUEST_META_PED_ASSET_BUNDLE(1160251923, 0);   // 元 ped 资产包
944    return true;                              //   → 就绪
```

### C. 生成谁：`func_17` + 变体选择 `func_78/79/80`（4,634–4,720）

```c
1217 bool func_17() { case 0: if (func_100(func_98(&sLocal_423), func_99(&sLocal_423), &sLocal_358, &uLocal_860, 0,0,-1,1)) return true; }
```
`func_17` 只做一件事：按 `sLocal_358` 的"生成描述"把人（`uLocal_860[0]`）和马（`uLocal_860[1]`）生成出来。

**变体由 `func_15()` 决定**（= `Global_1897952.f_41`，可理解为"事件摆放点编号 0–12"），`func_80` 分三组：

| `func_15()` | 模型 | 外观/元 ped | `sLocal_358[0].f_3` |
|---|---|---|---|
| **1, 4, 9, 12** | `RE_INJUREDRIDER_MALES_01` | `0426_S_M_M_SkpGuard_01_WHITE_01` | **-187303136（截肢线）** |
| 3, 5, 6, 7, 10 | `RE_INJUREDRIDER_MALES_01` | `0956_A_M_M_Rancher_White_01` | 1665243515 |
| 0, 2, 11 | `RE_INJUREDRIDER_MALES_01` | `REIR_Rider` | -95012358（且受 `iLocal_310` 影响） |

`func_79` 决定 `iLocal_310`（读法：**是否走"接手送医"分支**）：
只有 `func_15()` 是 0 或 2、且 `func_295(30,0)+func_295(30,2) >= 1` 时置 1，否则置 0（4,657–4,672）。

> 这条链解释了两件以前对不上的事：
> 1. **同一个事件有两种完全不同的结局**（普通"救不救"vs 截肢"锯手"），靠 `sLocal_358[0].f_3` 分叉，不是两个 beat；
> 2. 截肢线的**演出资产 `script@beat@town@injuredRider@drOffice@dr_main` 只在这一支里加载**（case 13→14→15→9/16→17）。

### D. 状态机 17 态（`switch (iLocal_886)`，2,331–3,510）

| 状态 | 行号 | 干什么 | 出口 |
|---|---|---|---|
| **0** | 2,333–2,348 | `func_191()` 初始化；伤者在播 `idle_01`/`idle_02`（按 `bLocal_976`）；`func_192()` | → 1（**无条件**） |
| **1** | 2,349–2,403 | 等待玩家靠近：`<25m` 首次播 **`CRY_OUT`**（"求你……帮我！"）+ 置 bit0；`<16m` 且马在附近 → 满足 `func_198` 入口条件 | → 3 |
| **3** | 2,404–2,444 | `func_199(-7°)` 视线判定 → 再播一次 `CRY_OUT`；**按 `f_3` 分叉** | → 11（普通线）/ → 19（**截肢线**，`func_29`×3 清标记 + `func_54()`） |
| **11** | 2,446–2,486 | 等"上马/被抓"动画事件：`HAS_ANIM_EVENT_FIRED(KILL_PED)` 或 ragdoll → `TASK_CARRIABLE`、`SET_PED_KEEP_TASK`、**黑板 `Injury`=1.0**、挂"陌生人"标记 | → 12（接手）/ → 18（不接手） |
| **12** | 2,487–2,496 | `func_203(&uLocal_303, 0.1f)` 等 0.1 秒 | → 13 |
| **13** | 2,497–2,730 | **最长的一态（234 行）**：距离/可搬运状态驱动；提示 `RE_IR_OBJ_GO_TO_DOC`；`RE_INJUREDRIDER` 医生标记（`BLIP_SHOP_DOCTOR` + `URGENT_ALERT`/`FORCE_GPS`）；<3m 或状态 4/5/8 → 进医生流程；>45m 或人没了 → 18 | → 14 / → 18 |
| **14** | 2,731–2,752 | 医生演出：`SET_ANIM_SCENE_PLAY_LIST(sLocal_311[3]=PBL_DIA_01)` + `bool_waiting_idle`；关镜头碰撞；`func_228` 提示组 | → 15 |
| **15** | 2,753–2,893（141 行） | 演出推进：6 秒后 `PBL_DIA_02`（`RE_IR_OBJ_CHAIR` 提示）、`PBL_DIA_03`、`PBL_DIA_04`；10 秒后播 **`RIDER_DIES`** + `PBL_DIA_06` + **荣誉 `RE_HONOR_REFUSED_HELP`** | → 9 / → 8 |
| **9** | 2,894–2,943 | 过场收尾：`func_235`（演出/任务）、`func_103`、删标记、`PBL_*` 切换 | → 16 |
| **16** | 2,944–2,968 | 退出演出：`IS_ENTITY_EXITING_ANIM_SCENE_THIS_FRAME`、`SET_PLAYER_CONTROL`、`GET_ANIM_SCENE_PHASE` | → 17 |
| **17** | 2,969–2,991 | 收尾摆位：`CREATE_SCENARIO_POINT_HASH_ATTACHED_TO_ENTITY` + `FREEZE_ENTITY_POSITION` + `DELETE_OBJECT` | → 19 |
| **8** | 2,992–3,009 | 死亡/放下：`IS_ANY_SPEECH_PLAYING` 等语音结束，`PBL` 收尾，`TASK_PLACE_CARRIED_ENTITY_AT_COORD` | → 19 |
| **18** | 3,010–3,064 | "人没了/超距"分支：`DETACH_CARRIABLE_ENTITY`、`SET_PED_TO_RAGDOLL`、清任务、`func_204` 计时 | → 19 |
| **4** | 3,065–3,099 | 变体 B（非截肢）演出：`func_240`、`SET_PED_SHOULD_PLAY_FLEE_SCENARIO_EXIT` | → 5 / → 6 |
| **5** | 3,100–3,151 | 变体 B 战斗/逃跑：`SET_PED_TO_RAGDOLL`、`IS_ENTITY_ON_FIRE`、播 `AGGRO`，逐个 `REMOVE_ANIM_SCENE_ENTITY` | → 19 |
| **6** | 3,152–3,186 | 变体 B 步行收尾：`OPEN_SEQUENCE_TASK` + `TASK_PLAY_ANIM` + `TASK_FOLLOW_NAV_MESH_TO_COORD`，播 `AGGRO` | → 19 |
| **19** | 3,187–3,510（**324 行**） | 大清理：说话 `LET_HIM_REST`/`RIDER_FALLS`/`YOUVE_DONE`、`STOP_PED_SPEAKING`×3、冻结/解冻、清标记、`func_57` 多次、结果结构 `sLocal_423.f_44/f_45` 落盘 | 终止（`func_42` 返回） |

**迁移总表**（17 态 / 20 条内部边 + 入口 + 终止）：

```
entry → 0 → 1 → 3 ─┬→ 11 → 12 → 13 ─┬→ 14 → 15 ─┬→ 9 → 16 → 17 → 19
                   │                 │            └→ 8 ────────→ 19
                   │                 └→ 18 ──────────────────→ 19
                   └→ 19（截肢线直接跳）
                 4 → 5 → 19 ;  4 → 6 → 19   （变体 B 支线）
```

### E. 演出（ANIMSCENE）：这一段是本事件最"电影化"的部分

- 资产：`script@beat@town@injuredRider@drOffice@dr_main`（4,797 行赋值；9,210 行 `_CREATE_ANIM_SCENE(..., "PBL_START_FRONT", …)`）
- **21 个播放段 `PBL_*`**（1,454–1,474）：`START_BACK/FRONT/NORTH`、`DIA_01..06`、`SURGERY_DROPOFF/IDLE_VAR_01/02/EXIT`、`BRKOUT_STOOL/SYRINGE_01/SYRINGE_02/PREPARE/SAW/BANDAGE/HAND/DEAD`
- **15 个槽位**（`SET_ANIM_SCENE_ENTITY`）：`player / injured / Dr / SAW / BANDAGE / BUCKET / Med_Cart / syringe / Rag / Stool / Reward / AmputatedArm / Tourniquet / p_door58x / p_door58x^0`
- 动画字典：`script_re@injured_rider@dr_office`（演出用）、`script_re@injured_rider`（倒地/待机用）
- 驱动模式（每个段都一样，见 2,781–2,794 的三段式）：
  `_IS_..._PHASE_LOADED` → `SET_ANIM_SCENE_PLAY_LIST` → `SET_ANIM_SCENE_BOOL("bool_waiting_idle", …)`，没加载好就 `REQUEST_...` 下一轮再试

### F. 收尾 `case 19`（3,187–3,510）

324 行里做四件事：
1. **把该说的说完**：`LET_HIM_REST`、`RIDER_FALLS`、`YOUVE_DONE`（`func_31` + `func_30`），并在合适时机 `STOP_PED_SPEAKING`；
2. **拆演出**：`ANIMSCENE::REMOVE_ANIM_SCENE_ENTITY` 逐个解绑、`DELETE_OBJECT` 删道具、`FREEZE_ENTITY_POSITION` 定格；
3. **清 HUD/标记**：`func_29` 删 blip、`func_34` 清提示与通知；
4. **写结果**：`sLocal_423.f_44 = 1` / `.f_45`（结果分类，见 §3.13）。

---

## 3. 分类解析（同一份代码，按"它在干嘛"重排）

### 3.1 状态与条件

| 变量 | 作用 | 写入点 |
|---|---|---|
| `iLocal_886` | **主状态**（17 态） | 状态机内各处 |
| `iLocal_885` | 装载子状态（0→1） | `func_10` |
| `iLocal_888` | 生成子状态 | `func_17` |
| `iLocal_1002` | ped 外观/组合变体（0–10） | `func_177/178/192` 的 `switch` |
| `iLocal_310` | 是否走"接手送医"分支（0/1） | `func_79`（4,662/4,666/4,671） |
| `sLocal_358[0].f_3` | **变体标识**（-187303136=截肢线） | `func_80`（4,685） |
| `sLocal_423` | beat 主数据 `struct<193>`，含结果字段 `.f_44/.f_45/.f_46` | `func_11/12/14`、case 3/13/19 |

### 3.2 位标志（`iLocal_654` / `iLocal_655`）

`func_21(x, bit)` = 测位，`func_16(&x, bit)` = 置位（内部走 `func_97`）。
下表是**状态机范围内（2,331–3,510）的完整扫描结果**，值 = 源码里的整数（`1<<n` 已折算），行号是硬证据：

| 变量 | 值（bit） | 置位行 | 判断行 | 读法（推断处已注明） |
|---|---:|---|---|---|
| 654 | 1 (0) | 2,370 / 2,421 | 2,354 / 2,411 | 近距离已喊过 `CRY_OUT` |
| 654 | 8 (3) | 3,472 | 3,464 | 清理阶段 · 语音已放 |
| 654 | 16 (4) | **不在状态机内** | 3,468 | 见 §2.A（2,290 也判它），置位在 `func_176..185` 的 tick 里 |
| 654 | 32 (5) | 2,714 | 2,690 / 2,708 / 2,719 | 演出已创建（`func_221`） |
| 654 | 64 (6) | 2,933 | — | 进入过场收尾（case 9） |
| 654 | 256 (8) | — | 2,653 / 2,719 | 演出段已播完 |
| 654 | 512 (9) | 2,928 | — | 同上（case 9 置位） |
| 654 | 2048 (11) | 2,785 | 2,779 / 2,796 / 2,812 / 2,829 | 演出段 `PBL_DIA_02` 已切（防重入） |
| 654 | 4096 (12) | 2,802 | 2,796 / 2,812 / 2,829 | `PBL_DIA_03` 已切 |
| 654 | 8192 (13) | 2,818 | 2,812 | `PBL_DIA_04` 已切 |
| 654 | 16384 (14) | 2,853 | 2,845 | （推断）椅子/搬运阶段 |
| 654 | 32768 (15) | 2,832 | 3,293 / 3,304 | 已播"凶死"`RIDER_DIES` |
| 654 | 131072 (17) | 2,677 | — | 门道具 `p_door58x` 已创建 |
| 654 | 262144 (18) | 2,631 | 2,574 / 2,629 | 可搬运状态=5（被扛起） |
| 654 | 524288 (19) | — | 2,544 / 2,642 | `LOITER_A` 分支条件 |
| 654 | 4194304 (22) | 2,608 | 2,585 / 2,606 | `DONT_LEAVE` 已播 |
| 654 | 8388608 (23) | 3,398 | 3,066 / 3,074 / 3,385 / 3,402 | 变体 B 演出已退出 |
| 654 | 16777216 (24) | — | 3,225 | 清理阶段（只判不置，置位在上层） |
| 654 | 33554432 (25) | 2,565 | 2,555 / 2,604 | 目标提示 `RE_IR_OBJ_GO_TO_DOC` 已给 |
| 654 | 67108864 (26) | 2,449 | 2,447 | 动画事件 `KILL_PED` 已处理 |
| 654 | 1073741824 (30) | 2,583 | 2,553 / 2,581 | 已到医生点范围 |
| 654 | 2147483648 (31) | 2,837 | 2,835 | 荣誉扣分已执行 |
| 655 | 1 (0) | 3,130 | 3,126 | 变体 B · 已播 `AGGRO` |
| 655 | 16 (4) | 3,450 | 3,424 / 3,444 | 清理阶段 |
| 655 | 32 (5) | 3,426 | 3,408 / 3,424 / 3,454 | 清理阶段 |
| 655 | 64 (6) | 3,346 | 3,325 / 3,481 | 清理阶段 |
| 655 | 128 (7) | 3,276 | 3,274 | 截肢线 · 收尾 |
| 655 | 256 (8) | 3,413 | 3,408 | 清理阶段 |
| 655 | 1024 (10) | 2,587 | 2,585 / 2,615 | 医生标记已加（`DONT_LEAVE_B` 前置） |
| 655 | 2048 (11) | 2,617 | 2,615 | `DONT_LEAVE_B` 已播 |
| 655 | 16384 (14) | 2,635 | 2,632 | 医生办公室区域已开（`WS_STD_DOCTORS_OFFICE`） |
| 655 | 65536 (16) | 3,037 | 3,035 / 3,041 | 事件结束（人已处理） |

> 只置位不判断的（654.512/16384/131072、655.128/256）说明标志是**给别的语句/上层读的**；
> 只判断不置位的（654.256/524288/16777216）说明置位在状态机外（`func_176..185` 或生成函数里）。

### 3.3 装载与流式（谁在等什么）

`func_10` 一等清单：资产包（`func_88/89`）、**13 个道具模型**（`func_90`）、**音效集 `REIR_Sounds`**（`PREPARE_SOUNDSET`，最多重试 10 次）、动画剪辑集、`INJURED_CARRIABLE_HUMAN` 配置、两个 ped 模型、`func_91`（马）、元 ped 资产包 `1160251923`。

### 3.4 人物

| 谁 | 变量 | 说明 |
|---|---|---|
| 伤者 | `uLocal_860[0]` | `RE_INJUREDRIDER_MALES_01`，外观按变体（§2.C） |
| 伤者的马 | `uLocal_860[1]` | `HORSE_CLASS_RIDING`（`func_296`） |
| 医生 | `sLocal_740.f_101` | 只在医生线出现，绑定演出槽位 `Dr` |
| 玩家 | `Global_35` | 被 `SET_PLAYER_CONTROL` 接管、被 `STOP_PED_SPEAKING` |

ped 标志：`SET_PED_RESET_FLAG(12 UseKinematicPhysics)`（2,321）、`SET_PED_CONFIG_FLAG(358)`（2,458）、黑板 `Injury=true/1.0`（2,473–2,474）、`SET_BLOCKING_OF_NON_TEMPORARY_EVENTS(医生)`（2,686）。

### 3.5 道具（布景表）

`func_90(&sLocal_134)` 加载 13 个模型，`CREATE_OBJECT` 的坐标精确到 0.0001（9,231 起）：`p_door58x`（两扇，门槽位 `p_door58x` / `p_door58x^0`，2,663/2,669）、`Med_Cart`、`syringe`、`BUCKET`、`Rag`、`Stool`、`SAW`、`BANDAGE`、`Tourniquet`、`Reward`、`AmputatedArm`。

### 3.6 演出（ANIMSCENE）

见 §2.E：1 个资产、21 段、15 槽位、两种动画字典。**所有切换都遵循"先 REQUEST、再查 LOADED、再 SET_PLAY_LIST"**，这是 R★ 的通用写法，复刻时照抄。

### 3.7 语音（这就是"说话函数"那一层）

事件里共 **9 个语音标签**，全部经 `func_30(标签)` 拼成真实 speech name，再经 `func_31` 调用
（`func_31` → `func_165` → `AUDIO::PLAY_PED_AMBIENT_SPEECH_NATIVE`）：

| 标签 | 出现处 | 含义 | 投射参数 |
|---|---|---|---|
| `CRY_OUT` | 2,362 / 2,419 | "求你……帮我！" | `SPEECH_PARAMS_BEAT_SPOKEN_CLEAR` |
| `DOCTOR` | 2,550 | 医生相关喊话 | 同上 |
| `LOITER_A` | 2,546 | 逗留催促 | 同上 |
| `DONT_LEAVE` / `DONT_LEAVE_B` | 2,609 / 2,618 | "别丢下我"（两段） | 同上 |
| `RIDER_DIES` | 2,831 | 伤者死亡 | 同上 |
| `AGGRO` | case 5/6 | 变体 B 敌对 | 同上 |
| `RIDER_FALLS` | case 19 | 摔倒 | 同上 |
| `LET_HIM_REST` | case 19 | "让他安息" | 同上 |
| `YOUVE_DONE` | case 19 | 收尾台词 | 同上 |

`func_30` 的拼法（2,100–2,124）：`iLocal_310`（0/1 → 层级 1/2）+ `func_15()` 经 `func_163` 归一
→ `func_164("IR", "LWL"|"FTH", 标签, 层级)`。所以截肢男在不同摆放点会得到 `RE_IR_LWL_*` 或
`RE_IR_FTH_*` 两种前缀 —— **这正是"脚本标签 ≠ 唯一音频名"的原因**（见 `RDR2_说话函数与字幕对应关系.md` §4）。

> 这些 bark **在 yldb 里没有字幕条目**（5,484 个调用点里只有 12 个撞到 HUD 词条），
> 所以逐句中文只能靠实机/OCR，不能查表。截肢男的中英台词（`reir_rider.yldb` 61 条）
> 是**按说话人分包**的库，键名不可反解。

### 3.8 提示 / UI（`func_211` + `func_34` + `UIFEED`）

| 文本 ID | 行 | 官方文案 |
|---|---|---|
| `RE_IR_OBJ_CHAIR` | 2,788 | *Place the Stranger in the ~o~chair~s~* |
| `RE_IR_OBJ_GO_TO_DOC` | 2,568 | *Take the Stranger to the ~o~Saint Denis Doctor~s~* |
| `RE_IR_OBJ_DOCTOR` | 2,681 | *Doctor*（医生标记名） |
| `RE_INTER_STRANGER` | 2,479 / 2,600 | *Stranger* |
| `RE_HONOR_REFUSED_HELP` | 2,838 | *Refused Help*（荣誉扣分提示） |

`func_34(0)` = 清提示（`func_171`）+ `UIFEED::UI_FEED_CLEAR_CHANNEL(3,…)` + `func_172`。

### 3.9 地图标记

`BLIP_STYLE_FRIENDLY`（伤者）、`BLIP_STYLE_OBJECTIVE` + `BLIP_SHOP_DOCTOR`（医生）、修饰 `BLIP_MODIFIER_URGENT_ALERT` / `FORCE_GPS` / `COMPASS_OBJECTIVE` / `FRIENDLY_OBJECTIVE`。

### 3.10 AI / 任务

出现过的 `TASK::`：`TASK_PLAY_ANIM`、`TASK_CARRIABLE`、`TASK_PLACE_CARRIED_ENTITY_AT_COORD`、`TASK_HORSE_ACTION`、`TASK_STAND_STILL`、`TASK_FLEE_PED`、`TASK_FLEE_COORD`、`TASK_SMART_FLEE_PED`、`TASK_FOLLOW_NAV_MESH_TO_COORD`、`TASK_GO_STRAIGHT_TO_COORD`、`TASK_USE_SCENARIO_POINT`、`TASK_REACT`、`TASK_LOOK_AT_ENTITY`、`CLEAR_PED_TASKS`/`CLEAR_PED_SECONDARY_TASK`、`OPEN/CLOSE/CLEAR_SEQUENCE_TASK`、`SET_SCENARIO_TYPE_ENABLED`、`CREATE_SCENARIO_POINT_HASH_ATTACHED_TO_ENTITY`。

### 3.11 相机

`SET_GAMEPLAY_CAM_IGNORE_ENTITY_COLLISION_THIS_UPDATE`（演出期间每帧，2,733/2,754/2,8xx）、`DISABLE_CAM_COLLISION_FOR_OBJECT`（2,742）、`SET_GAMEPLAY_CAM_RELATIVE_HEADING/PITCH`（另有）。
本事件**不创建脚本相机**（`CREATE_CAM` 只在 10/116 个 beat 里出现），演出用"游戏相机 + 忽略碰撞"就够。

### 3.12 计时器与"每 N 秒"

`func_168(&t)` 在跑？`func_36(&t,0)` 开始／重置；`func_33(&t)` 已过秒数；`func_173(&t)` 复位；`func_209(&t, 6.0f)` 每 6 秒一次。
用到的计时器：`uLocal_960`（3 秒，强制停玩家说话）、`uLocal_903`（10 秒，`DONT_LEAVE` 冷却）、`uLocal_912`（6/10 秒，演出段推进）、`uLocal_936`（6 秒，`DOCTOR/LOITER_A` 轮播）、`uLocal_951`、`uLocal_957`、`uLocal_963`、`uLocal_966`、`uLocal_303`（0.1 秒）。

### 3.13 结果（外部写入者与"结局分类"）

- `sLocal_423.f_44 = 1`（2,428 / 2,644）→ 走"接手/结束"分支时置位；
- `sLocal_423.f_45 = 0`（2,648）、`.f_46`（2,723）→ 由 case 13/18 决定；
- case 19 末尾把结果写回 beat 数据，交给 beat 系统决定 honor/UI/后续。

> 这一层是"事件结果分类器"的唯一真相源：`f_44/f_45/f_46` 三个字段，加上 `iLocal_310`（分支）与 `f_3`（变体）。

---

## 4. 逐行注释附录

- 完整逐行注释（1,232 行，含 17 态 + 每帧前导）：
  [`export/story/beat_injured_rider_annotated.md`](../../export/story/beat_injured_rider_annotated.md)
- 生成器：`tools/rdr2_beat_line_annotate.py`（规则表 + 位标志/演出段/语音标签识别，认不出的留空）
- 任一函数原文：`python -X utf8 tools/rdr2_beat_annotate.py beat_injured_rider --func func_80`

```powershell
cd D:\BrainMaker\大镖客2解包分析
python -X utf8 tools\rdr2_beat_line_annotate.py beat_injured_rider --range 2278:3530 --out export\story\beat_injured_rider_annotated.md
python -X utf8 tools\rdr2_beat_annotate.py beat_injured_rider --func func_42
```

---

## 5. 还没证实的三处（写清楚，别当结论）

1. `iLocal_310` 的确切语义：代码只显示它由 `func_79` 按 `func_15()` 与 `func_295(30,*)` 决定，
   并控制"等级 1/2 语音变体 + 是否 `TASK_CARRIABLE` + 黑板 `Injury`"。本文读作"是否接手送医"，**属推断**。
2. `func_15()` 的真实含义（`Global_1897952.f_41`）：按变体分三组、并决定语音前缀 `LWL`/`FTH`，
   读作"摆放点/场景编号"，**属推断**（0–12 共 13 个值）。
3. `652`/`655` 部分位标志（bit9/14/24）只有单侧证据（只置位或只判断），含义待更多 beat 对照。
