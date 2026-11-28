# RDR2 随机事件「复刻指南」：脚本里到底有没有演出，怎么照着做

> 实测日期：**2026-11-28**　｜　对象：116 个 `beat_*.c`（`大镖客2随机事件分析/01_原材料/01_游戏脚本/`）
> 工具：`tools/rdr2_beat_show_spec.py`（演出清单）、`tools/rdr2_beat_call_catalog.py`（全量调用目录）、
> `tools/rdr2_speech_link.py`（台词/字幕）
> 数据：`export/story/beat_show_spec.csv` / `beat_show_spec.json`、`beat_native_calls.csv`

---

## 0. 先回答"有没有"

**有，而且不是"靠 AI 随机"，是逐条写死的编排。** 116 个 beat 的统计：

| 演出要素 | 调用点 | 覆盖 beat | 脚本里长什么样 |
|---|---:|---:|---|
| `TASK` 序列（走位/动画/搜刮/瞄准/逃跑） | **6,636** | **116/116** | `OPEN_SEQUENCE_TASK` … `CLOSE_SEQUENCE_TASK` |
| 序列块 | **1,365** 块 | 116/116 | 每块 = 一段"动作串" |
| `ANIMSCENE` 整段演出 | **6,495** | **97/116** | `REQUEST/SET_ANIM_SCENE_PLAY_LIST`、`SET_ANIM_SCENE_ENTITY` |
| `_CREATE_ANIM_SCENE`（演出资产名） | **226** | 94/116 | `_CREATE_ANIM_SCENE(asset, 0, "PBL_START_FRONT", …)` |
| `script@beat@…` 资产字符串 | **369** 条 | **101/116** | `"script@beat@town@injuredRider@drOffice@dr_main"` |
| 场景点（scenario） | **135** | 42/116 | `SET_SCENARIO_TYPE_ENABLED("PROP_HUMAN_SEAT_BENCH")` |
| 道具（模型 + 世界坐标） | **385** | 73/116 | `CREATE_OBJECT(model, 2732.501f, -1230.701f, 49.3702f, …)` |
| 人物生成 | **116** | 116/116 | `PED::CREATE_PED(model, x, y, z, heading, …)` |
| 脚本镜头 | **162** | 10/116 | `CAMERA::CREATE_CAM` / `RENDER_SCRIPT_CAMS` |
| 说话（见另一份文档） | **5,484** | 116/116 | `PLAY_PED_AMBIENT_SPEECH_NATIVE` |

> 也就是说：**"NPC 播动画 / 进入特殊动作 / 走到目标 / 跑到某点"全部在脚本里显式写着**，
> 连"站在哪一格、转向多少度、播哪个片段的第几帧事件"都能拿到。
> 但**动画本体**（`.ycd`/`.ycd` 里的片段）和**模型本体**不在脚本里 —— 那是游戏资产。

---

## 1. 七条"资产通道"（复刻要拿的就是这七样）

以**截肢男**（`beat_injured_rider.c`）为例，七样都在脚本里点名了：

### ① 演出资产名（anim scene）

```c
4797:  sLocal_126.f_4 = "script@beat@town@injuredRider@drOffice@dr_main";
9210:  sLocal_126.f_0 = ANIMSCENE::_CREATE_ANIM_SCENE(sLocal_126.f_4, 0, "PBL_START_FRONT", false, true);
```

→ 这就是那段"医生做手术"演出的资产名，`.ycd` 按这个名字去游戏里找。

### ② 演出分段（play list phase）：这个事件 **21 段**

```c
sLocal_311[0..20] = "PBL_START_BACK", "PBL_START_FRONT", "PBL_START_NORTH",
                    "PBL_DIA_01".."PBL_DIA_06",
                    "PBL_SURGERY_DROPOFF", "PBL_SURGERY_IDLE_VAR_01", "PBL_SURGERY_IDLE_VAR_02", "PBL_SURGERY_EXIT",
                    "PBL_BRKOUT_STOOL", "PBL_BRKOUT_SYRINGE_01", "PBL_BRKOUT_SYRINGE_02",
                    "PBL_BRKOUT_PREPARE", "PBL_BRKOUT_SAW", "PBL_BRKOUT_BANDAGE",
                    "PBL_BRKOUT_HAND", "PBL_BRKOUT_DEAD"
```

