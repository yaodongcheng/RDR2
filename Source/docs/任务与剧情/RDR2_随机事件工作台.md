# RDR2 随机事件工作台（四 tab 统一入口）

> 2026-11-28 新增；**2026-12-02 增加第四个 tab「台词一览」**。把原先分散的入口合成
> **一个本地服务 + 一个页面 + 四个 tab**：
>
> | tab | 原入口 | 技术形态 |
> |---|---|---|
> | 台词检索 | `tools/dialogue_server.py` + `dialogue_search_shell.html` | Python 服务 + HTML |
> | 脚本解读 | `tools/rdr2_script_viewer.py` + `rdr2_script_viewer_shell.html` | 纯静态 HTML（iframe 嵌入） |
> | 台词一览 | `export/story/speech_by_beat.json` + `/api/speech` | Python 服务 + 表格（2026-12-02 新增） |
> | 状态机 | `_scratch/state_graphs_20261127/viewer/index.html` + `state_graph.json` | JSON + SVG |
>
> 入口：`tools/rdr2_event_studio.py`；页面真身：`tools/rdr2_event_studio_shell.html`。
> 只监听 `127.0.0.1`，默认端口 **8792**。
>
> 🔴 **唯一用户入口就是这个工作台**（`http://127.0.0.1:8792/#台词tab`）。
> 独立的 `export/script_viewer/index.html` 已降级为**脚本 tab 的 iframe 源**，不再作为入口；
> `rdr2_script_viewer.py --open` 只用于调试。深链：`#script?beat=<beat>`、`#graph?beat=<beat>&mode=multism`、
> `#speech?beat=<beat>`。

## 1. 启动

```powershell
cd D:\BrainMaker\大镖客2解包分析
python -X utf8 tools\rdr2_event_studio.py --open
# 或指定端口
python -X utf8 tools\rdr2_event_studio.py --port 8792
```

启动日志出现 `READY http://127.0.0.1:8792/` 后再打开。首次加载 yldb/OCR 索引约 **10 秒**；
`--skip-dialogue-index` 只用于调页面，**不能**作为最终交付启动方式（台词 tab 会没有数据）。

体检：

```powershell
python -X utf8 tools\_check_event_studio.py --url http://127.0.0.1:8792
python -X utf8 tools\rdr2_state_graph.py --check
python -X utf8 tools\_check_script_viewer.py
```

预期：`=== EVENT STUDIO CHECK: PASS ===`（116 项）、`17 状态 / 25 边 / 3 监视器`、
`12 状态 / 13 边 / 0 监视器`、阅读器 116/119 PASS。

## 2. 四个 tab

### 2.1 台词检索

- 输入中文台词，查它在哪个 `.yldb`、offset、key、英文原文、任务/脚本映射、OCR 来源、音频定位。
- 数据：`export/story/dialogue_chinesesimp.txt`（**317,323 行**）、
  `export/book_all/reference_subtitles.json`（**2,734** 条 OCR）、`export/story/dialogue_audio.json`（**58,975** 条音频）。
- 侧栏：索引统计、示例、范围（全部/字幕库/OCR）、只显示同文、bank、上限。
- 命中卡：中文高亮 / EN / `key` / `offset` / `bank` / 任务映射 / 音频块 / 复制文件路径。
- 这是**必须经服务**的 tab；`file://` 直接打开外壳不会搜索。

### 2.2 脚本解读

- 左源码 / 右同行高度中文注释；116 个事件 + 3 个工具脚本。
- 顶部工作室工具栏的事件选择器 = 统一的 119 行清单（116 事件 + 「非事件脚本」3 个）；
  选择后 iframe 重载 `?embed=1&beat=...`。
- embed 模式隐藏阅读器自己的大标题、事件选择器、`‹ ›`，只保留第二行工具条
  （`↩ 返回 / 搜索 / 只看有注释 / 函数状态 / 字号 / 状态`），避免双 header。
- 阅读器内按 `[` `]` 换事件时，通过 `postMessage` 把当前 beat 同步回工作台；
  工作室顶部的标题、上一个/下一个、状态机 tab 都跟着走。
- 深链：`#script?beat=beat_injured_rider&line=2292`（`line` 会传进 iframe，落到附近有注释的行）。

### 2.3 状态机

