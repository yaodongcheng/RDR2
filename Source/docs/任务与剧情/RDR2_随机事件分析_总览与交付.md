# 荒野大镖客 2 随机事件分析

> ⚠️ **历史快照（2026-11-30 标注）**：本文的 4 机/28 节点/29 边、119 项 PASS 等数字是旧口径，已被 2026-11-29/30 的源码账本取代；引用前先看 [README §三](<../../README.md>) 与 [持续台账](<RDR2_050_023_解析补缺_20261129.md>)。

## 🔴 随机事件状态机 TODO（2026-11-30）

> 品质门槛：[`RDR2_状态机交付品质门槛.md`](RDR2_状态机交付品质门槛.md)；
> 闸门：`python -X utf8 tools\_check_state_graph_quality.py`。

- [ ] **025 M18/M19 台词原文映射（优先）**
  - 现状：M18 的 `WOMAN_CARRIED_A..J`、`JAILED_WOMAN_A..F` 只找到**脚本行 + GXT/语音键**，
    例如 `RE_DJ_VAL_V1_WOMAN_CARRIED_A`（L9721）、`RE_DJ_VAL_V1_JAILED_WOMAN_A`（L9881）；
    但 `export/story/beat_speech_calls.csv` 标 **`no-yldb-key`**（哈希 `AE94B4C0` / `E9A9827A`），
    `global.yldb` 与 `redj_woman1.yldb` 都查不到这些键。
  - 目标：把 M18 的 16 个节点 + M19 的 6 个节点的**英文/中文原文**写进节点详情；不许猜。
  - 路径：从 `x64/audio/conversations*.rpf` 解该事件的 `.ymt` 行表，或补 GXT/subtitle 表；
    用 `tools/rdr2_speech_link.py` 验证 `key → conversation line → yldb`。
  - 已排查（2026-11-30）：`raw/conversations`、`raw/ann`、`raw/sdn`、`raw/meta` 中没有
    `WOMAN_CARRIED_A` / `JAILED_WOMAN_A` 字面键；`beat_speech_calls.csv` 对应行
    `status=no-yldb-key`。说明该 beat 的这批语音不在已解出的 conversation 索引里。
  - 验收：`beat_speech_calls.csv` 对应行 status 不再是 `no-yldb-key`；M18/M19 节点详情出现原文；
    质量闸门 PASS。
- [ ] **023/050 多状态机文案按门槛重写**：当前 gate FAIL（占位标题/通用边标签）；
  先 050 再 023，逐台机 author 到 gate PASS。
- [ ] **025 剩余 3 处待核**：M6 状态 5、M8 状态 10、M14 L11743；有源码依据，保持待核，不编。
- [ ] **聚焦视图跨机边可见性**：M5/M4/M3/M7/M8 的孤立节点是“写别的机”；
  加“显示跨机边”开关或节点出口徽标。
- [ ] **hogtie 分支专图**：把 L8729 / L9692 / L12007 / L26254 / L26409 的
  “通用套索 → 事件分支”画成输入图，不塞进 21 台状态机。


> 这是 `D:\BrainMaker\大镖客2解包分析` 下的独立子项目。
> 目标：把 116 个 `beat_*` 随机事件整理成可读、可查、可重建的分析资料。
> 当前版本：**2026-11-28**

> 🟡 **2026-11-28 脚本阅读器 / 050 注释整改（进行中）**：
> 阅读器已 116 事件清单化；050 截肢男 7,123 条全量注释、6,506 条监督修正；
> round9 全量复审剩 335 条 score≤3（25 事实错误），round10 未跑。
> 接手先读：[`RDR2_随机事件_注释整改交接_20261128.md`](RDR2_随机事件_注释整改交接_20261128.md)。

> 🟢 **2026-11-28 深夜：050/023 四方对账 + 核心区逐行可读已完成**：
> 新增 `_check_state_graph_source.py`（源码写入 ↔ parser ↔ 图 ↔ 注释）与
> `_check_beat_readability.py`（主谓宾/术语/空白/模板）；口径写进工作标准 §4.1.3。
> 050 源码 32 次写入图 100% 覆盖（补 L550/L3097），核心区 **842/842** 行有注；
> 023 24 次写入 100% 覆盖，核心区 **556/556** 行有注；两个体检 + 工作台 119 项全 PASS。
> 全量非空代码行 **18,798/18,798、16,431/16,431 = 100%**；严格口径模板空话 **0**（`--quality` PASS；100% 覆盖、核心区 100%）；**审核 agent 2026-11-29 03:40 判 0 条硬不合格、可收口**（`--quality` FAIL）。
> 另：050 的嵌套多状态机 `state_graph_050_multism.json` **2026-12-01 复核为 10 机 / 79 节点 / 78 机内边 / 19 跨机边**
> （早期记录“4 机 / 28 节点 / 29 边 / 7 跨机边”已过时）；M4 `iLocal_886` parent=M1.4，入口 L611。