→ **复刻的分镜顺序就是这 21 段的排列组合**，每段用 `REQUEST_ANIM_SCENE_PLAY_LIST` 预载、
`SET_ANIM_SCENE_PLAY_LIST` 切过去（`beat_injured_rider.c:2768-2815` 是标准写法）。

### ③ 槽位名（谁演哪个角色/道具）：这个事件 **15 个**

```
player / injured / Dr / SAW / BANDAGE / BUCKET / Med_Cart / syringe / Rag /
Stool / Reward / AmputatedArm / Tourniquet / p_door58x / p_door58x^0
```

→ `SET_ANIM_SCENE_ENTITY(scene, "槽位名", 实体, 0)`；**槽位名必须和 `.ycd` 里一致**，脚本里是字面量，可直接搜。

### ④ 动画字典 + 片段（不是 anim scene 的那部分）

```c
TASK::TASK_PLAY_ANIM(ped, "script_re@injured_rider", "idle_01", 8.0f, -2.0f, -1, 25, 0.0f, false, 0, false, 0, false);
TASK::TASK_DISMOUNT_ANIMAL(ped, 134479872, 0, "script_re@injured_rider", "fall_right_01", 0);
```

→ 这两个参数就是 `[字典, 片段]`；**字典名就是磁盘上的 `.ycd` 文件名**：

```text
anim_0.rpf → anim/ingame/clip_script_re.rpf（447 个 .ycd，名字全可读）
    script_re@injured_rider@dr_office.ycd     （1.48 MB，就是上面那个字典）
    script_re@injured_rider.ycd               （69 KB，根字典）
    script_re@animal_attack.ycd / script_re@public_hanging@std_crowds.ycd / …
```

实测覆盖：`clip_script_re.rpf` 里 **129 个事件词干 / 447 个 ycd**，**85/116 个 beat 能按事件名直接对上**
（`beat_injured_rider` → `script_re@injured_rider*`）。
列名字只需一条命令（不用解包）：

```powershell
tools\rdr2rpf\bin\Release\net9.0\rdr2rpf.exe list "<解出来的 clip_script_re.rpf 路径>"
```

### ⑤ 场景点（坐/靠/蹲的"特殊动作"）

```c
757: TASK::SET_SCENARIO_TYPE_ENABLED("RANSACK_ATTACHED_P_WALNUTCHUTCH01X", true);
849: TASK::SET_SCENARIO_TYPE_ENABLED("PROP_HUMAN_SEAT_BENCH", true);
2978: iLocal_739 = TASK::CREATE_SCENARIO_POINT_HASH_ATTACHED_TO_ENTITY(obj, joaat("PROP_HUMAN_SEAT_CHAIR"), 0,0,0,0,0, ...);
3172: TASK::TASK_USE_SCENARIO_POINT(ped, iLocal_739, "PROP_HUMAN_SEAT_CHAIR_GENERIC_MALE_A", 0, false, true, 0, false, -1.0f, false);
```

→ **"进入特殊行动"就是这套**：场景点类型名（`PROP_HUMAN_SEAT_*`）+ 场景点句柄 + `TASK_USE_SCENARIO_POINT`。

### ⑥ 道具（模型 + 精确世界坐标）

```c
9231: sLocal_134[3].f_8 = OBJECT::CREATE_OBJECT(sLocal_134[3].f_7, 2732.501f, -1230.701f, 49.3702f, true, true, false, false, true);
```

→ 坐标精确到 0.0001，**直接就是布景表**；`f_7` 是 `joaat("p_...")` 模型名（用本工具会还原成字面量）。

### ⑦ 人物 + 台词

```c
PED::CREATE_PED(...)                     # 116 个 beat 各 1 次，生成事件 NPC
AUDIO::PLAY_PED_AMBIENT_SPEECH_NATIVE(ped, &s)   # s.f_0 = speech name
```