- **050 受伤的骑手（截肢男）**：JSON 交互图。
  - 17 状态 / 25 边 / 3 监视器；渲染时收起 3 条 `5/6/18→19` 的边、另加 4 条善后汇合边，
    所以图里是 **26 条路径**（界面写作「25 边（渲染 26）」）。
  - 交互：节点/边类型筛选、搜索（按文本/源码行淡化）、点节点/边看详情（标题、details、源码行）、
    拖动画布、滚轮缩放、`＋/－`、`100%`、`适应窗口`。
  - 默认视图是 **100%**（`k=1`），保证 14px 标题/10.5px 正文可读；`适应窗口` 只作为按钮，
    不把「整张长图缩到 4px」当默认。
- **023 暗巷捅人**：JSON 交互图（2026-11-28 晚补；2026-11-30 重跑，8 机 / 56 节点）。
  - 数据：`export/story/state_graph_023.json`，由 `tools/rdr2_state_graph_023.py` 从源码生成；
    12 状态 / 13 条不同边 / 0 监视器，13 个节点（含 `EXT`），24 次写入（主 switch 19 + 外部 5）。
  - 布局：`rdr2_state_graph.py` 的 `LAYOUTS["beat_dark_alley_stabber"]`，**从 JSON 绘制**，
    不是贴静态图；**主轴 0→1→3→4→14 纵向一列**，7 号分支枢纽在右侧，8–13 在右列；
    边从矩形四边中点出入，主轴边垂直，分支少拐弯；`default_fit=true`，进页面即适应窗口。
    023 是横向宽图，`default_fit=true` 是**明确例外**（050 仍 100%，`100%` 按钮可切回）。
  - 深链：`#graph?beat=beat_dark_alley_stabber`。
- **其余事件**：116 个事件全部有多状态机 JSON（`curated` 114 + 050/023/025 canonical），
  默认都走嵌套视图；旧单机 JSON 与静态 PNG 入口已下线（`JSON` / `静态图` 按钮隐藏，仅服务端调试接口保留）。
- **023 嵌套视图**：`mode=multism`，读 `export/story/state_graph_023_multism.json`。
  根视图默认同屏显示 **根机 M1 + 主事件机 M4**；双击 `4 事件开始`（M1.4）可聚焦 **M4 主事件**，
  `← 返回外层` / ESC 回同屏；工具栏 **`全部机`** 看 7 个 State Machine 总览。M4 在 JSON 里是
  `parent=M1`、`parent_state=4` 的完整子机，不是 M1 的普通节点。
  根视图只显示根机 + 主事件机，**隐藏的子机（如 050 的 M2/M3）连同它们的“M2 在 M1.0 内执行”说明一起收起，
  并把下方的机整体上移**，不会留下空白段；点 `全部机` 恢复原布局。
- **版本口径**：`sm_050.png` 图上写的是 **17 states / 21 edges**，是旧版静态图；
  JSON 是 **25 边 + 3 监视器**，两者不是同一版。050 默认走**嵌套**；旧单机 JSON 只在服务端 `mode=json`
  调试路径保留，页面上的 `mode=json` 深链会被转到嵌套视图。
- 深链：`#graph?beat=beat_injured_rider&node=0&q=医生&fit=1`
  （`node` 选中节点、`q` 填搜索、`fit=1` 进页面即适应窗口）。

#### 2.3.1 023 多状态机 JSON / 嵌套视图（2026-11-28 晚续）

023 除了单变量 `state_graph_023.json`，还加了多状态机文件：

- `export/story/state_graph_023_multism.json`，schema `rdr2-state-graph-multism/v1`；
- **7 个 machine / 35 个节点 / 28 条机内边 / 7 条跨机边**；
- M1=`iLocal_648` 外层阶段机；M4=`iLocal_647` 内层主事件机；
  - `M1.contains = [{"machine":"M4","at_state":"4"}]`
  - `M4.parent = "M1"`、`parent_state = "4"`
- `cross_edges[]` 单独存跨状态机写入，带 `condition` / `source` / `style`（write / call / inferred）；
- `layout` 只存框/节点坐标，语义不依赖坐标。

生成/渲染：

```bash
python -X utf8 tools\rdr2_state_graph_multism_023.py
python -X utf8 tools\rdr2_state_graph_multism.py --json export\story\state_graph_023_multism.json --out _scratch\state_graph_023_multism.svg
```

工作台：

- 状态机 → 023 → 点 **`嵌套`**；
- 根视图 = 根机 M1（默认只显示 M1；`全部机` 看 7 个状态机总览）；
- 双击 **4 事件开始** → M4；`← 返回外层` / ESC；
- API：`/api/graph?beat=beat_dark_alley_stabber&mode=multism`。

