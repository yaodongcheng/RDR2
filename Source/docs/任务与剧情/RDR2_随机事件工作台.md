# RDR2 随机事件工作台（三 tab 统一入口）

> 2026-11-28 新增。把原先三个分散入口合成**一个本地服务 + 一个页面 + 三个 tab**：
>
> | tab | 原入口 | 技术形态 |
> |---|---|---|
> | 台词检索 | `tools/dialogue_server.py` + `dialogue_search_shell.html` | Python 服务 + HTML |
> | 脚本解读 | `tools/rdr2_script_viewer.py` + `rdr2_script_viewer_shell.html` | 纯静态 HTML（iframe 嵌入） |
> | 状态机 | `_scratch/state_graphs_20261127/viewer/index.html` + `state_graph.json` | JSON + SVG |
>
> 入口：`tools/rdr2_event_studio.py`；页面真身：`tools/rdr2_event_studio_shell.html`。
> 只监听 `127.0.0.1`，默认端口 **8792**。
>
> 🔴 **唯一用户入口就是这个三合一工作台**（`http://127.0.0.1:8792/#台词tab`）。
> 独立的 `export/script_viewer/index.html` 已降级为**脚本 tab 的 iframe 源**，不再作为入口；
> `rdr2_script_viewer.py --open` 只用于调试。深链：`#script?beat=<beat>`、`#graph?beat=<beat>&mode=multism`。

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

## 2. 三个 tab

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
- **其余 113 个事件**：没有 JSON，显示 `大镖客2随机事件分析/03_成品/状态图/sm_NNN.png`
  （116/116 齐全），在深色舞台上以纸色「成品图」卡片呈现，并明确标注「静态 PNG」。
- **渲染切换**：状态机工具栏有 `JSON | 静态图 | 嵌套` 段控件。050 / 023 / 025 三套都有；
  其余 113 个事件只有静态图，`JSON` / `嵌套` disabled。
  切到静态图时侧栏会提示“该事件也有 JSON 交互图”，并对旧批图显示数据完整性警告
  （050 旧图 21 边、023 静态兜底 12 边）。
- **023 嵌套视图**：`mode=multism`，读 `export/story/state_graph_023_multism.json`。
  根视图默认同屏显示 **根机 M1 + 主事件机 M4**；双击 `4 事件开始`（M1.4）可聚焦 **M4 主事件**，
  `← 返回外层` / ESC 回同屏；工具栏 **`全部机`** 看 7 个 State Machine 总览。M4 在 JSON 里是
  `parent=M1`、`parent_state=4` 的完整子机，不是 M1 的普通节点。
- **版本口径**：`sm_050.png` 图上写的是 **17 states / 21 edges**，是旧版静态图；
  JSON 是 **25 边 + 3 监视器**，两者不是同一版。050 默认永远走 JSON，静态图只在 JSON 缺失的兜底路径出现。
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

## 3. 统一布局

- 一个 `header.appbar`：品牌「RDR2 随机事件工坊 / RANDOM EVENT STUDIO」+ 三 tab + 右侧全局统计；
  三个 tab 共用同一套 `:root` 颜色/字体/圆角/边框。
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

## 6. 已知边界

1. **050 / 023 有 JSON 状态机**；其余 114 个事件是静态 PNG，不能筛选/点节点看源码行。
2. 状态机布局是按事件配置的（`rdr2_state_graph.LAYOUTS` 里的 050/023），
   **不是**通用自动布局引擎；新增 JSON 事件要补一份 `POS`/边路由配置。
3. 脚本 tab 复用现有阅读器（iframe），不是把阅读器 JS 重写进外壳；`embed=1` 负责去掉重复 chrome。
4. 台词 tab 必须经本地服务；单文件 `file://` 打开没有 `/api`。
5. 静态图 `sm_050.png` 是旧版 21 边口径，不要和 JSON 的 25 边混用；
   `sm_023.png` 已按 12 状态 / 13 边重绘，但工作台 023 默认走 JSON，静态图只作兜底/存档。
6. 工作台没有把 116 个事件的 data JS 预加载；首屏只加载当前 beat。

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
- `tools/_check_event_studio.py`
- `docs/任务与剧情/RDR2_随机事件工作台.md`（本文）

修改：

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