→ 台词链见 [`../格式与资产/RDR2_说话函数与字幕对应关系.md`](../格式与资产/RDR2_说话函数与字幕对应关系.md)。

---

## 2. 复刻六步（照这个顺序做，能到"几乎一样"）

| 步 | 做什么 | 用什么 | 产物 |
|---|---|---|---|
| 1 | **导出分镜表**：这个事件的所有 TASK 序列 / 演出分段 / 槽位 / 场景点 / 道具 / 台词 | `rdr2_beat_show_spec.py --beat <名>` | 一张表（阶段 → 调用 → 坐标/资产名） |
| 2 | **确认状态机**：事件从 A 到 B 的条件（`iLocal_xxx` 的 case、监视器） | 现有 `RDR2_beat系统与状态机.md` + 源码 | 状态图 |
| 3 | **取资产**：`.ycd`（演出、动画）、`.ydr`（道具模型）、ped 模型、音频 | 动画在 `anim_0.rpf → anim/ingame/clip_script_re.rpf`（随机事件，447 个可读名，85/116 命中）；`clip_script_rc.rpf`（754 个）是"遭遇"；模型/贴图在 `raw/all_packs`（**已全量解包，禁止重抽**，见 `docs/AGENTS.md` §0.1） | 资产目录 |
| 4 | **搭布景**：按 `CREATE_OBJECT` 的坐标摆道具，按 `CREATE_PED` 的坐标摆人 | 本项目 Blender 管线（`tools/scene_*.py`） | 场景 blend |
| 5 | **接演出**：把 anim scene 的 21 个阶段按脚本顺序驱动（每段 = 一个动画状态机节点） | 自研/UE/Blender NLA | 时间轴 |
| 6 | **接声音与字幕**：speech name → 音频 → 中英字幕（对话型有官方字幕，bark 型没有） | `conversation_lines.csv` / `re_event_conversation_dialogue.csv` | 字幕轨 |

**关键判断**：脚本给的是**逻辑与布景**，`.ycd` 给的是**动作本体**。
两者名字对得上（`script@beat@…`、`PBL_*`、槽位名、字典+片段名），所以**可以做到"同一段演出、同一个走位"**；
做不到的是**帧级完全一致**（见 §4）。

---

## 3. 一个完整例子：截肢男（IR）的分镜骨架

| 阶段 | 脚本行 | 触发 | 演出 |
|---|---|---|---|
| 骑马摔倒 | 2050 序列 | 玩家接近（`uLocal_860[0]` 是伤者） | `TASK_DISMOUNT_ANIMAL(..., "fall_right_01"/"fall_left_01")` → `TASK_PLAY_ANIM(..., "idle_01"/"idle_02")` |
| 倒下/待救 | 4813 | `ANIMSCENE::DOES_ANIM_SCENE_EXIST` | 演出资产 `script@beat@town@injuredRider@drOffice@dr_main` 建立 |
| 让玩家放椅子上 | 2788 | 阶段 `PBL_BRKOUT_STOOL` 加载完 | 提示 `RE_IR_OBJ_CHAIR`（`Place the Stranger in the ~o~chair~s~`） |
| 医生手术 | 2768-2815 | `PBL_SURGERY_DROPOFF → IDLE_VAR_01/02 → EXIT` | `SET_ANIM_SCENE_PLAY_LIST(scene, "PBL_SURGERY_*", true)` |
| 打断/挣脱 | 1605-1636 | `PBL_BRKOUT_STOOL/SYRINGE_01/SYRINGE_02/PREPARE` | 每段都是"先 `REQUEST`，`_IS_..._LOADED` 后 `SET_..._PLAY_LIST`" |
| 锯手 | 16885-16894 | 槽位绑道具 `SAW/BANDAGE/BUCKET/Med_Cart/syringe/Rag/Stool/Reward/AmputatedArm/Tourniquet` | `PBL_BRKOUT_SAW → BANDAGE → HAND → DEAD` |
| 结束 | — | — | `REMOVE_ANIM_SCENE_ENTITY` + 清任务 |