**注意**：`export/story/*.json` 在 D 盘 `export/` 下，**不在 git 工作树**；HTML/生成器/渲染器在 `Source/tools/`，当前是未跟踪文件，等用户提交。

#### 2.3.1b 025 瓦伦丁女杀手（2026-11-30 重跑）

- 主步骤 `iLocal_1026`（`func_66` switch L3283）：单机 `state_graph_025.json`，**10 状态 / 10 边**；
  主链 `0→1→2→4→5→8→10→11`，13/14 是清理/善后，另有 9 次外部写入。
- 多状态机 `state_graph_025_multism.json`：**21 机 / 212 节点 / 214 机内边 / 96 跨机记录 / 269 写入**；
  根机 M2 = `iLocal_1027` 外层阶段，`M2.4` 挂 M1 = `iLocal_1026` 主事件机。
  嵌套视图默认同屏显示 **根机 M2 + 主事件机 M1**（M1 是 10 case 主链）；双击 `M2.4` 聚焦 **M1**，
  `← 返回外层`/ESC 回同屏；其余分组（含选择器/计数器，不全是时间 FSM）点 **`全部机`** 查看。
- 反编译缺损：`func_312` 缺一个右花括号（L12977），已记入 `source_ledger.brace_defects`，
  不伪造状态边；119 个 beat 里 47 个有同类括号缺损。
- 缩放：JSON/多机两种矢量图都改 **SVG `viewBox` 缩放**（不再用 CSS `transform: scale`），
  面板内滚轮/按钮放大时文字按矢量重绘；只有「静态图」PNG 模式是位图。
- 生成/渲染：`python -X utf8 tools\rdr2_state_graph_025.py`、
  `python -X utf8 tools\rdr2_state_graph_multism_025.py`；
  工作台需重启后：状态机 → 025 → `JSON` / `嵌套`。
- API：`/api/graph?beat=beat_dead_john&mode=json` / `&mode=multism`。

#### 2.3.2 023 旧静态图口径

116 张 `sm_NNN.png` 是旧批 `make_state_diagrams.py` 用 `beats_dossier_enhanced.json`
的顶层 `states/edges` 画的；上游 `enhance_transitions.py` 为了避免“外部目标被当成 switch case”，
把 `iLocal_647` 指向 8/9/10/11/12/13/14 的边全部过滤掉。于是 023 旧图只剩
**5 状态 / 3 边 + 孤立 7**，看起来“基本是空的”。

023 现在的正规路径是 JSON：

- **源码事实**：`iLocal_647` 写入分两层：主 `switch(iLocal_647)` 内 **19 次赋值**；
  主 switch 外 **5 处外部写入**（L553=7、L708=14、L6475=12、L6523=14、L7084=7），合计 **24 次写入**。
- **JSON**：`tools/rdr2_state_graph_023.py` 生成 `export/story/state_graph_023.json`
  （`rdr2-state-graph/v1`）：**12 状态 / 13 条不同边 / 0 监视器**，
  13 个节点含 `EXT` 外部写入；行号回扫源码，1-based。
- **内容口径**：节点名/边名按《随机事件文档_工作标准》§4.1.1 写成玩法动作，例如
  “女人拦下玩家求助 / 跟她上楼 / 看到尸体 / 她求处理尸体 / 玩家回应她的请求 /
  拒绝或动手 → 她翻脸 / 她掏钱 / 玩家走开 20 米 / 玩家拒绝 / 事件收尾”；
  **不再使用**“赋值目标 / 写入 N 次 / 选 8（×5）/ 分支入口”这类代码机械词。
  `meta.notes` 明确这些剧情语义是**人工解读、非源码枚举**，`source` 字段保留源码行号。
- **渲染**：`rdr2_state_graph.py` 的 `LAYOUTS` 按 `meta.event` 选布局，023 用**纵向主轴**：
  0→1→3→4→14 一列，7 号分支枢纽在右侧、8–13 右列；边从矩形四边中点出入，
  主轴边垂直；EXT→7 走左侧折线、EXT→12 走底部总线，避免穿节点；`default_fit=true`。
- **静态 PNG 只作兜底/存档**：`sm_023.png` 也按 12 状态 / 13 边重绘并同步五份副本；
  三份 `状态图索引.csv` 第 23 行为 `12,13,0→1→3→4→14,5,9`。工作台 023 **不会**再显示静态图。
- **4→14 口径**：不是“她说完就结束”。源码 case 4 在动画事件 `811542464` 触发
  `TASK_FLEE_PED`（她转身跑）或 `func_190()` 演出到逃跑节拍时置 `14`；
  这是“她突然逃跑”的提前收场，正常玩家选择在 case 7。source 保留 `L2387/L2399`。