> 📍 **真身 = 本文件**（`Source\docs\任务与剧情\RDR2_随机事件分析_总览与交付.md`，进 git）。
> 2026-11-28 从 `D:\...\大镖客2随机事件分析\README.md` 迁入；D 盘那个目录现在只是**交付归档区**，
> 那边的 `README.md` 已换成指针页（只列交付物与恢复包）。
> 🔴 **改东西回根目录**（`D:\BrainMaker\大镖客2解包分析\`）：`docs\`、`tools\` 是 junction，写进去立刻进 git。
> 📦 本文里的 `01_原材料/` … `99_归档/` 都是相对**交付归档目录** `D:\BrainMaker\大镖客2解包分析\大镖客2随机事件分析\` 的路径；指向 `03_成品/` 的链接已写成绝对路径。

## 先看这里

### 最终交付（审阅副本已删，就是主成品）

直接打开：

**[03_成品/荒野大镖客2随机事件全解_全事件精讲档案.pdf](D:/BrainMaker/大镖客2解包分析/大镖客2随机事件分析/03_成品/荒野大镖客2随机事件全解_全事件精讲档案.pdf)**

- 667 页
- 116 个事件
- 状态图、状态表、逐边表、结果出口、结构诊断、视频字幕都在里面

### 只需要一本

主成品就是这一本，不再分卷：

**[03_成品/荒野大镖客2随机事件全解_全事件精讲档案.pdf](D:/BrainMaker/大镖客2解包分析/大镖客2随机事件分析/03_成品/荒野大镖客2随机事件全解_全事件精讲档案.pdf)**

原来的卷一/卷二已移到：

```text
99_归档/分卷_不再使用/
```

它们只是“拆开印刷”的旧版本，不是最终交付。

---

## 当前进展快照（2026-11-28）

### 🔴 2026-11-28 晚：脚本解说改成"策划能读懂的人话"（截肢男 4.172 / 5）

把「逐行注释」从"翻译代码"改成"讲玩法"，并且第一次用**独立验收 agent** 按评分表逐行打分。

**截肢男（`beat_injured_rider`）四段验收：全 PASS**

| 段 | 范围 | 行数 | 平均分 | ≤2 分 |
|---|---|---:|---:|---:|
| A 全局声明区 | 1–340 | 39 | 4.436 | 0 |
| B 入口初始化 | 341–627 | 29 | 4.138 | 0 |
| C 状态机前段 | 2331–2900 | 215 | 4.181 | 0 |
| D 状态机后段 | 2901–3513 | 183 | 4.109 | 0 |
| **合计** | | **466** | **4.172** | **0** |

> ⚠️ **466 是当时的验收样本**（A 39 + B 29 + C 215 + D 183）；当前 `rdr2_beat_curated.py` 已扩到 **732 条**
> （A–D 区 717 行），**新增的约 252 行没有重新评分**，引用 4.172 时要带“466 行样本”这个口径。

七轮验收轨迹：2.162 → 2.610 → 3.000 → 3.930 → 4.056 → 4.140 → **4.172**；
事实错误 5 → 0，行话术语 37 → 0。验收记录：`../../_scratch/speech_20261128/review2/r8..r11_report.md`（早期 r1–r7 在 `review/`）。

**新增 5 个工具**

| 工具 | 作用 |
|---|---|
| `../../tools/rdr2_beat_storyteller.py` | 把脚本翻成人话：条件/动作两张表、状态名、开关含义、语音标签；术语黑名单（置位/判标志/原语/句柄/参数） |
| `../../tools/rdr2_beat_curated.py` | 人工校订层（**788 条**）：截肢男 732 条（A–D 区 717 行；**4.172 分只对 466 行样本**）+ 荒野绞刑 56 条 |
| `../../tools/rdr2_beat_curated_check.py` | 机械校验 6 条：实体断言 / 数字常量 / 名词↔实体 / 同字段语义 / `PBLn` 旧命名 / 计时器名；退出码 1 = 有硬错误 |
| `../../tools/rdr2_beat_funcs.py` | 每个本地函数一句话 + 参数含义（如 `func_187(0)` → 设置室内灯光（房间编号 0）） |
| `../../tools/rdr2_beat_coverage.py` | 覆盖率看板：119 beat / 3,040,585 行 / 21.1% 有注释 |

**阅读器（`export/script_viewer/`）新功能**

- **悬浮解释**：变量（蓝色虚线）/ 本地函数（橙色）/ 原生函数都能停一下看说明，**点一下跳到声明或定义**；
  数据在 `data/<beat>.js` 的 `meta`（变量表 / 函数表 / 原生表）。`?probe=func_21` 可自测截图。
- **全局区去噪**：339 个变量里 210 个"全文只出现一次"，不再逐行写"未使用"，改成区块横条汇总一句；
  头部 627 行只保留人工条目。
- **自动层排除**：已 100% 人工的区间（截肢男 2331–3513、绞刑 868–990）不再掺自动猜测。
- **事件清单（2026-11-28 加）**：左上角不再只是一个 `beat_*` 下拉框，改成 **116 个事件的清单**——
  序号 001–116 / 类型 / 中文名 / 英文名 / 行数 / `人工`或`自动`，可按序号或中英文搜索、按类型筛选；
  `‹ ›` 或 `[` `]` 按序号换事件。清单头部直接写「共 116 个 · 已人工 2 · 待分析 114」。
  **中文名是工作译名，不是官方名**（唯一真身 `tools/rdr2_event_names.py`，改完 `--manifest-only` 秒级生效）。

**第二个事件试点**：`beat_wilderness_hanging` 状态机 868–990 写了 56 行人工，
机械校验 0 错，独立验收 **4.00**（压线；把 9 行自动残留排除后整段才干净）。

**自动层的量化结论（重要，别再用它当交付）**

| beat（各抽 25 行） | 平均分 |
|---|---:|
| beat_wilderness_hanging | 2.24 |
| beat_lost_dog | 2.32 |
| beat_pickpocket | 2.28 |

75 行里 **0 行 ≥4**、**17 处可证伪错误**。验收员结论：**靠改句式永远到不了 4 分**，
因为现在注的是"callee 的控制流形状"（有 switch → 按阶段分情况；有 `return true` → 判断条件），
不是"玩家看到什么"。要提分只能：调用点语义表 + 参数落进注释 + **注不动的行主动沉默**。

**完整度口径（本轮新增，之前一直没量）**

之前的验收只评"已注释的行"，空白行不进分母。新增统计（去掉空白/括号/`break`/声明后的实质代码行）：

| 区域 | 实质行 | 有注释 | 完整度 |
|---|---:|---:|---:|
| 状态机前段 2331–2900 | 294 | 294 | **100%** |
| 状态机后段 2901–3513 | 328 | 328 | **100%** |
| 状态机前言 2249–2330 | 32 | 29 | 90.6% |
| 中间层（函数体）628–2248 | 729 | 257 | **35.3% ← 还差 472 行** |

**待办**

1. 中间层 628–2248 的 472 行空白（摆道具/算距离/清标记/演出绑定这类辅助函数）；
2. 其余 114 个事件仍是自动层（全量 21.1% 行有注释、人工 732 条）；
3. 函数摘要层仍有个别误标（例：`func_188` 实际主要是"演出期间屏蔽拾取键"，现在写成"安排场景点动作"）。

> 口径提醒：**4.172 只适用于截肢男那 466 行**，不要把分数往其它事件上套。

### 🔴 2026-11-28：说话函数 ↔ 本地化字幕 已破解（公式 + 数据）

> 完整证据与负面清单：[`../格式与资产/RDR2_说话函数与字幕对应关系.md`](../格式与资产/RDR2_说话函数与字幕对应关系.md)
> 工具：`tools/rdr2_speech_link.py`（`index` / `beats` / `link` / `all`）

**一条公式**：`yldb_key = joaat(speech_name)`。

| 事 | 数字 |
|---|---:|
| `x64/audio/conversations*.rpf` 里的 `.ymt` | **25,519**（旧口径 18,417，漏了 `update_4.rpf` 的 6 个包） |
| 明文 `[行ID, speechName]` 对 | **83,883** |
| 能落到 yldb 的 speech name | **71,522** |
| `*aud.yldb` 的键被 speech name 解释 | **50,676 / 50,692 = 99.97%**（295/302 库 100%） |
| 116 个 beat 的说话调用点 | **5,484**（2,373 个不同 speech name） |
| 其中能查到官方字幕的 | **12**（0.5%，全是 `HELP`/`STOP` 这类短词撞 HUD 词条） |
| 对话型事件（`RE<code>_CNV*`）拿到的官方中英对白 | **66 行 / 5 个事件** |

**两个可以直接用的文件**：

- `../../export/story/beat_speech_calls.csv` —— 每个 beat 每句话：谁（`Global_35` = 玩家）、哪句 speech name、`SPEECH_PARAMS`（含 `_SUB`/`_NOSUB`）；
- `../../export/story/re_event_conversation_dialogue.csv` —— 5 个事件的**官方中英对话**（`REDB` 15 / `REDJ` 22 / `REPA` 14 / `REDD` 8 / `RESAA` 7）。

**一类确定拿不到**：`reir_rider` / `redj_woman1` / `arthur` 这些按说话人分包的 bark 库，
键名在发行版里只有哈希（`speech2.dat14.rel` 无字符串表）⇒ **禁止把 bark 标签硬绑成字幕**。

### 最新交付

| 交付物 | 页数 / 规模 | 状态 |
|---|---:|---|
| 全一册精讲档案 | **667 页** | 已完成，主成品 |
| 状态机图谱 | **116 页** | 116 事件，一页一图 |
| 五案例逐句版 | **101 页** | 截肢男、妓女杀手、城镇寡妇、举家出逃、路边抢劫 |
| ~~最终审阅~~ | 667 页 | **副本已删**（与主成品 md5 相同，省 5.6 MB）|
| 全局解析 | **1,303 状态 / 1,420 边 / 0 无边事件** | 116 个 beat |

> ⚠️ **注意**：667 页全一册仍带旧版案例摘要；**截肢男的最新完整版在 101 页五案例逐句版里**。  
> 全一册同步这一章，是下一优先级，不要在旧摘要上继续加内容。

### 这一轮新增 / 修正

- **2026-11-28 说话函数 ↔ 字幕**：`yldb_key = joaat(speech_name)` 已证（99.97%）；
  新增 `tools/rdr2_speech_link.py` + 四个 CSV（`beat_speech_calls` / `conversation_lines` /
  `re_event_conversation_dialogue` / `yldb_index`）；bark 型确认不可反解。
  详见 [`../格式与资产/RDR2_说话函数与字幕对应关系.md`](../格式与资产/RDR2_说话函数与字幕对应关系.md)。

- **2026-11-28 脚本调用速查**：`tools/rdr2_beat_call_catalog.py` → `export/story/beat_native_calls.csv`
  + `beat_native_summary.csv`（48 类 / 184,156 个原生调用点 / 391,818 个本地函数调用）；说明见
  [`../任务与剧情/RDR2_beat脚本调用速查.md`](../任务与剧情/RDR2_beat脚本调用速查.md)。

- **2026-11-28 复刻指南**：`tools/rdr2_beat_show_spec.py` → `export/story/beat_show_spec.csv` + `.json`
  （1,365 个 TASK 序列 / 6,636 个 TASK 调用 / 6,495 个 ANIMSCENE 调用 / 101 个 beat 有 `script@beat@` 资产名）。
  动画资产实测位置：`anim_0.rpf → anim/ingame/clip_script_re.rpf`（447 个可读名 ycd，**85/116** 按事件名命中）。
  指南：[`../任务与剧情/RDR2_事件复刻指南.md`](../任务与剧情/RDR2_事件复刻指南.md)。

- **2026-11-28 台词→音频**：`tools/rdr2_dialogue_audio.py` → `export/story/dialogue_audio.csv` + `.json`
  （58,975 句；wave 名 60.4%；语音包 63.2%；`S_RE.rpf` 861 个包名 **861/861** 可读，如 `JOHN_PLAYER_MC.awc`）。
  检查器与 GUI 已加「音频」块；逐句波形仍卡在 `speech2.dat14.rel` 映射 + `.awc` 帧混淆，
  见 [`../格式与资产/RDR2_语音音频定位.md`](../格式与资产/RDR2_语音音频定位.md)。

- **2026-11-28 截肢男逐行解析**：`docs/任务与剧情/RDR2_beat_injured_rider_逐行解析.md`
  （28,862 行骨架 / 17 态状态机 / 26 个位标志逐位表 / 13 类分类解析）+ 1,232 行逐行注释
  `export/story/beat_injured_rider_annotated.md`；工具 `tools/rdr2_beat_annotate.py`、
  `tools/rdr2_beat_line_annotate.py`。
- **2026-11-28 玩法分块导读（策划视角）**：`docs/任务与剧情/RDR2_beat脚本玩法分块导读.md`
  （固定 8 个语义桶：全局区/装载/生成/主驱动/判定/结算/表现/辅助；实测 119 个 beat 核心中位 **18%**、可跳过 **63%**）
  + 单事件导读 `export/story/beat_gameplay_<beat>.md` + 全量 `beat_gameplay_map.{json,csv}`；
  工具 `tools/rdr2_beat_gameplay_map.py`。阅读器顶部已加「分块胶囊条」。

- **第 6 章“截肢男”按源码重做**：
  - `iLocal_886` 的 17 个原始 case；
  - 25 条 switch 内赋值，去重 21 条内部边；
  - 加 `AUX→4`、`AUX→11`、`EXT→18`（`func_180` / `func_184` 两次）、`19→END`，共 **26 条边**；
  - > 注意：**26 是书内旧图的人工视觉口径**；本轮 JSON 用 **25 条边 + 3 个 monitors**，见下面“截肢男状态图”一节，不要把两个数字混用。
  - 49 条 `reir_rider.yldb` 中英对白 + P28 的 15 段 OCR + 亚瑟/医生行；
  - 新增 **6.7.1 结果分类器**：
    `DEAD > LOOTED > LEFT/leash > TIMEOUT > HELPED`；
  - 新增横版完整状态图，放在第 **44 页**；
  - 明确“提前搜刮/提前杀死”是外层结果分类，不是 `iLocal_886` 的新 case。
- **第 7 章“妓女杀手”7.3 改成源文件口径**：
  - `iLocal_647` 的 19 条原始赋值；
  - 不再把手工 S 编号当源枚举；
  - 7.4 的台词表仍用 `S0/S5A` 行为标签，已明确标注“非源码”。
- **新增随机事件文档标准**：
  - 正文：[docs/随机事件文档_工作标准.md](<../随机事件文档_工作标准.md>)
  - 根入口：[AGENTS.md](<../../AGENTS.md>)
  - 规则入口：[docs/AGENTS.md §1.10](<../AGENTS.md#L186>)
- **新增查询工具**：
  - HTML 本地检索：`export/dialogue_search/index.html` + `tools/dialogue_server.py`；
  - Tkinter 桌面版：`tools/dialogue_gui.py`（不需要浏览器/服务）。

### 统一工作台：三个工具合成三 tab（2026-11-28 晚）

原先三个入口（台词检索 / 脚本解读 / 状态机）已合成**一个本地服务 + 一个页面 + 三个 tab**：

| tab | 内容 | 数据 |
|---|---|---|
| 台词检索 | 真实 yldb/OCR 搜索、筛选、音频块 | 317,323 行 yldb / 2,734 OCR / 58,975 音频 |
| 脚本解读 | 116 事件 + 3 工具脚本阅读器（iframe 嵌入） | `export/script_viewer/` 119 个 data JS |
| 状态机 | 023/025/050 人工多状态机 JSON + 其余 113 个的自动草案 `export/story/auto/`（结构 PASS、文案待精修）；116 张静态 PNG 兜底；工具栏可切换 JSON / 静态图 / 嵌套 | 025：21 机 / 212 节点 / 310 边；050：10/79/97；023：8/56/67（质量闸门 129 条待修）；116 张 `sm_NNN.png` |

- 启动：`python -X utf8 tools\rdr2_event_studio.py --open` → `http://127.0.0.1:8792/`
- 统一布局：一个 appbar / 一套 `:root` token / 同一套工具栏与侧栏；脚本阅读器 `?embed=1`
  去掉第二套标题与事件选择器，`[` `]` 切换通过 `postMessage` 同步回工作台。