> 这张表用一条命令就能生成，不用手抄：`python -X utf8 tools\rdr2_beat_show_spec.py --beat beat_injured_rider`

---

## 4. 能做到多像？（精度边界，别自己骗自己）

**能 1:1 的**：
- 走位坐标、朝向、道具坐标（脚本常量，精确到 0.0001）；
- 演出分段名与顺序（`PBL_*`）、槽位名、动画字典+片段名；
- 台词文本（对话型）+ 说话时机（哪个状态、哪一行）；
- 场景点类型与用途；状态机条件（`iLocal_*` 位掩码 + 计时器）。

**不能 1:1 的（要提前接受）**：
1. **`.ycd` 里的实际动作**：脚本只说"播 `PBL_BRKOUT_SAW`"，动作本体在 `.ycd` 里。
   项目已有解码器 `tools/rdr2_ycd.py`（RAGE 通道编解码的 Python 移植，对齐 CodeWalker `Clip.cs`）
   + `tools/ycd_decode.py`（按名字取 clip、打印帧数/骨骼通道），所以**能拿到关键帧数据**；
   但"逐帧完全一致"还要自己把 clip 采样/烘焙成目标引擎的动画格式。
   另外 **31/116 个 beat 的动画字典不在 `clip_script_re.rpf` 里**（用通用动画或别的包），要单独找。
2. **AI 的随机分支**：`TASK_FLEE_*`、`TASK_WANDER_*`、`TASK_SMART_FLEE_*` 的落点由导航网格与 AI 决定，脚本只给约束（半径/时长）。
3. **导航网格**：`TASK_FOLLOW_NAV_MESH_TO_COORD` 依赖 NavMesh 数据，自己搭的场景要重建 NavMesh 才走得一样。
4. **帧级时序**：脚本里的 `GET_GAME_TIMER`、`func_33(&timer) > 6.0f`、`SET_PED_MAX_MOVE_BLEND_RATIO` 会受帧率/动画事件影响，只能"同结构"不能"同帧"。
5. **玩家行为**：事件大量条件分支取决于玩家做什么（`IS_PLAYER_FREE_AIMING_AT_ENTITY` 等）。

---

## 5. 工具与命令

```powershell
cd D:\BrainMaker\大镖客2解包分析

# 全量：14155 行演出调用 → export/story/beat_show_spec.csv + .json
python -X utf8 tools\rdr2_beat_show_spec.py --summary

# 单个事件的分镜表（序列 + 槽位 + 演出调用）
python -X utf8 tools\rdr2_beat_show_spec.py --beat beat_injured_rider --limit 40

# 全量调用目录（48 类 / 184,156 个原生调用点）
python -X utf8 tools\rdr2_beat_call_catalog.py

# 台词 → 字幕
python -X utf8 tools\rdr2_speech_link.py all
```

CSV 里 `args` 列已经把 `sLocal_x[n].f_m` 还原成 `sLocal_x[n]＝"字面量"`，
所以**不用再回去翻数组赋值**（例：`sLocal_103[0]＝"script_re@injured_rider"`）。

---

## 6. 已知坑

| 坑 | 说明 |
|---|---|
| `ANIM::` 命名空间在 beat 里是 **0 次** | 所有动画都走 `TASK::TASK_PLAY_ANIM` / `ANIMSCENE`，别去 `ANIM::` 里找 |
| `CAM::` 不存在 | 镜头命名空间是 **`CAMERA::`**（10/116 个 beat 用，162 次） |
| `CREATE_OBJECT` 的模型名常在 `sLocal_x[n].f_7` | 该数组项是 `joaat("p_...")`，不还原就是整数 |
| 序列里的 `0` 号 ped | `OPEN_SEQUENCE_TASK` 后第一个参数写 `0` = "序列自己的执行者"，不是空指针 |
| `_CREATE_ANIM_SCENE` 的第二个实参 | 是"场景对象数量"之类的参数，不是资产名；资产名永远是 `sX.f_4` 那个字符串 |
| 提示文本的 `GXT:` 注释 | 反编译会把它写成注释（`/* GXT: Place the Stranger… */`），这正是官方提示原文 |