- 其余事件仍有同类口径差：全量审计 **44/116** 个事件 `base_edge_count > edge_count`，
  例如 001 野兽袭击 16→4、061 私酒营地 25→9、079 公开绞刑 87→17。
  工作台现在会在这些静态图侧栏显示“**数据完整性：源码主状态机有 N 条赋值，旧图只画了 M 条**”，
  不再把旧图当成完整状态机。050 / 023 是 JSON，不受影响。
- 生成/校验 023：
  `python -X utf8 tools\rdr2_state_graph_023.py --check`（只校验）/
  不带参数（写 JSON）；`python -X utf8 tools\rdr2_state_diagram_023.py --check` 校验静态兜底图。

### 2.4 台词一览（2026-12-02 新增）

- 跟着**当前选中事件**走，和「脚本解读 / 状态机」平行；工具栏有同一套事件清单选择器、`‹ ›`、搜索和筛选。
- 一行 = 脚本里一次说话函数调用（`beat_speech_callsites` 口径）。列：行号 / 归属（主角·NPC·参数）/
  中文字幕 / 英文字幕 / 台词名 / 语音（bank#stream）/ 语境 / **说话人 / 角色** / 函数 / 来源。
- **说话人 / 角色**：全部 116 事件都有可读标签，分三档：
  1. **人工**：050 伤者·医生·玩家；025 瓦伦丁女子·警长·玩家；023 凶手·被害者·玩家；
  2. **语音名**：从源码 `AUDIO::SET_AMBIENT_VOICE_NAME` 字面量取模型/音色，映射成类别
     （如 111 马车威胁的 `牧场帮`、`平民`、`志愿者`，见 `_scratch/speech_coverage/build_roles.py`）；
  3. **序号**：没有语音名的事件按 NPC 出现顺序编号 `NPC 1…`，标签带「序号」，只表示“不是同一个人”。
  第二行淡色显示原始表达式（`uLocal_860[0]`）。
- **播放**：语音列每行一个 `▶`，服务端按调用点解码该条语音（优先 AWC 文件 + 流号现场解码，
  其次 yldb key 的精确音频），播完自动复位；再点同一行可暂停。
- **状态机节点**：按源码 `case` 段包含关系算——调用行落在某机的 case 段内就标 `M8.2 翻脸…`；
  helper 里的调用会列出所有调用它的状态（第一个最内层，`+N` 是其余候选，悬浮看全，`（调用）` 表示经调用图上溯）。
  拿不到节点的标 `—`（全量 0.7%）。数据 `_scratch/speech_coverage/node_map.json`，生成器 `build_node_map.py`。
- 侧栏：调用点、可定名、主角、NPC、有语音、有中文字幕 六个计数 + 语音/字幕两条覆盖条 + 来源计数。
- 交互：点**行号**跳到脚本 tab 对应行（`#script?beat=…`，iframe 带 `line=`）；点一行展开详情
  （分支、语音参数、全部候选台词名、语音行名、语音包、字幕键、相似度、分类）；再点收起。
- 筛选：全部 / 主角 / NPC / 有字幕 / 无字幕 / 有音频；搜索支持台词名、中文、英文、函数名、行号。`[` `]` 换事件。
- 口径：
  - **分母 = 可定名调用**（解析器能静态解析出 speech name 的调用）。
  - 名字由 `func_180(…)` 这类运行期选择器/枚举、或 `func_338("…")` 这类条件拼接构造器决定的调用仍计入「调用点」，
    台词名列显示源码表达式（未定名），**不进**字幕/语音分母。
  - 来源四档：`逐条实证`（050/025/023，ASR 逐条对 yldb）> `映射直出`（`dialogue_audio_exact` 精确映射）
    > `PEDS 映射` > `ASR 补匹配`（2026-12-02 对 S_RE 流新跑 Whisper 后匹配）。
- 数据：`export/story/speech_by_beat.json`（2.36 MB，116 事件 / 5,604 调用点），
  由 `_scratch/speech_coverage/export_web.py` 从 `coverage2.json` 生成。