- 状态机口径：JSON 是 **25 边 + 3 监视器**；渲染收起 3 条 `5/6/18→19`、另加 4 条善后汇合边 = **26 条路径**。
  `sm_050.png` 是旧版 **17 states / 21 edges**，不要和 JSON 混用；050 默认永远走 JSON。
- **023 已补 JSON 状态机**：旧批 `enhance_transitions.py` 过滤了 `iLocal_647` 的外部目标，
  旧图只剩 5 状态 / 3 边 + 孤立 7；源码实际 **24 次写入**（主 switch 19 + 外部 5，含状态 12）。
  `tools/rdr2_state_graph_023.py` 生成 `export/story/state_graph_023.json`（12 状态 / 13 边 / 0 监视器），
  `rdr2_state_graph.py` 按 JSON 渲染成交互图；静态 `sm_023.png` 仅作兜底/存档（也重绘为 12/13）。
  其余旧图若 `base_edge_count > edge_count`，工作台侧栏会显示“数据完整性”警告
  （全量审计 44/116 个事件有同类差额）。
- **023 多状态机 / 嵌套**：新增 `export/story/state_graph_023_multism.json`
  （schema `rdr2-state-graph-multism/v1`；7 machines / 35 nodes / 28 edges / 7 cross_edges）。
  M1=`iLocal_648` 外层阶段机，M4=`iLocal_647` 内层主事件机；M4 用 `parent=M1`、`parent_state=4`，
  `M1.contains` 指向 M4。工作台 `嵌套` 模式根视图显示 7 机总览；双击 `4 事件开始` 进入 M4，
  `← 返回外层`/ESC 回总览。生成器 `tools/rdr2_state_graph_multism_023.py`，
  渲染器 `tools/rdr2_state_graph_multism.py`。JSON 在 D 盘 `export/story/`，不在 git。
- 深链：`#script?beat=...&line=2292`、`#graph?beat=...&node=0&q=医生&fit=1`。
- 体检：`python -X utf8 tools\_check_event_studio.py --url http://127.0.0.1:8792`（116 项）。
- 说明：[`RDR2_随机事件工作台.md`](RDR2_随机事件工作台.md)。

### 截肢男状态图：JSON + HTML（2026-11-27 本轮）

这一轮不再只做书里的静态图，补了一套**可重建的状态图数据 + HTML 查看器**。

#### 文件