- 深链：`#speech?beat=beat_bear_trap&f=zh&q=熊`（`f` = 筛选、`q` = 搜索）。
- **B站核对（2026-12-02）**：工具栏 `B站 PNN` 按钮和摘要里的 `B站 PNN` 链接直跳
  `https://www.bilibili.com/video/BV1UP4y1a7Yg/?p=NN`；同一 beat 有多分P时全部列出
  （050 = P28/P47，108 = P30/P65/P66），视频未覆盖的 beat 显示「未覆盖」。
  对照表 `tools/rdr2_video_map.py`（144 行，2026-12-02 人工核对；141 个 beat 片段 / 3 个非事件）。
  台词检索的 OCR 命中卡片也把 `P` 号做成 B 站分P链接，脚本名同时按这张表覆盖旧
  `视频标题对照.csv` 的错位。
- 具体数字与证据等级见工作簿 `大镖客2随机事件分析/03_成品/RDR2随机事件_台词调用与字幕语音覆盖.xlsx`
  （同源数据，口径一致）。

### 2.5 节点表演面板（2026-12-02）

- 状态机 tab **单击任意节点** → 右侧展开面板（点其他节点更新；`×` / `ESC` / 点画布空白关闭）。
  面板是**右侧独立一列**，打开时画布自动缩窄并重新适配，不覆盖节点；画布任意位置（包括从节点上开始）
  都能拖动平移，拖动超过 3px 不会误触节点点击。**116 个事件现在全部走多状态机视图**；旧单机 JSON 入口已下线——即使旧深链带 `mode=json`，也会转到嵌套视图。
  服务端仍保留 `mode=json` 供调试，单机 JSON 的节点 id 与多状态机按重合度对上
  （050/023→`M4`），面板里仍显示 `M4.1` 这样的机.节点编号。
- 三块内容：
  1. **台词**：该状态映射到的调用点（来自台词一览的节点归属），带角色、中文/英文、`▶` 播放；
     未定名的显示源码表达式，不冒充字幕。
  2. **表演 / 动作**：扫描该 `case` 段以及被它调用的 helper（最多 3 层）里的 `TASK_*` / `PLAY_*ANIM*` 调用；
     **主文案优先用阅读器的逐行解析注释**（`export/script_viewer/data/<beat>.js` 的 `notes`，
     如 L7268 →“系统让他转头看向对方，保持 7.5 秒”），没有注释才退回 API 中文名 + 一句解释；
     **参数里的实体换成角色名/变量别名**（`uLocal_860[0]`→伤者（骑手）、`Global_35`→玩家）；
     `TASK_PLAY_ANIM` 这类还会把 dict/clip 变量回溯到源码赋值，显示**实际动画名**
     （如 `script_re@injured_rider / idle_01`），不再只写“播放动画”。
     原始 `TASK_*` 与小字参数只作核对用，不再当主文案。未收录的 API 按英文名直译并标“未人工释义”。
  3. **节点说明**：状态机 JSON 的 `details`（人写的演出步骤）。
- 接口：`GET /api/graph/node?beat=<beat>&m=<M8>&n=<2>`。
- 口径：动作是**静态扫描**，不是运行时回放；只算该节点 case 段及其 callee，别的事件机/全局工具里的 TASK 不会混进来。

## 3. 统一布局

- 一个 `header.appbar`：品牌「RDR2 随机事件工坊 / RANDOM EVENT STUDIO」+ 四 tab + 右侧全局统计；
  四个 tab 共用同一套 `:root` 颜色/字体/圆角/边框。
- 每个 tab 都是 `toolbar（48px）+ pane-body`；有侧栏的 tab 统一 300px 宽、同一底色/边框。
- 脚本 tab 内层 iframe 的二次工具栏高 40px、与外壳同色，不出现第二个品牌标题。
- 状态机 JSON 图是深色主题 SVG；静态 PNG 兜底保留纸色（作为「成品图」文档，而不是切回旧 viewer 的亮色页面）。

## 4. 服务端接口

| 路径 | 作用 |
|---|---|
| `GET /` | 工作台外壳（读 `tools/rdr2_event_studio_shell.html`，`no-store`） |
| `GET /api/health` | 事件数 / yldb / OCR / banks / task banks / 音频 / JSON 图 / 静态图 / shell 哈希 |
| `GET /api/events` | 116 事件（含 `has_json` / `has_png` / 行数 / 人工条数）+ 3 工具脚本 |
| `GET /api/graph?beat=` | `mode=json`（050/023，带 `data` + `svg`）/ `mode=png`（114 个）/ `mode=none`（工具脚本） |
| `GET /api/speech?beat=` | 台词一览：该事件的 计数（total/named/player/npc/param/audio_stream/zh/…）+ 角色表 + 逐调用点（2026-12-02） |
| `GET /api/video?beat=` | 该 beat 的 B 站分P（`page/title/relation/confidence/url`），2026-12-02 |
| `GET /api/speech/audio?beat=&i=` | 按调用点解码语音：AWC 文件+流号 / yldb key 精确音频；返回 `/audio/*.wav` |
| `GET /api/dialogue/search?q=&bank=&exact=&source=&limit=` | 台词检索 |
| `GET /api/dialogue/stats` / `/api/dialogue/audio` | 索引统计 / 音频定位 |
| `GET /script/*` | 阅读器静态（`index.html`、`manifest.js`、`data/*.js`） |
| `GET /graph/png/sm_NNN.png` | 只允许 `sm_001..116.png`；`sm_999.png` → 404，`../` → 403 |

只绑 `127.0.0.1`。`/graph/` 不再暴露整个 `_scratch` 目录，避免把 `node_modules` 之类带出去。

## 5. 数据与耐久性

| 数据 | 位置 | 说明 |
|---|---|---|
| 阅读器 | `export/script_viewer/` | 119 个 `data/*.js`（约 137.6 MB），按事件懒加载 |
| 050 状态机 JSON（编辑稿） | `_scratch/state_graphs_20261127/state_graph.json` | 050 的语义真身；不写坐标 |
| 050 状态机 JSON（耐久副本） | `export/story/state_graph_050.json` | 服务启动时自动同步；`_scratch` 被清后仍可跑 |
| 023 状态机 JSON | `export/story/state_graph_023.json` | `tools/rdr2_state_graph_023.py` 从源码生成；12 状态 / 13 边 |
| 状态机 SVG | `_scratch/.../fig_6_10_rules_dark.svg` | 050 的 `rdr2_state_graph.py --theme dark` 产物；023 由服务端按 JSON 现渲染 |
| 静态状态图 | `大镖客2随机事件分析/03_成品/状态图/sm_001..116.png` | 成品图，116/116；050/023 只作兜底 |
| 台词一览 | `export/story/speech_by_beat.json` | 116 事件 / 5,604 调用点 / 每事件计数；服务端按 mtime 缓存，**不是** `_scratch` 依赖 |

## 6. 已知边界

1. **050 / 023 有 JSON 状态机**；其余 114 个事件是静态 PNG，不能筛选/点节点看源码行。
2. 状态机布局是按事件配置的（`rdr2_state_graph.LAYOUTS` 里的 050/023），
   **不是**通用自动布局引擎；新增 JSON 事件要补一份 `POS`/边路由配置。
3. 脚本 tab 复用现有阅读器（iframe），不是把阅读器 JS 重写进外壳；`embed=1` 负责去掉重复 chrome。
4. 台词 tab 必须经本地服务；单文件 `file://` 打开没有 `/api`。
5. 静态图 `sm_050.png` 是旧版 21 边口径，不要和 JSON 的 25 边混用；
   `sm_023.png` 已按 12 状态 / 13 边重绘，但工作台 023 默认走 JSON，静态图只作兜底/存档。
6. 工作台没有把 116 个事件的 data JS 预加载；首屏只加载当前 beat。
7. 台词一览的**字幕/语音覆盖率按「可定名调用」算**；运行期定名的调用只进「调用点」计数。
   全量 5,604 调用点里 1,623 个是运行期定名（名字由 `func_338("ILO_POS_ALT")` 这类条件字符串拼接器、
   或 `func_180(73)` 这类嵌套 if 选择器在运行时决定），所以这些事件的覆盖率分母会明显小于「调用点」。
   台词名一栏显示源码表达式；可用「未定名」筛选。

### 6.1 旧入口保留（不冲突）

统一工作台是 HTML 入口；下面这些旧入口**仍然可用**，只是不再是主入口：

| 旧入口 | 状态 |
|---|---|
| `tools/dialogue_server.py` + `dialogue_search_shell.html`（8790） | 保留，台词 tab 的独立版；页面副本 `export/dialogue_search/index.html` 仍是副本 |
| `tools/dialogue_gui.py`（Tkinter） | 保留，离线桌面版；不需要浏览器/服务，功能与台词 tab 同源 |
| `export/script_viewer/index.html` | 保留，单文件 `file://` 可开；工作台脚本 tab 就是嵌入它 |
| `_scratch/state_graphs_20261127/viewer/index.html` | 旧亮色 viewer，保留作对照；工作台状态机 tab 用 `rdr2_state_graph.py` 的暗色 SVG |