| 内容 | 路径 |
|---|---|
| 唯一数据源 | [`_scratch/state_graphs_20261127/state_graph.json`](<../../_scratch/state_graphs_20261127/state_graph.json>) |
| JSON Schema | [`state_graph.schema.json`](<../../_scratch/state_graphs_20261127/state_graph.schema.json>) |
| 校验脚本 | [`graph_tool/validate_graph.py`](<../../_scratch/state_graphs_20261127/graph_tool/validate_graph.py>) |
| 规则图 SVG | [`fig_6_10_rules.svg`](<../../_scratch/state_graphs_20261127/fig_6_10_rules.svg>) |
| 规则图 PNG | [`fig_6_10_rules.png`](<../../_scratch/state_graphs_20261127/fig_6_10_rules.png>) |
| HTML 查看器 | [`viewer/index.html`](<../../_scratch/state_graphs_20261127/viewer/index.html>) |
| 绘图脚本 | [`viewer/draw_rules.py`](<../../_scratch/state_graphs_20261127/viewer/draw_rules.py>) |
| HTML 构建 | [`viewer/build_viewer.mjs`](<../../_scratch/state_graphs_20261127/viewer/build_viewer.mjs>) |
| 构建模板 | [`viewer/template_graphviz.html`](<../../_scratch/state_graphs_20261127/viewer/template_graphviz.html>) |

#### 当前计数

```text
states            17
nodes             22   （17 状态 + 3 监视器 + EXT + END）
edges             25   （switch 11 + failure 4 + cleanup 4 + external 2 + terminal 1 + monitor_write 3）
monitors           3
main_chain        11
```

- `END` 是线程结束，不算 `iLocal_886` 状态。
- `善后汇合` 是 SVG 里的**逻辑连接点**，不是 JSON 节点；它在视觉上收束 5/6/18 的善后边，避免 19 右边界被三条线挤在一个点。
- 所以 HTML 状态栏显示 **22 节点 / 25 边 / 3 监视器**，图里会多一个灰色的 `善后汇合` 框。

#### 重建命令

```powershell
cd "D:\BrainMaker\大镖客2解包分析\_scratch\state_graphs_20261127"

# 1. 校验 JSON
python -X utf8 "graph_tool\validate_graph.py"

# 2. 画规则图（生成 fig_6_10_rules.svg）
python -X utf8 "viewer\draw_rules.py"

# 3. 把 SVG + JSON 嵌进 HTML
cd viewer
node build_viewer.mjs
```

打开：

```text
D:\BrainMaker\大镖客2解包分析\_scratch\state_graphs_20261127\viewer\index.html
```

#### JSON 规范

数据只描述语义，不描述坐标。根结构固定为：

```json
{
  "schema": "rdr2.state_graph.v1",
  "meta": { "event": "...", "title": "...", "variant": "long", "counts": {} },
  "nodes": [],
  "monitors": [],
  "edges": []
}
```

| 字段 | 必须 | 说明 |
|---|---|---|
| `nodes[].id` | 是 | 源 case 编号（`0`/`1`/`3`…）或 `EXT`/`END`/监视器 id |
| `nodes[].title` | 是 | 数值 + 主谓宾，不带 `tick:`/`guard:` |
| `nodes[].kind` | 是 | `state` / `exception` / `cleanup` / `terminal` / `external` / `monitor` |
| `nodes[].details` | 否 | 玩家能看到/能做什么；不重复出边条件 |
| `nodes[].source` | 是 | `case N L####` 或 `AUX L####` |
| `edges[].from/to` | 是 | 源/目标节点 id；不能指向不存在的节点 |
| `edges[].kind` | 是 | `switch` / `failure` / `cleanup` / `terminal` / `external` / `monitor_write` |
| `edges[].label` | 是 | 条件/动作 + 必要阈值；不写函数名/行号 |
| `edges[].style` | 是 | `solid` / `dashed` |
| `edges[].source` | 是 | 源码行号 |
| `monitors[]` | 是 | 监视器激活/停止/写入目标/源码行 |

禁止写进 JSON：

```text
layout / x / y / laneDx / targetSide / labelOffset
每个节点的坐标
每个边的折点
```

坐标、折点、端口、标签位置都归渲染器；JSON 只回答“谁指向谁、为什么、依据哪行”。

#### HTML 规范

- `index.html` 是**构建产物**，不手改；改 JSON 后必须重跑 `draw_rules.py` + `build_viewer.mjs`。
- HTML 内嵌 SVG，不在运行时跑 Graphviz/WASM；打开即显示。
- SVG 节点组必须有 `data-node`，边组必须有 `data-edge`；HTML 用它们做搜索、筛选、点击详情。
- 初始视图为 **100%**，保证正文可读；“适应窗口”才缩放到全图。
- 点击节点/边显示 JSON 详情、源码行、入边/出边。
- 图例必须保留四种线型/颜色；不能把监视器写成状态。

#### 本轮审美硬规则

1. 节点用矩形框；
2. 箭头出入点取矩形四边中点；
3. 边不重合、不穿节点；
4. 主轴尽量一条直线向下；
5. 边要能承载标签，不能太短；
6. 边尽量少拐弯；
7. 节点框之间不能重叠；
8. 标题/正文水平居中，标题大于正文，正文不得超出框；
9. 边标签字号不小于正文可读级别，白底避免压线。

当前样式：标题 14px 加粗、正文 10.5px、边标签 10px；节点宽 320px（监视器/汇合点 260px），正文按 21 字换行。

### 本轮复盘：进展与坑

**进展**

1. 截肢男表从“书里的静态图”升级成 **JSON 数据源 + 校验器 + 可重建 HTML**。
2. JSON 固定为 **22 节点 / 25 边 / 3 监视器**；主轴最长 switch 路径 11 条。
3. 画出按规则的 SVG：主轴一条线、端口取边中点、左右车道、节点不重叠、8→19 一折。
4. 节点标题/正文居中，标题 14px、正文 10.5px、边标签 10px；正文按框宽换行。
5. HTML 内嵌 SVG，不跑运行时 Graphviz；搜索、筛选、点击、缩放、拖动都保留。
6. 初始视图改 100%，避免“适应整图”把正文压成 6px。
7. 规则写进 `docs/随机事件文档_工作标准.md §4.2.1`，本 README 也留了一份。

**踩过的坑**

1. **Graphviz 纯文本 label 丢层级**：一整段字符串只能同字号，标题看起来像没了。改成 HTML-like label 或单独绘制。
2. **`group="spine"` / `weight=100` 不保证主轴直**：实测中心 x 从 62 漂到 265；不能拿它冒充约束。
3. **“适应整图”当默认**：667 页图/长图一缩放，正文只有 6px；默认必须 100%，适应窗口只做按钮。
4. **单点坐标特例**：`layout` / `laneDx` / `targetSide` / `labelOffset` 都试过，最后全删；JSON 不许写坐标。
5. **19 号多条善后边抢一个端口**：加 `善后汇合` 逻辑连接点收束；它不是 JSON 状态。
6. **14 和“伤者监视”重叠**：不是“看起来挤”，是框的 x 区间真重叠；必须用 bbox 检查，不靠肉眼。
7. **8→19 绕两折**：通用路由只按“先竖后横再竖”，没有按边类型选一折；已改成“先下后横”。
8. **HTML 没更新**：`index.html` 是构建产物；改 SVG 后不跑 `build_viewer.mjs` 就还是旧图。
9. **视觉评审 agent 两次超时**：没有拿到它的评分，不能伪造“已评审通过”。
10. **当前仍是单图手写 `POS`**：这一版是截肢男实例，不是通用布局引擎；换事件要重排。

### 仍未解决