> 用户要“统一入口”时只认 `http://127.0.0.1:8792/`；旧入口用于回归/离线兜底，不要并行宣传成主入口。

## 7. 相关文件 / 提交

新增（**未提交，由用户用 `git_gui.py` 提交**）：

- `tools/rdr2_event_studio.py`
- `tools/rdr2_event_studio_shell.html`
- `tools/build_dialogue_attribution.py`（2026-11-30 新增：台词归属 + 精确音频索引）
- `tools/_check_dialogue_lookup.py`（2026-11-30 新增：台词检索闸门）
- `tools/rdr2_state_graph.py`
- `tools/rdr2_state_diagram_023.py`（023 静态兜底图）
- `tools/rdr2_state_graph_023.py`（023 JSON 生成）
- `tools/rdr2_video_map.py`（145P 视频 → beat 修正表，2026-12-02）
- `tools/_check_event_studio.py`
- `docs/任务与剧情/RDR2_随机事件工作台.md`（本文）

修改：

- `tools/rdr2_event_studio.py`（2026-12-02：新增 `/api/speech` + `speech_payload`；`/api/video` + B站分P）
- `tools/rdr2_event_studio_shell.html`（2026-12-02：新增「台词一览」tab 与表格/筛选/详情/跳行；
  台词一览 `B站核对` 按钮 + 摘要分P链接；台词检索 OCR 的 `P` 号可点开 B 站）
- `tools/find_dialogue.py`（2026-12-02：OCR 命中行的脚本名按 `rdr2_video_map.py` 覆盖旧错位表）
- `tools/rdr2_script_viewer_shell.html`（`?embed=1` + `postMessage`）
- `tools/README.md`（登记 4 个新文件）
- `docs/任务与剧情/RDR2_随机事件分析_总览与交付.md`（新增工作台一节）
- `docs/任务与剧情/RDR2_随机事件_注释整改交接_20261128.md`（交接摘要）

产物（不进 git）：`export/script_viewer/`、`export/story/state_graph_050.json`、
`_scratch/studio_20261128/` 截图、`_logs/event_studio*.log`。

## 8. 台词检索升级：中文 → 英文 + 事件/任务 + 精确音频（2026-11-30）

### 8.1 新增能力

- **中文 → 英文**：沿用 yldb 的 key/hash 反查；命中卡显示 `EN` 行。
- **所属随机事件**：050/023/025 的台词按 `sub_key` 归到事件，显示 `050 截肢男 / 023 暗巷捅人 / 025 死去的约翰` + context + 脚本行 + 阶段。
- **整库归属**：`reir_rider.yldb` / `redj_woman1.yldb` 这类**事件专属语音库**，整库所有行都归到对应事件；这样“没进调用点表的备用/未触发行”也不会显示成“无任务映射”。
- **所属任务（全 bank）**：不只 `missions_story.csv`，还加载 `dialogue_bank_map.csv` / `mission_dialogue_index.csv` 的全部 302 个 audio bank；`PHM5` 这种 `UNMATCHED_AUD` 也会显示 `PHM5 · 未收录任务`；`<mission_id>.yldb` 目标/UI 库（如 `wnt1.yldb` / `rbt23.yldb`）按 bank 名整库归到任务。
- **语音库标签**：没有任务/事件的 ped/ambient 行显示 `语音库`（如“成年女性 平民·贫民·白人·避让”），不再显示“无任务映射”。
- **精确 key/EN**：`line_info()` 优先用 `dump_offset+16` 的 keymap，短标签/重复文本不再错 key。
- **所属任务（对话前缀）**：对话台词按 `speech_name` 前缀（如 `BRT3_...` → `BRT3`）匹配 `missions_story.csv`，显示任务名 + 章节；同时保留原 bank→任务映射。
- **任务音频（全量桥接）**：AWC stream ID = `joaat(<line_id>_01) & 0x1FFFFFFF`。全量扫 3,788 个 AWC bank / 112,231 个 stream，**38,040 条任务台词**命中（唯一 38,023 条）；PHM5、BRT3 已验证音频内容。
- **ASR 文本匹配音频**：非调用点/备用行，用 yldb 文本与事件 ASR 转写做相似匹配，找到同一句的 stream；卡片会明确标 `ASR 匹配` + ASR 原文 + 相似度，不和“调用点精确 stream”混为一谈。
- **无精确音频时**：任务台词显示 `wave / 说话人 / 语音包 / 条目` 元数据，并明确写“仅语音包定位”；不再伪造可播文件。

### 8.2 数据文件

| 文件 | 内容 |
|---|---|
| `export/story/dialogue_attribution.json` | `key -> {events, missions, conversation}`；75,503 个 key（348 个事件 key、55,051 个任务 key） |
| `export/story/dialogue_audio_exact.json` | `key -> {awc, stream, line_name, beat, context}`；38,345 个可播 key（事件 237 + 任务 38,023 + 0867 等 bank ASR） |
| `export/story/bank_audio_asr/*.json` | 逐 bank 的 AWC ASR 音频缓存（`build_bank_asr_audio_all.py`；服务端动态读取） |
| `export/story/dialogue_audio_mission.csv` | 任务台词逐句音频：key / line_id / speech_name / bank / stream / match_name / hits |
| `export/story/awc_stream_index.json` | 全量 AWC 反查索引：`sid29 -> [[bank, stream], ...]`；**4,383 bank / 115,754 stream（已含 PEDS）** |
| `export/story/dialogue_audio_asr.csv` | ASR 文本匹配明细：key / bank / stream / ASR / score / ratio / suffix |
| `export/story/dialogue_audio.json` | 旧的任务台词语音包定位（58,975 条，仅元数据） |

生成：`python -X utf8 tools\build_asr_audio_matches.py` → `python -X utf8 tools\build_awc_stream_index.py` → `python -X utf8 tools\build_dialogue_attribution.py`。

### 8.3 服务端接口变化

- `GET /api/dialogue/search` 的每条 yldb 命中新增 `events` / `missions` / `conversation`；`audio` 优先精确 stream。
- 新增 `GET /audio/<key>.wav`：按需用 `vgmstream-cli` 解码 AWC stream，返回 `audio/wav`；只允许读取 `export/dialogue_search/audio` 与 `export/story/audio`。
- `dialogue_server.py`（8790 独立版）同步支持 `events/missions` 与精确音频。

### 8.4 验收

```powershell
python -X utf8 tools\_check_dialogue_lookup.py --url http://127.0.0.1:8792
```

六条固定用例：

| 中文 | key | 事件/任务 | 音频 |
|---|---|---|---|
| 我的胳膊 | `0x511BB0E5` | 050 截肢男 / `MY_ARM` | 4.43 s WAV |
| 你们男人都一个样 | `0xA626C4CF` | 025 死去的约翰 / `RE_DJ_VAL_V1_AGGRO` | 1.47 s WAV |
| 谁来救救我 | `0xCEC182AC` | 023 暗巷捅人 / `HELP` | 1.40 s WAV |
| 嘿，先生（用户截图行） | `0xD2617374` | 025 死去的约翰 / 整库归属 | 3.73 s WAV（ASR 匹配 `0x71165FFF #29`） |
| 把你找到的东西…（PHM5） | `0xA3CD7ACD` | PHM5 · 未收录任务 | **2.82 s WAV**（`PRHM5_BOAA_01` → `SS_NZ/0xB40C3D10 #81`） |
| 我发誓…（BRT3） | `0xAF3552EC` | BRT3 古恨今仇 | 2.99 s WAV（`BRT3_BJAB_01` → `SS_AM/0xFCD4EAB3 #169`） |

预期最后一行：`DIALOGUE LOOKUP: PASS`。

### 8.5 已知边界

- 任务目标/UI 库（`<mission_id>.yldb`）已按 bank 名整库补归属；`wnt1` / `brt3` / `rbt23` 已验证。
- 短标签/重复文本已改用 `dump_offset+16` 定位；`rmayr.yldb 00002690` 现在 key `0x134D281D` / `Jean Marc`（原 `data.find` 会串到 `0x2650`）。
- PEDS 已加入 AWC 索引（4,383 bank / 115,754 stream）；但 **567 个 ped 库仍需逐库 ASR**。`build_all_ped_asr.py` 正在后台批量跑，`bank_audio_asr/<bank>.json` 生成后服务端动态可播；未生成的库仍会显示“无音频定位”，不伪造。
- 事件音频 **237 个 key**：154 个调用点精确 + 107 个 ASR 文本匹配；ASR 匹配是推断（带 ASR 原文和相似度）。
- 任务音频 **38,023 条**：`<line_id>_01` 哈希唯一命中；PHM5/BRT3/0867 已用 Whisper 复核。
- 中文检索是子串匹配，不做分词/拼音；长句建议只输入关键词。
- 事件归属按 `sub_key` 精确匹配；事件专属 bank（`reir_rider` / `redj_woman1`）按整库归属，共享 bank（`john_player` / `arthur`）不做整库归属。