- `yldb key → speech label` 没有可靠桥；49 条语音库里只有 P28 能确认的 7 条绑到状态。
- 手术段 P28 没有录到；8 种 `PBL_BRKOUT_*` 没有逐句视频台词。
- 35 个事件没有事件级 OCR 字幕；4 个参考片段下载失败。
- 7.4 的 S 编号仍是分析标签，不是源文件枚举。
- “提前搜刮/提前杀死”应归入外层结果分类器，不能画成 886 状态边。
- **截肢男规则图仍是单图实例，不是通用布局引擎**：`viewer/draw_rules.py` 里的 `POS` 是这张图的手写坐标；换事件必须重排。当前满足“本图不重叠/少拐弯”，不等于“任意事件自动满足”。
- HTML 的搜索/筛选/点击已接 JSON；但布局还没有自动主轴列、自动分支车道、自动端口分配和自动正交避障。

#### 2026-11-28 晚新增两条（语音字幕线的下一步，按可交付速度排序）

**T1（先做，半天可出东西）：阅读器加「声音库台词」面板**
说话人 bark 库里的台词**文本是有的**（`redj_woman1.yldb` 157 条带中英），只是键算不出来。
现在就能按 bank 聚合展示，并挂上"事件码 → beat"的近似归属：

| 库 | 类型 | 键数 | 能被 `joaat(对话名)` 解释 |
|---|---|---:|---:|
| `redjaud.yldb` | 任务字幕库 | 22 | 22 / 22 = **100%** |
| `redj_woman1.yldb` | 说话人 bark 库 | 157 | 0 / 157 = **0%** |

全量口径：任务库 `*aud.yldb` **50,676 / 50,692 = 100%**；其他库 **20,845 / 108,112 = 19.3%**（全是 `HELP`/`STOP` 短词噪声）。
做法：阅读器加一栏「这个事件的声音库台词」，按 bank 前缀（`REDJ` 等）关联到 beat
（例：`beat_dead_john.c:12644` 有 `return "REDJ";`，`:5367` 有 `strcpy_s(..., "REDJ_WOMAN1")`）。
产出：`export/story/bark_bank_lines.csv`（bank / key / en / zh / 事件码 / 关联 beat）。

**T2（一次打通，但要啃格式）：解 `speech2.dat14.rel`**
这是唯一没读的 speech 元数据容器。若里面有 `(context, line) → key`，**7 万条 bark 键一次全通**。
已排除的假设（全部负结果，别重复试）：joaat(脚本 speech name) / joaat(对话 speech name, 71,522) /
joaat(对话行 id+context, 135,052) / joaat(beat 脚本全部字符串字面量, 17,915) /
joaat(音频 wave+包名, 35,541) / 台词文本反查对话表 —— 对 `redj_woman1.yldb` 的 157 个键全是 **0 命中**。
现状：前 0x0C 之后是 7 字节周期结构（`01 ee 29 14 33 xx 00`），无字符串表，无公开 v14 文档。

> 证据与脚本：`_scratch/speech_20261128/bark_key_test.py`、`bark_link_try.py`、`redj_banks.py`。
> 一句话：**文本找得到，桥还没搭上；桥材是 `.dat`，不是 yldb。**

### 新对话先读顺序

1. 本 README 的“当前进展快照”；
2. [随机事件文档_工作标准.md](<../随机事件文档_工作标准.md>)；
3. [第 6 章截肢男](<../../_scratch/book_v3/src/06_ch6.md>)；
4. [第 7 章妓女杀手](<../../_scratch/book_v3/src/07_ch7.md>)；
5. 第六节“未解决项目” U1–U4。

### 文档标准在哪里

刚说的“随机事件解析标准”，正式文件名是：

```text
D:\BrainMaker\大镖客2解包分析\docs\随机事件文档_工作标准.md
```

从本 README 进：

- [docs/随机事件文档_工作标准.md](<../随机事件文档_工作标准.md>)
- 根目录入口：[AGENTS.md](<../../AGENTS.md>)
- 规则入口：[docs/AGENTS.md §1.10](<../AGENTS.md#L186>)

这三份的分工：

| 文件 | 作用 |
|---|---|
| `docs/随机事件文档_工作标准.md` | **正文标准**：源文件优先、原版状态编号、全部写入者、全部出口、对白/选项完整性、证据等级、反模式、交付检查 |
| `AGENTS.md` | 根目录路标，不写规则，只指到标准 |
| `docs/AGENTS.md §1.10` | 项目行为规则里的“随机事件文档”入口和最低检查清单 |

标准的核心一句：

> **源文件里没有的状态编号，不许自己编；解析不到的对白，标“待核”，不许补。**

---

## 目录

```text
大镖客2随机事件分析/
├─ README.md                     ← 本文件
├─ 01_原材料/
│  ├─ 01_游戏脚本/               ← 116 个 beat 的原始 C 脚本（119 个文件）
│  └─ 02_B站参考视频/
│     ├─ 视频片段/               ← 保留的实机视频
│     └─ OCR字幕/                ← reference_subtitles.json
├─ 02_解析过程/
│  ├─ scripts/                   ← 所有生成脚本
│  ├─ 中间产物/                  ← 解析后的 JSON / CSV
│  ├─ 状态图/                    ← 116 张状态图 PNG
│  └─ 生成源/                    ← 116 章 Markdown
├─ 03_成品/
│  ├─ 荒野大镖客2随机事件全解_全事件精讲档案.pdf
│  ├─ 荒野大镖客2随机事件全解_全事件精讲档案.docx
│  ├─ 状态机图谱.pdf
│  ├─ 附录_五案例逐句版.pdf
│  ├─ 索引/                      ← 字幕反查、状态图图谱、交付清单
│  └─ 状态图/                    ← 116 张成品图
├─ 04_审阅/                     ← 空（重复副本已删，正式成品在 03_成品/）
├─ 05_构建工作区/
│  └─ 恢复包/                    ← 稳定快照：raw/export/_scratch 的关键输入
└─ 99_归档/
   ├─ 分卷_不再使用/
   └─ 构建分卷_旧版/
```

---

## 一、原材料

### 1. 游戏脚本

路径：

```text
01_原材料/01_游戏脚本/beat_*.c
```

- **119 个文件**
- **66.8 MB**
- **2,905,002 行**
- 去掉 3 个工具脚本：
  - `beat_author`
  - `beat_diagnostics`
  - `beat_layout_editor`
- 得到 **116 个真实事件**

这是结构的主证据：状态、边、目标、荣誉、PBL、标签都来自这里。

### 2. B 站参考视频与 OCR

视频源：

```text
BV1UP4y1a7Yg
《荒野大镖客2全部随机事件合集城镇野外140多遭遇事部分触发条件》
```

整理后的字幕：

```text
01_原材料/02_B站参考视频/OCR字幕/reference_subtitles.json
```

- 145P：1P 总览 + 144 个事件片段
- 已 OCR **140 / 144** 个片段
- 约 **2,734 条 OCR 帧**
- 覆盖 **81 个事件**
- P125、P138 等 4 个片段下载失败

视频片段：

```text
01_原材料/02_B站参考视频/视频片段/
```

- 约 **209.7 MB**
- 保留的是 5 个案例的实机视频、参考寡妇片段、缩略图等
- **不是 144P 全量视频**：批量 OCR 时下载的临时片段已删除
- 需要全量 144P 时，可用 `02_解析过程/scripts/ocr_reference_batch.py --all` 重新拉取

### 原材料合计

| 目录 | 文件数 | 大小 |
|---|---:|---:|
| `01_原材料/01_游戏脚本` | 119 | 66.8 MB |
| `01_原材料/02_B站参考视频` | 120 | 209.7 MB |
| **合计** | **239** | **276.5 MB** |

可以整体拷走；脚本和视频都在同一个子目录下。

---

## 二、解析过程与中间产物

### 脚本

```text
02_解析过程/scripts/
```

关键脚本：

| 脚本 | 作用 |
|---|---|
| `build_dossiers.py` | 从 `beat_*.c` 提取基础结构 |
| `enhance_transitions.py` | 恢复状态边，生成增强档案 |
| `ocr_reference_batch.py` | 下载视频 + OCR 字幕 |
| `make_crosswalk.py` | 视频标题 ↔ 脚本 |
| `make_state_diagrams.py` | 生成 116 张状态图 |
| `gen_entries.py` | 生成 116 章 Markdown |
| `build_all.py` | 排版 DOCX/PDF |
| `make_atlas.py` / `make_atlas_pdf.py` | 状态图图谱 |
| `make_coverage.py` | 证据覆盖表 |
| `make_manifest.py` | 交付清单 |

### 中间产物

```text
02_解析过程/中间产物/
```

| 文件 | 内容 |
|---|---|
| `beats_ambient.json` | 基础结构档案 |
| `beats_dossier_enhanced.json` | 增强结构档案：状态、边、标签 |
| `ref_pages.json` | 145P 视频元数据 |
| `reference_subtitles.json` | OCR 字幕缓存 |
| `视频标题对照.csv` | P 号 ↔ 脚本 |
| `状态图索引.csv` | 116 事件的主线/终止/异常/图片 |
| `字幕反查.csv` | 字幕 → P 号/事件/脚本 |
| `事件索引.csv` | 116 事件索引 |

### 生成源与图

```text
02_解析过程/生成源/ch_001.md … ch_116.md
02_解析过程/状态图/sm_001.png … sm_116.png
```

这些是“可重新排版”的源文件；最终 PDF 由它们生成。

---

## 三、当前数据口径

| 项目 | 数值 |
|---|---:|
| 事件 | 116 |
| 状态 | **1,303** |
| 解析边 | **1,420** |
| 无边事件 | **0** |
| 状态图 | **116 / 116** |
| 逐边表 | **116 / 116** |
| OCR 片段 | **140 / 144** |
| 有事件级字幕的事件 | **81** |
| 有逐句台词的事件 | **5** |
| 主书 | **667 页** |
| 状态机图谱 | **116 页** |
| 五案例逐句版 | **101 页** |

> 之前说过的 1,410 个状态是过滤外部目标前的旧口径；本目录统一用 **1,303**。

---

## 四、新 agent 怎么还原（按顺序）

> ⚠️ 本目录是**成品 + 原材料 + 脚本归档**，不是完全自包含的构建包。  
> 直接看 PDF 只需要本目录；重新生成 PDF 需要父工作区里的 `raw/`、`export/`、`_scratch/book_all`。  
> 如果 `_scratch` 被清掉，先用 `05_构建工作区/恢复包` 恢复构建输入，再按 4.4 跑。  
> 如果只把本目录拷到另一台机器，脚本不能直接跑——必须同时拷父工作区，或按 4.4 重建目录结构。

### 4.0 `_scratch` 的风险与恢复包

本项目文档把 `_scratch` 定义为探针/临时区，历史上确实清理过（2026-11-08 从 7.80 GB 清到 0.92 GB）。  
所以不要把 `_scratch/book_all` 当成唯一备份。

稳定快照在：

```text
05_构建工作区/恢复包/
```

它包含：

- `raw/script_full/1491.50/beat_*.c`
- `export/story/beats_ambient.json`
- `export/story/beats_dossier_enhanced.json`
- `export/book_all/reference_subtitles.json`
- `export/book_all/视频标题对照.csv`
- `export/book_all/状态图索引.csv`
- `_scratch/book_all/*.py`
- `_scratch/book_all/src/ch_*.md`
- `_scratch/book_all/figures/sm_*.png`
- `_scratch/book_all/ref_pages.json`

恢复时把 `恢复包/` 里的 `raw/`、`export/`、`_scratch/` 合并回：

```text
D:\BrainMaker\大镖客2解包分析\
```

不需要视频片段也能重建 PDF；OCR 字幕已在缓存里。需要重新 OCR 时才要 B 站网络。

### 4.1 先记住三件事

1. **真正运行脚本的目录不是本子文件夹里的 `scripts/`，而是：**

   ```text
   D:\BrainMaker\大镖客2解包分析\_scratch\book_all
   ```

   `02_解析过程/scripts/` 只是脚本备份。脚本用 `Path(__file__).parent.parent.parent` 找父工作区；直接在 `02_解析过程/scripts/` 跑会找不到 `raw/`、`export/`、`_scratch/`。

2. **所有命令都在工作区根目录执行：**

   ```powershell
   cd D:\BrainMaker\大镖客2解包分析
   ```

3. **最终只需要一本书**：`_scratch\book_all\book.pdf` → `export\book_all\荒野大镖客2随机事件全解_全事件精讲档案.pdf`。不需要再跑卷一/卷二。

### 4.2 必须存在的输入

| 输入 | 作用 | 没有会怎样 |
|---|---|---|
| `raw\script_full\1491.50\beat_*.c` | 116 事件的原始脚本 | `build_dossiers.py` 找不到脚本 |
| `_scratch\book_all\ref_pages.json` | 145P 视频元数据 | 无法重建标题对照/OCR |
| `export\book_all\reference_subtitles.json` | OCR 字幕缓存 | 只能重新 OCR，耗时较长 |
| `export\book_all\视频标题对照.csv` | P 号↔脚本 | 事件条目没有视频 P 号 |
| `_scratch\book_all\figures\sm_*.png` | 116 张状态图 | `gen_entries.py` 的图链接会断 |
| `_scratch\book_all\src\ch_*.md` | 116 章 Markdown | `build_all.py` 没有内容可排 |

`ref_pages.json` 和 `reference_subtitles.json` 是**缓存**；删掉不会破坏已有 PDF，但重建视频层要重新下载/OCR。

### 4.3 环境依赖

本机已具备：

- Python 3.12（用 `python -X utf8` 调）
- `python-docx`
- `Pillow`
- `PyMuPDF`（`pymupdf`）
- `matplotlib`
- `networkx`
- `opencv-python`（`cv2`）
- `rapidocr_onnxruntime`
- Node.js
- LibreOffice Kit 的 `cli.js`

新机器可先装 Python 依赖：

```powershell
python -m pip install python-docx pillow pymupdf matplotlib networkx opencv-python rapidocr_onnxruntime
```

`build_all.py` 默认使用本机路径：

```text
C:\Users\yaodongcheng\AppData\Local\Programs\leihuo-dsh\...\node.exe
C:\Users\yaodongcheng\AppData\Local\Programs\leihuo-dsh\...\libreoffice-kit\lib\cli.js
```

如果换机器/换路径，先设：

```powershell
$env:BOOK_NODE = "D:\path\to\node.exe"
$env:BOOK_LO_CLI = "D:\path\to\libreoffice-kit\lib\cli.js"
```

字体依赖 Windows 的 `宋体`、`微软雅黑`、`Consolas`；换 Linux 会掉字体/排版。

### 4.4 全量重建命令

```powershell
cd D:\BrainMaker\大镖客2解包分析

# 1. 从 beat_*.c 生成基础档案
python -X utf8 _scratch\book_all\build_dossiers.py

# 2. 恢复状态边，生成 beats_dossier_enhanced.json
python -X utf8 _scratch\book_all\enhance_transitions.py

# 3. 重建视频标题 ↔ 脚本（依赖 ref_pages.json）
python -X utf8 _scratch\book_all\make_crosswalk.py

# 4. 可选：重新 OCR B 站片段（依赖网络；已有缓存可跳过）
python -X utf8 _scratch\book_all\ocr_reference_batch.py --all

# 5. 生成 116 张状态图 + 状态图索引
python -X utf8 _scratch\book_all\make_state_diagrams.py

# 6. 生成证据覆盖表（附录 G 的数据）
python -X utf8 _scratch\book_all\make_coverage.py

# 7. 生成 116 章 Markdown
python -X utf8 _scratch\book_all\gen_entries.py

# 8. 排版 DOCX/PDF
python -X utf8 _scratch\book_all\build_all.py

# 9. 可选：图谱与交付清单
python -X utf8 _scratch\book_all\make_atlas.py
python -X utf8 _scratch\book_all\make_atlas_pdf.py
python -X utf8 _scratch\book_all\make_manifest.py
```

### 4.5 只改文字/排版

```powershell
cd D:\BrainMaker\大镖客2解包分析
python -X utf8 _scratch\book_all\gen_entries.py
python -X utf8 _scratch\book_all\build_all.py
```

### 4.6 输出在哪

| 产物 | 路径 |
|---|---|
| Markdown 源 | `_scratch\book_all\src\ch_001.md … ch_116.md` |
| 状态图 | `_scratch\book_all\figures\sm_001.png … sm_116.png` |
| 状态图索引 | `export\book_all\状态图索引.csv` |
| DOCX | `_scratch\book_all\book.docx` |
| PDF | `_scratch\book_all\book.pdf` |
| 最终 PDF | `export\book_all\荒野大镖客2随机事件全解_全事件精讲档案.pdf` |
| 审阅副本 | ~~已删~~（md5 与主成品相同；要看直接开 `03_成品` 那份）|

排版完成后，把 PDF 复制到最终位置：

```powershell
Copy-Item "_scratch\book_all\book.pdf" `
  "export\book_all\荒野大镖客2随机事件全解_全事件精讲档案.pdf" -Force

> 2026-11-28：`04_审阅\最终审阅_全一册.pdf` 与主成品 **md5 相同**，已删（省 5.6 MB）；只维护 `03_成品` 这一份。
```

### 4.7 重建后的验收

```powershell
python -X utf8 -c "import pymupdf; d=pymupdf.open(r'export/book_all/荒野大镖客2随机事件全解_全事件精讲档案.pdf'); print(d.page_count)"
```

应该输出：

```text
667
```

再检查：

```powershell
(Get-ChildItem "_scratch\book_all\figures\sm_*.png").Count
(Get-ChildItem "_scratch\book_all\src\ch_*.md").Count
```

应该都是：

```text
116
116
```

### 4.8 已知失败/坑

- `P125`、`P138` 等 4 个视频片段下载失败；OCR 只到 **140/144**。不要为了凑数伪造字幕。
- 只有 5 个案例有逐句台词；其余是事件级 OCR/标签。
- 1,420 条边是解析值，不是官方文档。
- `.dsh-office-*` 是 LibreOffice 预览临时目录，可删。
- 旧的 `vol1/vol2` 已归档，不是构建所需。

---

## 五、证据边界

这版能保证：

- 116 个事件都有状态图；
- 116 个事件都有逐边表；
- 116 个事件都有状态表、结果出口、结构诊断；
- 每个状态有入边来源、出边目标、读法、标签含义；
- 每条边有主线/终止/异常/回环分类。

这版不能保证：

- **116 个事件都有逐句中文台词**：只有 5 个案例（截肢男、瓦伦丁女杀手、城镇寡妇、举家出逃、路边抢劫）；
- 35 个事件没有事件级 OCR 字幕；
- 4 个参考片段下载失败；
- 1,420 条边是解析值，不是官方文档，个别语义仍需脚本复核。

不要把 `CRY_OUT`、`AGGRO` 这类标签当成中文字幕；它们只是语音/交互标签。

---

## 六、未解决项目

> 状态：**未解决，不阻塞现有 PDF**。  
> 这里只记录已经查到的证据和缺口；不要把“候选”写成“已证明”。

### U1. yldb 本地化 key → speech label 映射

样本：

```text
中文：我发誓，事情不是你想的这样。跟我来，我告诉你。
英文：I swear, it ain't what it seems. Just come with me, I'll show you.
yldb：raw\story\lang\chinesesimp\redj_woman1.yldb
offset：00001f40
本地化 key：0x730791A2
```

想验证的映射：

```text
0x730791A2 -> RE_DAS_NBX_V1_REFLECT
```

> ✅ **2026-11-28 已破解（公式 + 数据都在）**：见
> [`../格式与资产/RDR2_说话函数与字幕对应关系.md`](../格式与资产/RDR2_说话函数与字幕对应关系.md)
>
> **公式只有一条**：`yldb_key = joaat(speech_name)`。
> 证据：用 `x64/audio/conversations*.rpf` 里 **25,519 个 `.ymt`** 的明文 speech name 去交叉，
> **302 个 `*aud.yldb` 的 50,692 个键有 50,676 个（99.97%）正好命中**，295/302 个库 100%。
>
> **上面这个样本为什么"hash 不相等"**：`0x730791A2` 属于 `redj_woman1.yldb` ——
> 这是**按说话人分包的 bark 库**（157 条环境喊话），**不是**剧情字幕库；
> 它的键名空间在发行版里**只有哈希**（`speech2.dat14.rel` 无字符串表），
> 所以它本来就不等于任何脚本标签的 joaat。找错库了，不是公式错。
>
> **能用得上的那半截**：`RE<code>_CNV*` 这类**事件对话**已经全部可查中英原文，
> 5 个随机事件共 **66 行**：`export/story/re_event_conversation_dialogue.csv`
> （`REDB` 15 / `REDJ` 22 / `REPA` 14 / `REDD` 8 / `RESAA` 7）。

已尝试（**全部保留作负面证据，别再重跑**）：

- 解析 `redj_woman1.yldb` 的 hash 表，拿到本地化 key；
- 用 `yldb_keys.py` 查 `RE_DAS...` 及其 `_1/_2` 变体；
- 扫全部 `.c` 字符串，计算 joaat，找 `0x730791A2` 的可读名字；
- 查 `mission_flow` 的任务对话组映射；
- 结果：**没有命中**（原因见上：它在 bark 库里）。

仍拿不到的那一类（写死在文档 §5，含 11 条排除实验）：

```text
redj_woman1 / reir_rider / arthur / dutch … 这些「按说话人分包」的 bark 库
→ 键名在发行版里只有哈希，当前数据下不可反解。
```

所以当前只能确认：

```text
本地化文本：确定
英文文本：确定
本地化 key：确定
speech name（对话型）：确定 = 键名的 joaat 反解，公式已验证
speech name（bark 型）：不可得，禁止硬绑
```

### U2. `redj_woman1.yldb` 的具体触发点

```text
bank：redj_woman1.yldb
```

已确认：

- 这句在 yldb 里；
- 116 个随机事件 `.c` 里没有任何 `redj_woman1` 字样；
- 没有任务映射；
- 没有 OCR 命中。

原因：

- `.c` 里写的是 speech label，不是 yldb 文件名；
- `redj_woman1` 是**按说话人分包的 bark 库**（不是任务/事件对话库），
  所以脚本里永远不会出现它的文件名 —— 脚本只用 `PLAY_PED_AMBIENT_SPEECH_NATIVE` 传 speech name，
  **由引擎按说话人挑库**。

> 2026-11-28 补充：`redj_woman1` 这种库的**键名**在发行版里只有哈希（`speech2.dat14.rel` 无字符串表），
> 所以"这句由哪个 label 触发"目前只能靠**同一说话人的音频/OCR 反查**，不能靠查表。

### U3. 随机事件 speech key → 具体字幕行

以截肢男为例：

```text
中文：求你......帮我！
英文：Please... help!
bank：reir_rider.yldb
本地化 key：0xCF147719
```

能确认：

- 中文/英文/本地化 key 都在；
- `CRY_OUT` 是脚本侧的 speech label 候选（音频名族里确有 `RE_IR_FTH_V1_CRY_OUT_01`）；
- P28 OCR 能对上这句话。

不能确认（**2026-11-28 已定性，不是"没查够"，是"发行版没给"**）：

```text
CRY_OUT -> reir_rider.yldb 的哪一行  ←  不可得（bark 库键名只有哈希）
```

补充证据（详见 `../格式与资产/RDR2_说话函数与字幕对应关系.md` §5）：

- 61 条 bark 键 vs 12 个 `RE_IR_*` 标签 ⇒ 一对多，**按顺序对就是编**；
- 试过 11 类命名假设（标签/音频名去 `_NN`/4 字母行 ID 全枚举/库名前缀/哈希连号…）**全 0**；
- 4 个 audio config `.dat` 里对这些键的引用次数 = 随机碰撞期望值（225/98/77，期望 ≈225）。

> 所以随机事件章里这类 bark 只能继续标「待核」；**能查到的只有对话型**（`RE<code>_CNV*`）。

### U4. 覆盖率缺口

- OCR：140 / 144 片段；
- 有事件级字幕：81 个事件；
- 没有事件级字幕：35 个事件；
- 逐句台词：5 / 116 事件；
- P125、P138 等 4 个片段下载失败。

OCR 文本与 yldb 的实际对齐（2026-11-27 实测）：

```text
2,734 条 OCR 帧
→ 按 " / " 拆成 7,445 段
→ 去重后 1,725 个文本段

1,725 个唯一段：
  989 条 exact（与 yldb 行归一化后完全相同）
  713 条 partial（OCR 截断/错字，但能在 yldb 中找到子串）
   23 条 no-match（逐条看主要是事件标题、UP 主水印、OCR 乱码）

7,445 个分段：
  1,470 exact
  5,705 partial
    270 no-match
```

这说明：

> **B 站视频里“显示为字幕”的话，大多数能在 yldb 找到对应行；但不等于 NPC 说的每一句话都有字幕，也不等于 OCR 一定读对。**

这些是“数据覆盖缺口”，不是“文本不存在”。

---

## 七、文件入口

- 最终审阅：~~已删（与全一册同 md5）~~，直接看上面「全一册」
- 全一册：[03_成品/荒野大镖客2随机事件全解_全事件精讲档案.pdf](D:/BrainMaker/大镖客2解包分析/大镖客2随机事件分析/03_成品/荒野大镖客2随机事件全解_全事件精讲档案.pdf)
- 全一册 DOCX：[03_成品/荒野大镖客2随机事件全解_全事件精讲档案.docx](D:/BrainMaker/大镖客2解包分析/大镖客2随机事件分析/03_成品/荒野大镖客2随机事件全解_全事件精讲档案.docx)
- 状态机图谱：[03_成品/状态机图谱.pdf](D:/BrainMaker/大镖客2解包分析/大镖客2随机事件分析/03_成品/状态机图谱.pdf)
- 五案例逐句版：[03_成品/附录_五案例逐句版.pdf](D:/BrainMaker/大镖客2解包分析/大镖客2随机事件分析/03_成品/附录_五案例逐句版.pdf)
- 字幕反查：[03_成品/索引/字幕反查.html](D:/BrainMaker/大镖客2解包分析/大镖客2随机事件分析/03_成品/索引/字幕反查.html)
- 状态图图谱：[03_成品/索引/状态图图谱.html](D:/BrainMaker/大镖客2解包分析/大镖客2随机事件分析/03_成品/索引/状态图图谱.html)
- 交付清单：[03_成品/索引/交付清单.html](D:/BrainMaker/大镖客2解包分析/大镖客2随机事件分析/03_成品/索引/交付清单.html)

---

## 八、临时目录说明

`_scratch/book_all/.dsh-office-*`、`_scratch/book_v3/.dsh-office-*` 是 LibreOffice 预览临时目录，不是交付物，可以删。

`_scratch/book_all/vol1`、`vol2` 是旧分卷构建中间目录，已移到 `99_归档/构建分卷_旧版/`，不再维护。

---

## 九、交接给新对话

### 一句话状态

> 116 个事件的结构主书、状态机图谱、五案例逐句版都已交付；**截肢男刚按源码重做到“17 状态 / 25 边（JSON）/ 3 监视器 / 49 条对白 / 结果分类器”**，并补了可重建的 JSON + HTML 规则图。全一册里的案例章还没有同步这一版，`yldb key → speech label` 仍是最大缺口；规则图仍是单图实例，不是通用布局引擎。

### 当前真相源

| 内容 | 位置 |
|---|---|
| 工作标准 | `docs/随机事件文档_工作标准.md` |
| 116 事件结构 | `export/story/beats_dossier_enhanced.json` |
| 全一册 PDF | `大镖客2随机事件分析/03_成品/荒野大镖客2随机事件全解_全事件精讲档案.pdf` |
| 五案例逐句版 | `大镖客2随机事件分析/03_成品/附录_五案例逐句版.pdf`（101 页） |
| 截肢男章源文件 | `_scratch/book_v3/src/06_ch6.md` |
| 妓女杀手章源文件 | `_scratch/book_v3/src/07_ch7.md` |
| 截肢男采集数据 | `_scratch/book_v3/injured_rider_data.json` |
| 截肢男状态图 JSON | `_scratch/state_graphs_20261127/state_graph.json`（22 节点 / 25 边 / 3 监视器） |
| 截肢男规则图 | `_scratch/state_graphs_20261127/fig_6_10_rules.svg` / `.png` |
| 截肢男 HTML | `_scratch/state_graphs_20261127/viewer/index.html` |
| 状态图绘制脚本 | `_scratch/state_graphs_20261127/viewer/draw_rules.py` |
| 状态图 HTML 构建 | `_scratch/state_graphs_20261127/viewer/build_viewer.mjs` |
| 完整横版图（书内旧图） | `_scratch/book_v3/figures/fig_6_1_full.png` |
| 对白检索 | `tools/dialogue_gui.py` 或 `tools/dialogue_server.py` |

### 不要再犯的错

1. 不要用 `S0/S5A/S8B` 冒充源状态；源文件没有这些枚举。
2. 不要把“主链图”说成“完整图”；`iLocal_886` 还有 `AUX`、`EXT`、`19→END`。
3. 不要把“提前搜刮/提前杀死”画成 886 状态边；它是结果分类器/外层清理。
4. 不要把 `CRY_OUT`、`AGGRO` 这类 speech label 当成已确认的中文字幕行。
5. 不要为了图好看补不存在的边；宁可在表里标“待核”。
6. **不要把 Graphviz 的 `group="spine"` / `weight=100` 当“主轴会直”**：实测主轴中心 x 会从 62 漂到 265；它只是倾向，不是约束。
7. **不要把“节点 label 一整段字符串”当标题层级**：Graphviz 纯文本 label 只能同字号；标题要用 HTML-like label 或单独渲染。
8. **不要用初始“适应整图”当默认视图**：整图缩放会把 10.5px 正文压到 6px；默认 100%，适应窗口只做按钮。
9. **不要靠缩略图验收**：主轴、端口、节点重叠必须量坐标；`getBBox`/SVG 坐标检查优先于肉眼。
10. **不要把单图手写 `POS` 冒充通用布局**：`draw_rules.py` 当前仍是这一张图的实例；换事件要重排。

### 下一步优先级

1. **把截肢男规则图从单图实例升级成通用布局**：自动主轴列、自动左右车道、自动端口分配、自动正交避障、自动折弯最少；不是继续给 `POS` 加坐标。
2. **同步全一册**：把 v3 的截肢男章合并进 667 页主书，而不是让主书继续用旧摘要。
3. **第 7 章 7.4**：把 `S0/S5A` 行为标签替换为 `iLocal_647` 源 case，或至少统一标“非源码”。
4. **结果分类器**：把 `DEAD > LOOTED > LEFT/leash > TIMEOUT > HELPED` 应用到另外四个案例。
5. **speech mapping**：继续找 `yldb key ↔ speech label`，不要硬绑（025 M18/M19 的具体键与现状见顶部 TODO）。
6. **P28 手术段**：补手术/PBL breakout 的实机台词；没有就保持“待核”。

### 构建 / 查看

```powershell
# 截肢男状态图 JSON 校验
python -X utf8 _scratch\state_graphs_20261127\graph_tool\validate_graph.py

# 重画规则图 + 重建 HTML
python -X utf8 _scratch\state_graphs_20261127\viewer\draw_rules.py
cd _scratch\state_graphs_20261127\viewer
node build_viewer.mjs

# 五案例逐句版（v3）
python -X utf8 _scratch/book_v3/build_v3.py

# 桌面对白查询
python tools/dialogue_gui.py

# 全一册（旧构建链，见 4.4）
python -X utf8 _scratch/book_all/build_all.py
```

> 不要执行 `git add/commit/push`；提交由用户手动完成。