# tools 脚本索引

> 🔴 **改分类前先读** [`docs/格式与资产/分类体系与判定规则.md`](../docs/格式与资产/分类体系与判定规则.md)（21 类 / 判定顺序 / 名字·几何·贴图三种来源 / 纠错清单 / 已验证的坑）。

## 🔴 RDR2 两层材质（2026-11-01 落地；规则见 `docs/格式与资产/RDR2_贴图分层与两层材质.md`）

- **现象**：区域 #20 的 `new_pie_03_dockmed3`（以及一批码头/墙体）在 Material Preview 里**整块黑**。
- **主因（不是"只导了第 0 层"）**：贴图池的 PNG 被**缩图缩黑** —— PIL 12 对 RGBA 做 `resize`
  是按 alpha 预乘的重采样，alpha 稀疏的贴图 RGB 会被乘暗。
  实测 `nbx_wall_woodplank_11long_rotted_ab`：源 0.30 → 池子里 0.034。
  修法 = `ytd_to_png.resize_max()`（**RGB 与 alpha 分开缩**、等比、不再拉成正方形）。
- **次因**：`standard_2lyr*` 是两层 + 控制图，旧管线只取 `lyr0diffusetex`。
- **落地**：`tex_slots.pick_layers/mask_channel`（取图与遮罩通道）、`extract_slot_textures`
  四段式扩出 `lyr`（`[l1, ctrl, dirt, nrm2, ma2]`，与 `s`/`st` 等长同序）、
  `mat_rdr2` 按 `mix(lyr0, lyr1, w)` 建节点、`blender_continent --lyr on|off`、`relink_materials --lyr on|off`。
- **配套**：`refresh_tex_pool.py`（新）—— 把池子里的 PNG 按当前源重解（同名覆盖，tex id 不变）。
- **不要**再用「按贴图平均色/名字猜」的 fallback 绕；调色板（`*_pal`）只抽取、暂不参与材质
  （语义要配逐顶点 COLOR0，未验证；直接乘会把木板染绿）。

> 按职责分类。所有脚本从项目根目录运行：`uv run python tools/<脚本>.py`
> 脚本之间用 `sys.path.insert(0, tools)` + `import 模块名` 互相引用，**不要移动文件**。

## 据点分级 / 场景划分（2026-11-08 从 `_scratch\settlement_plan\` 归位，13 个）

> **数据仍在** `D:\BrainMaker\大镖客2解包分析\_scratch\settlement_plan\`（`scene_specs.json` / `settlements_p.json` /
> `bubbles.json` / 计划 CSV / 分区图）—— 脚本里用绝对常量 `BASE` 指过去，移动后指向不变、无需改代码。
> 规格与口径见 [`docs/世界与地编/RDR2_据点分级与场景边界方案.md`](../docs/世界与地编/RDR2_据点分级与场景边界方案.md)。

- `build_scene_division.py` **✅ 现行唯一入口**：据点计划 CSV / 水网掩码 / 地图框 → 算 P/T/W/O →
  写 `scene_specs.json` / `settlements_p.json` / `bubbles.json` / `scene_division_check.json` / `docs\世界与地编\scene_list.csv`。
  末行必须 `PASS`。2026-11-08 实测重跑 = 与 git 版**逐字节一致**（瓜玛那行的定案值原先靠手改 CSV 补，
  已在这次归位时挪进生成器，否则重跑会把它清空）。
- `build_settlement_map.py` **✅ 现行**：生成 `docs\世界与地编\regions_viewer.html`（含编辑模式；页面导出的
  `scene_overrides.json` 由上一个脚本应用）。
- `autofix_gaps.py` 自动补缝（把 ≤300 m 的窄缝用边延伸补掉；**用前先备份 overrides**）。
- `build_plan.py` **上游**：产出 `settlements_plan.csv` / `wild_anchors.csv`（上面入口脚本的输入）+ 三张总图。
- 🪦 已被 `build_scene_division.py` 取代（文档已标注，只在复现旧结论时才跑）：`build_polygons.py` /
  `clip_data.py` / `build_rects.py` / `build_bubbles.py` / `build_regions_viewer.py`（运行即退出）。
- 早期阶段的一次性步骤（现行链不调用）：`build_viewer.py`（旧查看器页面）· `build_region_merge.py`
  （44 块领地合并成 22 区域）· `build_sdn_crop.py`（圣丹尼斯特写图）· `update_doc_table.py`（回写文档表格）。
- ⚠️ **同名陷阱**：本目录原有的 `build_regions.py` 是「批量生成区域裁剪 **blend**」的驱动，与
  `build_region_merge.py`（44 块领地 → 22 区域）**不是一件事**，别搞混。

## 槽位三贴图：漫反射 + 法线 + 高光（2026-10-30 新增，5 个）

> 背景见 `docs/格式与资产/README_贴图与材质管线.md` §11.4。一句话：
> 模型库以前**每个子网格只存一个 texId**，法线/高光在写库时被丢掉；这五个文件把它补回来。

- `extract_slot_textures.py`  **主工具**，四段式（可中断续跑）：
  `--stage parse`（16 进程解析 5.5 万源 `.ydr/.yft`，实测 3.6 分钟）
  → `--stage bind`（对 `s` 做 vc/ic + albedo 名字三重校验）
  → `--stage decode`（14 进程解 `_nm`/`_ma` 进 `tex/`，池 12,214→27,057）
  → `--stage apply`（回写 `index.json` 的 `st`；`.mdl` 不动；先自动备份）
  **2026-11-01 扩展**：同一趟还收 `l1/ct/dt/nm2/ma2/pl`（两层 + 控制图 + 土 + 调色板），
  回写 `models[h].lyr`，并给遮罩贴图打 `tex[i].ch`（方差最大的通道）。
- `tex_slots.py`  源侧取图规则（**按 albedo 图层配对** `normal_layerN` / `material_layerN`）。
  注意 `export_sdn_gltf.ROLE_MATERIAL` **不含** `material_layerN`，别照抄那份常量。
  `pick_layers()` 取两层那套、`mask_channel()/alpha_std()` 定遮罩通道
- `mat_rdr2.py`  Blender 节点图（albedo→BaseColor、`_nm`→NormalMap、`_ma`→SeparateColor→
  Metallic/Roughness；两层时按 `mix(lyr0, lyr1, w)` 同步混颜色/法线/ORM）。
  `blender_continent._mat_for()` 与 `relink_materials.py` 共用这一份
- `refresh_tex_pool.py`  **贴图池刷新**（2026-11-01 新）：按当前源 ytd 重解池里的 PNG，
  同名同路径覆盖（tex id 不变），顺带修「RGBA 缩放按 alpha 预乘 → 图被缩黑」与「非方形被拉变形」。
  `--dry` 只统计；判据 = 32×32 平均绝对差 > 0.02 或尺寸不同才重写
- `audit_three_maps.py`  **不开 Blender** 的三贴图覆盖审计（槽位级 + 实例加权 + 池子分 role）
- `audit_two_layers.py`  **不开 Blender** 的两层体检：`models[h].lyr` 覆盖、权重来源分布
  （`ctrl.R/G/B/A` / `l1.alpha` / 无权重）、引用到的 id 在池子里都有 PNG。
  `--hash 0x…` 只看一个模型（会列出它的 5 个层 id 对应贴图名）
- `render_material_ab.py`  同机位 Eevee A/B 出图（`_on.png` 带三贴图 / `_off.png` 断掉法线与 ORM），
  用于肉眼验收 —— Workbench 只有 `diffuse_color`，**看不到法线**

> 配套改动（非新增文件）：`blender_continent.py`（`_mat_for` 收三个 id、`load_model_mesh` 读 `st`、
> `VERIFY` 多打一行 `TMAPS`）、`relink_materials.py`（重写成走 `mat_rdr2`）、
> `write_manifest.py`（`alb_` 名字可带 `__nm_`/`__ma_` 后缀、新增 `tn`/`tm` 字段）、
> `manifest_from_jsonl.py`（汇总加 `with_normal_objects` 等四项）、`export_sdn_props2.py`
> （`.yft` 的 geom 也带 `ntex`/`mtex`）。

## 交付包 FBX 导出（2026-11-08 新增，2 个 · 用户裁定「角色和模型只认 FBX」）

> 背景见 `docs/README_骑砍2交接.md` §0.5.3。旧的第一版模型是自写 ASCII `.trf`（单档 LOD0）、
> 角色是 GLB、武器道具是 glTF；这一版全部改出 **FBX**（体积约 1/3~1/4，走编辑器标准导入路径）。

- `export_rdr2_fbx.py`          **模型**（`.mdl` RMDL1 → FBX）。`--set import|extra` 选清单与目录，
  `--limit` 抽样、`--overwrite` 重出；**可续跑**（默认跳过已存在的 `.fbx`）；
  跑完把 `fbx`/`fbx_bytes` 两列写回 `manifests/models_export*.csv`（只加列，不动旧列）。
  Z-up、米；材质名 = albedo 贴图名；**不嵌贴图**（贴图在 `deliverable/textures/`，按材质名接）。
- `export_rdr2_fbx_assets.py`    **角色 / 武器 / 道具**（GLB / glTF → FBX）。`--mode characters|weapons|items`；
  贴图**内嵌**（自包含）。⚠️ glTF 的内嵌贴图没有磁盘路径，FBX 导出器会静默跳过 ⇒ 脚本先
  `materialize_images()` 落成真实 PNG 再导；判据 = 导出后 FBX 里 `PNG` 签名数 > 0。
  角色**不绑骨架、不重定向**（源 GLB 本来就没有骨架，只有顶点蒙皮权重）。

- `_check_rdr2_fbx.py`          **只读校验**：把 FBX 导回 Blender，对 `.mdl` 头逐位比
  面数 / 包围盒 / 材质名。用法 `blender -b --factory-startup -P tools/_check_rdr2_fbx.py -- --set import --sample 40`

## 整块大陆 / Blender 装配（23 个）

- `blender_add_props.py`
- `blender_add_train_peds.py`
- `blender_add_trolley.py`
- `blender_assemble_sdn.py`
- `blender_bind_player_walk.py`
- `extract_class_blend.py`  **按分类从大陆 blend 抽一个子集另存**（2026-11-01 建、11-03 归位）。
  按当前 `class_rules` 重新判定名字（不信 blend 里的旧集合），删其它集合 + `orphans_purge` 批量清；
  默认 `--keep lod,terrain_lod`。产物 = `deliverable/blender/continent/continent_lod_split_v23.blend`
  （抽出来是 `ONLY_lod_远景碎片` 2,261 + `ONLY_terrain_lod_地形远景块` 31；再经 backfill + split + group
  三步后是 2,324 + 31，见下三条）。🔴 保存前会把贴图相对路径按新目录重算（不重算 = 搬目录后 761 张全失效，已实测）。
- `backfill_lod_blend.py`  **补回 v23 之后区域新增的远景碎片**（2026-11-04）。
  v23 抽出的 blend 缺 57 条（`S_dewclm` 27 / `S_hso` 15 / `S_sha` 15，全在 `wild2000_04_02` / `03_02`）；
  按 `lod_fragments.csv` 求差集 → 从 `regions/18_*.blend` / `19_*.blend` 用
  `bpy.data.libraries.load(link=False)` 按对象名追加，挂回父集合。
  区域 blend 与 continent/ 同在 `deliverable/blender/` 下一层深，贴图相对路径天然一致，不用重算。
- `group_lod_blend.py`  **把远景碎片按片区拆成子集合**（2026-11-04）。
  读 `lod_fragments.csv` + `lod_groups.json`，按 `(hash, x, y, z)`（0.1 m）匹配；
  **拆分件优先按 `part_key` 匹配**（同一个整块切出的部件位置/哈希都相同，坐标匹配区分不了）；
  在 `ONLY_lod_远景碎片` 下建 `S_<据点>_<中文名>` / `W_<野地>` / `G_<瓜玛>` / `M_跨据点区块` / `X_未匹配_N`
  子集合；幂等（重跑先删自己的前缀集合），存回原文件。验收看日志 `VERDICT`。
- `blender_continent.py`  主装配。关键参数：`--only-tile <id>`（分区）、`--no-pad`（POI 用）、
  `--no-conj-quat`（回退旋向，仅对照）、**`--rails`（铁路豁免剔除规则；不加会丢 1,024/1,359 件铁路）**
- `build_regions.py`  区域批量驱动（规格 = `docs/TODO.md` §4）：读 `regions_support/region_list.csv`，
  逐块跑 `blender_continent --only-tile ... --full --no-water --corrections` → 清单归位到
  `regions_support/<编号>_<tile>/` → `_check_region.py` 对账 → 更新 status；**FAIL 即停**、一次只跑一个 Blender
- `blender_diag_bind.py`
- `blender_preview_gltf.py`
- `blender_rebuild_ground.py`
- `blender_render_blend.py`
- `blender_render_interiors.py`
- `blender_setup_sky.py`
- `build_continent_index.py`
- `build_water_level.py`
- `build_world_ground.py`
- `combine_ground.py`
- `fill_terrain_color_from_map.py`  地形彩图空洞补全（2026-11-02）。⚠️ **先看这条**：
  **框外两角（NW/SE）的真实数据早就有了** —— `export/world/world_ground_final_out.png`
  （`build_outskirts_ground.py` 读游戏 `terrain/outskirts/out_*.rpf` 的外延地形 + 4 m/px 色图，
  再由 `build_final_map_heightmap.py` 塑形）。**彩图补全优先用它，别自造**。
  本工具只在"外延包也没覆盖"的残余小洞上兜底，默认 `--method coarse`
  （照抄 `build_terrain_heightmap` 的 48 m 粗层中位色 + 8 邻域扩散 + 双线性上采样）。
  `nearest` / `terrain` / `map` 是 2026-11-02 试过的三种自造补法，效果不自然，**不要再用**。
- `make_terrain_final.py`  **已停用（2026-11-08）**：`terrain/final/` 已改名 `terrain/scene_native/`
  （只放子场景原生高度），彩图归 `terrain/color_1m.png`（唯一一份）。
  地形交付 = `terrain/stages/`（00_raw 底图 / 01 平整 / 02 刻河）+ `scene_native/`（子场景原生）。
- `make_map_aligned_terrain.py`  **地形对齐到官方地图**（2026-11-02 新）：按
  `地图下载/配准结果.json` 把高度/彩图裁进官方地图内容框（4658×3463 @2.311 m/px），
  产物 `deliverable/terrain/on_map/`；`--guarma-pts` 接受人工控制点（瓜玛暂无配准，见 TODO）。
- `make_terrain_overview.py`  **地形整体预览图**（2026-11-02 新）：高程晕渲 + 材质色图 + 叠加，
  整张正方形一份、裁可玩区一份，落 `deliverable/terrain_overview/`（默认 4096 边长，`--size` 可调）。
  `full` 系列含瓜玛与框外（会看到大片"补洞"方块，属正常）；`map` 系列已按 `map_area.json` 裁剪。
- `export_terrain_tiles.py`  **地形性质色图 · 原生精度导出**（2026-11-01 新）：
  按 512 m 瓦片导出 `<tile>_t`，**保持源分辨率 2048²（0.25 m/px）**，落
  `deliverable/terrain/tiles/<tile>.png` + `tiles_manifest.csv`（tile,x0,y0,x1,y1,w,h,m_per_px）。
  实测 480 块 / 0 缺 / 2.4 GB。**这是原版最高精度**（没有 `_t_hd` 变体）。
  `--stitch 2` 可顺带拼一张 2 px/m（0.5 m/px）整图；4 px/m 整图 = 49184² ≈ 7.3 GB，不建议做。
  注意：城市块在源数据里是**挖空黑的**，回填是 `combine_ground.py` 干的事，本工具不做回填。
- `dump_model_lib.py`
- `fill_model_lib.py`
- `make_ground_mask.py`

## 模型库缺口诊断 / RPF 全量索引（2026-10-29 新增，2026-11-01 补 2 个 → 9 个）

> 结论先看 `docs/世界与地编/RDR2_整图覆盖率核查_20261026.md` §10：
> 「未命名 5 万」里 46,532 个是 **LOD 合并块**，不是缺口。这一组脚本就是产出那条结论的工具链。
> 目录归属看 `docs/格式与资产/资产目录方案.md`。

- `rpf_inventory.py`  **游戏侧总账**：只读 TOC 盘点每个顶层包的资产（默认 `--exts ytd,ydd`），
  产出 `work/rpf_inv/<包>.tsv` + `work/rpf_inventory.json`。包表**扫游戏目录**，不再硬编码
  （旧版漏了 `textures_0/1`，直接导致 5,875 张贴图从未被抽取）
- `census_coverage.py`  **对账**：游戏侧（上面那份）vs 磁盘侧，按文件名算五类覆盖率，
  输出 `ext / 游戏唯一 / 磁盘覆盖 / 缺 / 覆盖率`，五类都 ≥99.9% 判 PASS
- `dedupe_vs_allpacks.py`  **去重**：删「在参照树里有逐字节副本」的文件（同名+同大小 → MD5 复核），
  默认 dry-run；`--ref` 可换成别的池（例：清 `npc` 贴图时用 `--ref raw/lib_gtxd/txd_game`）。
  清单落 `work/dedupe_<目录>.json`

- `ytyp_assetnames.py`    1,026 个 ytyp → 96,141 条 archetype（`hash / assetName / bbox / 来源文件`）。
  证明了 `+88 == +112 100%`（`assetName` 与 `name` 同值，没有第二个名字可挖）
- `rpf_index.py`          调 `rdr2rpf hashindex`：原地读嵌套 TOC（不解 57 GB）→ `work/rpf_index/all.tsv`
  （18 个顶层包 / 4,021 个 RPF / 74,449 个 drawable 条目）
- `extract_by_hash.py`    按 **RPF 条目 hash** 抽 drawable（调 `rdr2rpf extracthash`），可断点续跑
- `audit_missing_models.py`  **缺模型分桶**（`lod_block / real_ytyp / rpf_available / no_definition`）
  + 据点严格框拆分 → `export/world/missing_classified.json`（构建时 `VERIFY` 那行也读它）
- `normalize_lib_index.py`  以磁盘 `.mdl` 为准重建 `lib_native/index.json`（key 一律 `0x%08x`）。
  **本轮回收获 367 个「库里有、场景里没有」的模型**
- `audit_ground_contact.py`  任意 blend 的贴地/浮空/陷地数值审计（射线到 Terrain，出中位/MAE/三档占比）
- `register_orphan_textures.py`  把 `tex/` 里**磁盘有、tex 表没登记**的孤儿贴图按 id 补登记
  （本机 1,782 张；名字用 `tex<id>` + `x:1` 标记）→ 20,858 个模型恢复 albedo
- `patch_ground_town_white.py`  地面色图「无数据白」体检/补洞（默认 `--probe`，写盘前先备份原图）

> 配套 C# 侧（`tools/rdr2rpf/Program.cs`）新增两个命令：
> `hashindex <rpf> <out.tsv> [exts] [maxDepth]`、`extracthash <rpf> <hashlist> <outdir> [exts]`。

## 外延地形 / 空洞诊断（2026-10-22 新增，6 个）

> 修「地形右上角虚空」用的一条链路，顺序执行：
> `extract_outskirts` → `build_outskirts_ground` → `build_terrain_full_inputs`
> → `blender_rebuild_terrain_fixed`；诊断用 `blender_probe_terrain_holes` / `blender_diag_terrain_holes`。

- `extract_outskirts.py`              提取 `levels/rdr3/terrain/outskirts/out_*` 34 个包 + 算世界 bbox
- `parse_outskirts.py`                单包解析/出图（调试用）
- `build_outskirts_ground.py`         patch 顶点 → 4 m 高程 + `out_*.ytd` 色图 → `H4_full.npy` / `valid_full.npy`
- `build_terrain_full_inputs.py`      合并掩码 + 色图（含 40 m 羽化接缝、亮度对齐）
- `blender_rebuild_terrain_fixed.py`  用补完输入重建 blend 里的 Terrain（`RDR2_H4/RDR2_MASK/RDR2_GROUND` 可覆盖）
- `blender_probe_terrain_holes.py`    射线穿地法量空洞（输出 `work/verify/terrain_hole_probe.json`）
- `blender_diag_terrain_holes.py`     面中心栅格化看空洞形状（快速版）
- `blender_shots_fix.py` / `blender_shots_ne.py`   固定机位验证截图

## 大陆裁剪 / 高度图 / 材质权重（2026-10-22 新增，4 个）

- `export_map_area_heightmap.py`   官方地图框 → 世界矩形 → 16 bit 高度图（含 r16/meta/预览/核对图）
- `build_terrain_weights.py`       7 层材质权重图（**高程/坡度/水面都读最终高度图**，色图只提供颜色；阈值在文件顶部）
- `blender_crop_continent_to_map.py`  按地图框重建 Terrain + 删框外实体 + 重建框内水面
- `blender_probe_maparea.py`       裁剪后按地图框射线测覆盖率/空洞

## 世界 / 地形 / 城镇（21 个）

- `bake_campaign_map.py`
- `bake_scene_tile.py`
- `bake_ue_walk_to_rdr2.py`
- `audit_settlements_v2.py`     骑砍2 落地据点审计（坐标/编码修正 + 实体/建筑/有网格统计）
- `build_clothing_catalog.py`    全服饰清单（6106 件 → CSV/JSON/浏览页）
- `build_clothing_thumbs.py`     全服饰缩略图（点云投影 96×144，6106 件）
- `export_clothing3d.py`         全服饰 3D 导出（.glb，6106 件 / 4.17 GB）
- `build_clothing3d_page.py`     把 3D 索引内联进试衣间页面
- `official_name_map.py`         本地化 .yldb 中英配对查询
- `apply_official_names.py`      把项目里的旧译名批量换成官方用词
- `bake_ycd_walk_worlddelta.py`
- `build_entity_tiles.py`
- `build_settlement_list.py`
- `build_settlement_previews.py`
- `build_terrain_heightmap.py`
- `build_town_hpatch.py`
- `build_town_standalone.py`
- `build_town_terrain_viewer.py`
- `build_town_textured_viewer.py`
- `build_world_color.py`
- `build_world_grid.py`
- `build_world_map.py`
- `build_world_water.py`
- `export_sdn_gltf.py`
- `export_sdn_props2.py`
- `perschar_lists.py`             **NPC 三套清单**（2026-11-01 新增，11-02 补中文列）：
  输入 `init_all_sp.c`（950 条 `func_34` 注册）+ `ambientpedmodelsets.meta`（971 个模型集）
  + 5 个 `metapeds*.rpf` 的 TOC（缺了自动用 `rdr2rpf list` 现生成）；
  输出 `deliverable/manifests/` 的 7 个 CSV：`perschar_roster` / `perschar_by_zone` / `character_names` /
  `ped_model_catalog` / `ambient_modelsets`(长表) / `ambient_modelsets_summary` / `ambient_by_group`。
  **中文列**：`name_zh`（区域·角色·序号，词素表 `TOKEN_ZH`/`PHRASE_ZH`，残英 22/950 = 人名+5个未定站点前缀+LH）、
  `zone_name_zh`（49 区里 **32 个已定名**：靠据点脚本写死的 `Global_1888801[<id>].f_4` 反查，
  不是猜的；其余 17 个标 `未定（前缀 XXX）`）；
  `real_name_*`/`full_name_*`（来自 `_SET_PLAYER_HAS_DISCOVERED_CHARACTER_NAME_SP` 的 98 个人物名键
  `DISCOVERABLE_NAME_*`/`ALLY_*`/`COMP_*` + `global.yldb` 官方中文；例：`VAL_SHERIFF` = **柯蒂斯·马洛伊**，
  `RHD_SHERIFF` = **利·格雷** Leigh Gray）。
  验收 = 950 / 949 / 5 空槽、2,462、1,272 三个数。
  说明见 `docs/世界与地编/RDR2_NPC名单与环境人群表.md`，机制见 `.../RDR2_NPC生成与行为机制.md`
- `perschar_mem_pairs.py`        **从运行中的 RDR2 内存里读「身份→模型」绑定表**（2026-11-02 新增）
  输入：游戏进程（**必须单人模式且在跑**）+ `perschar_roster.csv` + `ped_model_catalog.csv` + `names.txt`
  输出：`deliverable/manifests/perschar_model_pairs.csv`（本机实测 **92 条** = 71 high + 21 medium）
  **实测结构**：perschar 记录**步长 176 字节**，`[+0]`=身份哈希、**`[+4]`=模型哈希**；
  `PERSCHAR::_GET_PERSCHAR_MODEL_NAME` 读的就是 `[+4]`。
  **只读**（`PROCESS_VM_READ`），不写进程内存。
  用法：`python tools/perschar_mem_pairs.py`（`--dry` 只统计，`--window 256` 调采样窗口）
  覆盖率与当前加载的区有关 —— 换区后再跑一次数字会变
- `plan_town.py`
- `build_lod_groups.py`          **远景碎片 → 据点/野地/瓜玛 分组**（2026-11-03 新增，骑砍2 大地图城镇 prefab 用）：
  输入 = `tiles/*.json` 实例变换 + `lib_native/index.json` 局部包围盒 + v23/22 个区域 manifest 的对象名
  + `_scratch/settlement_plan/scene_specs.json` 的 P 多边形；输出
  `deliverable/manifests/lod_fragments.csv`（一行一个碎片：世界/局部变换、模型、贴图、三角面）
  + `lod_groups.json`（每组汇总）+ `_scratch/lod_groups/` 的核对图与自检 JSON。
  分配 = 据点 P 内 → 建筑类包围盒与 P 外扩 64 m 相交 → **跨据点整块标 `span`** → 野地 P →
  野地远景范围 → 瓜玛；排除 `terrain_lod`（只认不带 `area_` 的 `<前缀>_<行>_<列>_slod<N>`；
  🔴 `*_area_slod*` 是**建筑/道具的整区合并 LOD**，保留在远景碎片里）。
  `--parts deliverable/manifests/lod_split_parts.json` 会自动用 `split_span_blocks.py` 切出的部件替换整块；
  `--strict` 关近邻做对照、`--no-map` 不出图。包围盒用**共轭四元数**重算，对 22 个区域 manifest
  反验最大误差 **0.005 m**。说明见 `docs/世界与地编/RDR2_据点分级与场景边界方案.md` §8.1
- `split_span_blocks.py`          **按据点边界切开跨据点的合并 LOD**（2026-11-04 新增，Blender 脚本）：
  读 `lod_fragments.csv` 里 `assign_via=span` 的行 → 按每个据点 P 矩形 bmesh 切网格 →
  每个据点一块（`__split_<code>`）+ 余量（`__split_rest`，给野地）；写
  `deliverable/manifests/lod_split_parts.json`（实测 tris/verts/bb）。
  🔴 bisect 方向实测：`clear_inner=True` 保留法线正侧（法线指向矩形内）；切空了会保留原块不删。

### 微缩模型 / 沙盒大地图（2026-10-26 新增，经验见 docs/世界与地编/RDR2_微缩模型_经验与失败路径.md）
- `build_model_ledger.py`         全量模型台账（52 539 个：名字/面数/包围盒），替代旧的 10 893 条清单
- `analyze_settlement_scale.py`   46 据点实测：建设占地/建筑件/密度/地标候选
- `build_miniatures.py`           v1 方块代理版（已废弃，留作对照）
- `build_miniatures_real.py`      v3 真实 `.mdl` + 贴图图集版（近看仍是碎薄壳）
- `build_miniatures_lego.py`      v4 体素/切片乐高实验（碎/发白）
- `build_miniatures_blocks.py`    **v5 街区积木（当前交付：46 城 18 404 面）**
- `build_miniatures_spec_doc.py`  生成 7.0.1 规格文档（46 行分档表）
- `build_sandbox_map.py`          大地图底图（高度/颜色/摆放表 → map/data）
- `audit_miniatures.py`           46 城验收（面数/单 draw/单材质/尺寸/非纯色）
- `rdr2_mdl.py`                   读 `assets/lib_native` 的 RMDL1（pos/nrm/uv/idx/texid）
- `blender_city_flatcolor.py`     从 `.blend` 抽特征建筑 → **平面消融保形减面**（2 650 万→270 万面）
- `blender_lego_city.py` / `blender_lego_boxes.py`  乐高化实验（薄壳会碎，仅留档）
- `blender_bake_city.py`          `.blend` → join → COLLAPSE 导出（材质 5 076 个，不可用）
- `export_city_instances.py`      导出单城实例清单（给 Blender 高模用）

## 任务 / 剧情 / 对白（17 个）

- `build_cutscene_cast.py`
- `build_dialogue_export.py`
- `build_mission_dialogues.py`
- `build_mission_events.py`
- `build_mission_inventory.py`
- `build_mission_objectives.py`
- `build_mission_schedule.py`
- `build_mission_scripts.py`
- `build_mission_steps.py`
- `build_mission_story.py`
- `build_mission_tree.py`
- `patch_viewer_missions.py`
- `render_mission_logic_md.py`
- `render_mission_schedule_md.py`
- `render_mission_scripts_md.py`
- `render_story_md.py`
- `parse_beats.py`                **beat 全量骨架解析**（2026-11-26）：扫 `raw/script_full/<ver>/beat_*.c`，
  抽 116 个环境事件的模型/道具/PBL/目标/荣誉、外层+内层状态机、case 转移、清理出口、API 统计；
  输出 `export/story/beats_ambient.{json,csv,md}`。说明见
  [`docs/任务与剧情/RDR2_beat系统与状态机.md`](../docs/任务与剧情/RDR2_beat系统与状态机.md)。
  用法：`python -X utf8 tools/parse_beats.py [--only beat_injured_rider] [--out-dir export/story]`


## 载具 / UI / 兵种（2026-10-24 新增，7 个）

- `build_vehicle_inventory.py`   载具清单：`vehicles.rpf` 662 个文件 → 216 行（面数/顶点/几何/尺寸/分类）
- `export_vehicle_gltf.py`       `.yft`(fragment) → glTF；含 `PaintTexLib`（`*_control` 涂装控制图 → 中性漆面）
- `build_vehicles_page.py`       载具页数据（中文名表 `VEH_ZH` 在文件顶部，可继续补）
- `extract_ui_textures.py`       UI 纹理字典 → PNG + `ui_textures.csv`（两种 .ytd 布局都支持）
- `build_ui_page.py`             UI 页数据（纹理 + 界面 screen / 控件 widget / 影片 gfx / 布局 xml）
- `build_units_page.py`          兵种覆盖审计 → `ped_coverage.csv` + 兵种页数据
- `build_weapon_audit.py`        武器 / 弹药 / 载具武器 参数表对账（哈希解名 + 模型对账）

## 通用 PSIN(.ymt) 导出器

- `pso_xml/`（C#，CodeWalker `PsoFile`）：`pso_xml <in.ymt> <out.txt> [--raw]`
  输出 schema（每个结构的字段/类型/偏移/引用）+ data（每条记录的全部标量字段，
  哈希字段用 names.txt 反查）。武器/兵种/载具相关的 ymt 都靠它看字段结构。
  `--raw` 模式对比相邻两条记录的逐字节差异，用来判断"这文件里到底有没有真数据"。

## 角色 / 骨架 / 动画（13 个）

- `build_anim_case.py`
- `build_anim_viewer.py`
- `build_material_viewer.py`
- `build_model_inventory.py`
- `build_npc_viewer.py`
- `build_ped_anim_viewer.py`
- `build_ped_rig.py`
- `build_ped_skeleton.py`
- `build_service_npcs.py`
- `build_skel_actions_viewer.py`
- `build_skel_viewer.py`
- `build_walk_viewer.py`
- `build_weapon_item_data.py`

## 铁路 / 场景补全

- `add_rail_network.py` —— 把整条铁路网（道砟/枕木/钢轨/桥/隧道/道岔，**1,359 个对象**）装回 `continent.blend`。
  **幂等**（先删 `RAILCELLS` 再建；实测重跑仍是 1,359）。支持 `-- --out <blend>` / `--no-lift` / `--no-conj-quat`（仅对照用）。
  内含 joaat 哈希→名字 反查（`names.txt`），可复用于其它"无名实体"。
  > 2026-10-27 修正：旋向改为**共轭**（与 `blender_continent.py` 一致）；`tex_id<0` 给中性灰。
  > 更好的做法是重建时直接 `blender_continent.py --rails`，见 `README.md` §0.7.1。

### 铁路包补抽 / 入库 / 并实例（2026-10-30 新增，2 个）

**背景**：铁路网在游戏里是**按区块的独立 RPF 包**（`levels/rdr3/area/rails/*.rpf`）。
安尼斯堡区块的 `jklm_15_18_rails_a/b`、`fghi_15_18_rails_a` 三个包**只建了空目录、从没抽到文件**
（`raw/rails_extract/*_rails_*_rpf/` 都是 0 个文件），所以实例层里安尼斯堡只剩 4 段 `ann_02_rails_*`。
补抽 + 入库 + 并实例后重建，`rail` 类 2,033 → **2,193**，安尼斯堡 900 m 内铁路对象 65 → **217**。

- `ingest_rail_packs.py` —— 把 `raw/rails_extract/{jklma,jklmb,fghia}` 里的 `.ydr` 无损入库（`.mdl` + `tex/` + `index.json`）。
  hash = `joaat(文件名)`；**已入库的自动跳过**（可反复跑）；写盘前备份 `index_before_rail_<ts>.json`。
  顺带把法线/`_ma` 槽位写进 `st`（与 `extract_slot_textures.py` 同格式）。
  用法：`python tools/ingest_rail_packs.py --dry` / `python tools/ingest_rail_packs.py`
- `merge_rail_entities.py` —— 把这三个包的 `.ymap` 实体并进 `export/world/continent/tiles/wild2000_*.json`，
  行格式与 `build_continent_index.py` 完全一致（11 列）。默认**跳过 `_lod/_slod`**（构建时也会隐藏，避免双份）；
  按 `(hash,x,y)` 去重；先备份到 `tiles_before_rail_<ts>/`。
  用法：`python tools/merge_rail_entities.py --dry` / `python tools/merge_rail_entities.py`

> ⚠️ 抽包这一步不在脚本里（要游戏文件）：`rdr2rpf.exe extract levels_2.rpf <out> levels/rdr3/area/rails/<包>.rpf`，
> 再把抽出来的 `.rpf` 解一层。完整命令见 `docs/交接与状态/README_交接.md` §14。

## 验收渲染 / 可见性检查（2026-10-31 归口，7 个）

> **来源**：原先散落在 `D:\BrainMaker\` 根的 7 个一次性脚本（10-30 19:42 ~ 10-31 07:26 建），
> 按 `docs/AGENTS.md` §1.6 归口到 `tools/`。**产物仍在 `D:\BrainMaker\大镖客2解包分析\_scratch\railcheck\`**（交接 §16.6 引用了那批图）。
> 相关旧工具：`_check_class_visibility.py`（存盘态逐集合 dump）· `_probe_vis_state.py`（v11 时代的 saved vs `show_all` 对照，已被上面两个覆盖）。

| 脚本 | 类别 | 用途 | 产物 |
|---|---|---|---|
| `_check_tour_vis_unit.py` | 检查 | 合成场景单测：类名解析 + `show_all/apply_defaults/cat_show/only/full` 的可见性（秒级，不加载 blend） | 控制台 `=== UNIT OK ===` |
| `_check_tour_behavior.py` | 检查 | 真 blend 行为检查：逐函数调用并打印 data/eye 两套状态；与 `_check_class_visibility.py`（存盘态）互补 | 控制台 |
| `_check_bat.py` | 检查 | **bat 交付前必过**：静态规则（GBK/CRLF、echo 转义、引号、pause）+ 干跑（`--kind id` 跑 list/19/99；`--kind studio` 跑 list/open，用于固定端口的工作台启动器） | 控制台 PASS/FAIL |
| `_check_rules.py` | 检查 | **分类规则自检**：类表合法性、纠错冗余、`rules_cases.csv` 用例回归（改分类后必跑） | 控制台 PASS/FAIL |
| `_check_interior_align.py` | 检查 | **室内 MLO 落位体检**：室内 `*_shell` 墙向 vs 宿主外壳墙向（纯 Python，不加载 blend；42 个可判包）。判定 MLO 实例四元数必须「不取共轭」，并带负面测试 | 控制台 PASS/FAIL |
| `rules_cases.csv` | 数据 | 分类回归用例（名字/贴图 → 期望类），新增规则时同步加一行 | — |
| `_probe_rail_wide.py` | 探针 | 安尼斯堡铁路远景：`top` / `oblique` / `wide` | `_railcheck/{top,oblique,wide}.png` |
| `_probe_rail_close.py` | 探针 | 断口近景：`close_top` / `close_along` / `close_yard` | `_railcheck/close_*.png` |
| `_probe_rail_ties.py` | 探针 | 枕木近景：A（有 dec 片）/ B（无 dec 片） | `_railcheck/tie_*.png` |
| `_probe_rail_r02.py` | 探针 | `jklm_1518b_r_02`（3075,1511）近景 | `_railcheck/r02_*.png` |
| `_probe_blend_ab.py` | 探针 | 任意两个 blend 同机位 A/B（默认 v22/v23）：normal + rail-only | `_railcheck/ab_<版本>_*.png` |

```powershell
# 可见性单测（秒级；不加载 7.8 GB）
"C:\Program Files\Blender Foundation\Blender 5.2\blender.exe" -b --factory-startup -P tools\_check_tour_vis_unit.py

# 铁路渲图（Blender 要打开 7.8 GB blend，约 5~10 分钟）
cmd /c 'tools\run.cmd D:\BrainMaker\大镖客2解包分析\_scratch\railcheck\wide.log "C:\Program Files\Blender Foundation\Blender 5.2\blender.exe" -b "D:\BrainMaker\大镖客2解包分析\deliverable\blender\continent\continent_v23.blend" -P tools\_unbuffer.py -P tools\_probe_rail_wide.py'
```

**保留判定**：`_check_*` 长期保留（回归检查）；`_probe_*` 是**证据脚本**，重跑即覆盖同名图，
交接文档还引用这些图 —— **别删**；要开新主题就新建 `_probe_*` 并在本表登记。

## 格式解析库（被其他脚本 import）（13 个）

- `rage_meta.py`
- `rdr2_cwxml.py`
- `rdr2_npc_export.py`
- `rdr2_shader_params.py`
- `rdr2_tex_index.py`
- `rdr2_vdecl.py`
- `rdr2_walk_fix.py`
- `rdr2_ycd.py`
- `rdr2_ydr.py`
- `rdr2_yft.py`
- `rdr2_ytd.py`
- `ymap_entities.py`
- `ytd_to_png.py`

## 查看器 / 站点（5 个）

- `build_sdn_terrain_tex.py`
- `build_viewer_data.py`
- `build_viewer_site.py`
- `export_weapon_assembled.py` —— 武器「主体 + 部件」装配成完整 glTF（长枪缺枪托就是缺 `_grip1`）
- `weapon_tint.py` —— 把 `standard_weapon_2lyr` 的 tintpalette/双层/control 参数在 UV 空间烘成 albedo
- `export_weapon_tint.py` —— 用上面的烘焙结果写带贴图的武器 glTF（覆盖 `export/viewer/models/weapons/`）
- `patch_viewer_weapon_parts.py` —— 把装配清单写回 `site.json`，查看器 HUD 显示「部件」

> 截图自检：`tools/shot.mjs <url> <out.png> [waitMs] [w] [h] [clickSelector] [afterMs]`，
> 走 CDP 无头 Chrome；每次自动用独立临时 profile + 空闲端口（否则会连到上次残留实例，截出全白页）。

## 其他 / 一次性探针（62 个）

- `audit_sdn_coverage.py`
- `audit_weights.py`
- `build_bannerlord_factions.py`
- `build_tile_buildings.py`
- `build_valentine_real.py`
- `build_ytd_preview.py`
- `capture_john_walk.py`
- `capture_raw.py`
- `diag_knee.py`
- `diffscan_pose.py`
- `dump_live_skeleton.py`
- `dump_rpf8_header.py`
- `export_anim_json.py`
- `export_area_terrain.py`
- `export_building_materials.py`
- `export_building_meshes.py`
- `export_gltf_source.py`
- `export_lod_meshes.py`
- `export_ped_anims.py`
- `export_prop_gltf.py`
- `export_prop_meshes.py`
- `export_sdn_interiors.py`
- `export_town_l2.py`
- `export_town_textured.py`
- `export_veg_meshes.py`
- `export_world_towns.py`
- `extract_building_textures.py`
- `extract_gtxd_pool.py`
- `find_pose_array.py`
- `find_dialogue.py`            中文台词反查：yldb 文件/偏移/任务脚本/OCR P 号
- `dialogue_server.py`          中文台词反查的本地 HTML 服务（127.0.0.1:8790）；页面真身 = 同目录 `dialogue_search_shell.html`（D 盘 `export/dialogue_search/index.html` 只是副本，改了不生效）
- `dialogue_gui.py`             中文台词反查的 Tkinter 桌面版（无需浏览器/服务）
- `fix_decal_materials.py`
- `make_generic_peds.py`
- `make_inventory.py`
- `make_synth_walk.py`
- `memscan.py`
- `open_bind_inspect.py`
- `open_walk_in_blender.py`
- `parse_mapzones.py`
- `parse_veg_instances.py`
- `probe_ped_vdecl.py`
- `rebuild_rdr2_clips.py`
- `render_bannerlord_md.py`
- `render_exported_glb.py`
- `render_faction_map.py`
- `render_glb_views.py`
- `render_settlement_map.py`
- `render_settlement_md.py`
- `render_willard.py`          威拉德歇脚处（夏洛蒂的屋子）单点渲染
- `render_wnt1_steps_md.py`
- `resolve_missing.py`
- `rsc8_standalone.py`
- `settlement_catalog.py`
- `triplanar_probe.py`
- `uv_probe.py`
- `uv_probe_page_gen.py`
- `validate_inventory.py`
- `xcheck_rdr2_on_bannerlord.py`
- `xcheck_ue_rdr2.py`
- `ycd_decode.py`
- `yft_bind.py`
- `yldb_dump.py`
- `yldb_keys.py`
- `ytyp_archetypes.py`
- `zone_stream.py`

## 说话函数 / 本地化字幕对应 + beat 调用速查（2026-11-28 新增，2 个）

- `rdr2_speech_link.py`  **RDR2 说话函数 → 本地化字幕** 的求解器。
  公式：`yldb_key = joaat(speech_name)`；speech name 的明文来自 `x64/audio/conversations*.rpf`（25,519 个 `.ymt`）。
  - 输入：`raw/story/lang/{american,chinesesimp}/*.yldb`、`raw/story/conversations/**/*.ymt`、
    `大镖客2随机事件分析/01_原材料/01_游戏脚本/beat_*.c`
  - 输出（`export/story/`）：`yldb_index.csv`（158,804 行）、`conversation_lines.csv`（71,522 行）、
    `beat_speech_calls.csv`（5,484 个调用点）、`re_event_conversation_dialogue.csv`（5 个随机事件 66 行）、
    三个 `*_stats.json`
  - 类别：管线（`index` / `beats` / `link` / `all` 四子命令，可重跑）
  - 结论与负面证据：[`docs/格式与资产/RDR2_说话函数与字幕对应关系.md`](../docs/格式与资产/RDR2_说话函数与字幕对应关系.md)

- `rdr2_beat_call_catalog.py`  **116 个 beat 的原生调用目录**（复刻学习用）。
  扫 `beat_*.c` 里所有 `NS::FUNC` 与 `func_NNN`，按 48 个命名空间归类（移动/演出/UI/输入…）。
  - 输入：`大镖客2随机事件分析/01_原材料/01_游戏脚本/beat_*.c`
  - 输出（`export/story/`）：`beat_native_calls.csv`（逐 beat 逐函数，含 `first_line`）、
    `beat_native_summary.csv`（48 类汇总）
  - 类别：管线（只读扫描，1~2 秒）
  - 速查文档：[`docs/任务与剧情/RDR2_beat脚本调用速查.md`](../docs/任务与剧情/RDR2_beat脚本调用速查.md)

- `rdr2_beat_show_spec.py`  **演出清单（分镜表）**：把 beat 里的 TASK 序列、ANIMSCENE 分段/槽位、
  动画字典+片段、场景点、道具坐标、人物生成、镜头抽成一张表（数组项会还原成字面量）。
  - 输入：`大镖客2随机事件分析/01_原材料/01_游戏脚本/beat_*.c`
  - 输出（`export/story/`）：`beat_show_spec.csv`（14,155 行）、`beat_show_spec.json`（逐 beat 分镜）
  - 用法：`--beat beat_injured_rider` 打单个事件；`--summary` 只打覆盖统计
  - 类别：管线（只读扫描，2~3 秒）
  - 指南：[`docs/任务与剧情/RDR2_事件复刻指南.md`](../docs/任务与剧情/RDR2_事件复刻指南.md)

- `rdr2_dialogue_audio.py`  **台词 → 音频定位**：给每句台词算出 wave 名、说话人、语音包 `.awc`、
  包内条目哈希，并落到检查器/GUI 的「音频」块里。
  - 依据：`conversation_index.csv`（actor）、`conversation_assets.json`（精确 wave 名）、
    社区 wave 名表（验证 `<行ID>_01` 是否真实存在）、`names.txt`（语音包名字，861/861 可读）
  - 输出（`export/story/`）：`dialogue_audio.csv`（58,975 行）、`dialogue_audio.json`（按 yldb key）
  - 用法：`index` 建索引 / `show <说话人>` 看语音包 / `cmd <条目哈希> <包>` 打印提取命令
  - 类别：管线（只读 TOC，约 20 秒）
  - 结论与卡点：[`docs/格式与资产/RDR2_语音音频定位.md`](../docs/格式与资产/RDR2_语音音频定位.md)

- `dialogue_server.py` / `dialogue_gui.py`（改）  **台词检查器**新增「音频」块：
  `wave` / 说话人 / 语音包 / 包 / 条目哈希 + 一条可复制的 `rdr2rpf extract` 命令；
  若 `export/dialogue_search/audio/<wave>.ogg|wav|mp3` 存在则直接出播放器。

## beat 脚本逐行解析（2026-11-28 新增，2 个）

- `rdr2_beat_annotate.py`  **结构骨架 / 单函数原文**：函数表（起止行 + 规模 + 原语计数）、
  `switch` 状态机与 `case` 行号、字符串常量表、全局区变量。
  - 用法：`python -X utf8 tools/rdr2_beat_annotate.py beat_injured_rider`
    / `--func func_42`
  - 类别：只读探针（秒级）
- `rdr2_beat_line_annotate.py`  **逐行注释生成器**：把一段代码渲染成「行号 + 代码 + 中文注释」，
  注释来自规则表（原语→人话）+ 位标志 / 计时器 / 演出段（`PBL_*`）/ 语音标签（`func_30`）/ 状态迁移识别；
  **认不出的调用留空**，不编注释。
  - 用法：`--range 2278:3530 --out export/story/beat_injured_rider_annotated.md`
  - 产物示例：[`export/story/beat_injured_rider_annotated.md`](../export/story/beat_injured_rider_annotated.md)（1,232 行逐行）
  - 文档：[`docs/任务与剧情/RDR2_beat_injured_rider_逐行解析.md`](../docs/任务与剧情/RDR2_beat_injured_rider_逐行解析.md)

- `rdr2_script_viewer.py`  **脚本阅读器（工作台内部 iframe + 数据生成；不再作为独立入口）**：左源码 / 右同行高度中文注释，可加载**任意** beat 脚本。
  - 入口：只用三合一工作台 `http://127.0.0.1:8792/#script?beat=<beat>`；独立 `/script/index.html` 仅作 iframe 源，`--open` 只用于调试。
  - 2026-11-29 起：`大纲`（或 `o`）打开**左侧函数树**：按区块分组（① 主驱动·状态机 ② 判定与前置 ③ 结局与结算 ④ 表现层 ⑤ 辅助），每行带作用描述；可过滤；点函数行跳定义，点左侧三角展开状态迁移；**拖右边缘调宽度、双击复位**。
- 代码列：拖 **代码/注释之间的竖线** 调分栏（双击复位 42%）；`注释`（`c`）整栏隐藏给代码让宽；超长行悬停看原生 `title`，或点行 / `i` 看底部整行面板。
- `原名`（`r`）：切换**中文可读名 / 反编译原名**；050/023 核心变量/函数人工命名，其余按 `meta` 里的变量说明/函数用途自动生成，没说明的保留原名（不硬编）。只改显示，不改数据。
- **命名唯一真身**：`tools/rdr2_beat_names.json`（进 git：vars / funcs / notes / func_notes / scopes）；`data/<beat>.js` 里的 `names` 只是构建快照。
- **逐行人工注释唯一真身**：`tools/rdr2_beat_curated.py`（进 git）；自动注释规则在 `rdr2_script_viewer.py`；`export/script_viewer/data/*.js` 是生成物（D 盘，不进 git）。
- `rdr2_var_audit.py` **变量命名审计**：把 known / auto / placeholder 分列，输出 `_scratch/var_audit_<beat>.csv` 和 `var_audit_summary.md`，不修改文件。
- `rdr2_func_dossier.py` **逐函数命名档案生成器**（2026-12-01 新增，050/025 全量定名用）：
  按源码函数边界切块，给足全文/原生调用/本地调用/字段/状态写入/现有自动注释，输出 `_scratch/names_<事件>/chunk_*.json`；
  只作作者上下文，不写命名表。用法 `--beat <beat> --out <目录> [--only func_4,func_5] [--max-lines 600]`。
- `rdr2_var_dossier.py` **脚本级变量定名档案**（2026-12-01 新增）：给 iLocal/uLocal/sLocal/Global 生成声明行 + 采样使用行，按 50 个一块输出 `_scratch/vars_<事件>/chunk_*.json`；配合 `rdr2_names_merge.py` 的 vars 段做定名。
- `rdr2_names_merge.py` **命名批次合并 + 回源校验**（2026-12-01 新增）：吃作者的逐函数 JSON，
  校验证据行是否逐字回源、是否声明行/签名行、别名/说明是否占位或含术语，自动生成 `scopes`，
  跑 `rdr2_var_audit.py` 的 strict 二次校验后写 `tools/rdr2_beat_names.json`（备份到 `_scratch/names_backup/`）。
  默认 dry-run，`--apply` 才写盘；`--force` 才覆盖已有 known。
  左上角「事件清单」列出 **116 个事件（序号 001–116 + 类型 + 中文名 + 人工/自动）** 和 3 个空脚本；
  可按序号/中文/英文/`beat_` 搜索、按类型筛选，`‹ ›` 或 `[` `]` 按序号换事件。
  - 用法：`--all`（重新注释 119 个）/ `--beat <名>`（单个，会合并进 manifest）
    / `--manifest-only`（只按现有 data 秒级重建清单+外壳，改中文名/UI 时用）/ `--open`
  - 产物：`export/script_viewer/index.html`（外壳，无外链、无服务器，双击即用）
    + `manifest.js`（编号/类型/中文名/行数/注释数/人工条数）+ `data/<beat>.js`，合计约 130 MB
  - 交互：事件清单 / 正则搜索 / 只看有注释 / `↩ 返回`（`b`，回到跳转前的位置）/ 函数与状态迁移抽屉 / `func_NNN` 可点跳转 / `/ n g [ ]` 快捷键
  - 体检：`python -X utf8 tools\_check_script_viewer.py`（编号不重不漏、清单与名表一致、外壳元素齐全）
  - 类别：只读查看器（全量重注释约 10 分钟；`--manifest-only` 秒级）
  - 说明：[`docs/格式与资产/RDR2_脚本阅读器.md`](../docs/格式与资产/RDR2_脚本阅读器.md)

- `rdr2_event_names.py`  **116 个事件的中文工作名 / 编号表**（阅读器左上角清单的唯一真身）。
  - 口径：`no/type/en` 来自 `事件索引.csv`（书稿编号，按脚本名字母序，不是解锁顺序）；
    `cn` 是**工作译名，不是官方名**（`src=视频` 优先用 B 站合集高置信标题，`译名` 为意译）；
    `alias` 只给搜索用（如「截肢男」→ `beat_injured_rider`）。
  - 用法：改完跑 `python -X utf8 tools\rdr2_script_viewer.py --manifest-only`
  - 类别：只读数据表（被 `rdr2_script_viewer.py` / `_check_script_viewer.py` import）

- `rdr2_game_globals.py`  **RDR2 全局变量说明表**（只收脚本用法能证实的）：
  `Global_35` = 玩家角色（ped）、`Global_36` = 玩家坐标（Vector3）。
  阅读器悬浮提示用；不再显示"没有现成说明"。
  - 被 `rdr2_script_viewer.py` import，写进 `data/<beat>.js` 的 `meta.vars`
  - 类别：只读数据表

- `rdr2_beat_supervisor_fixes.py`  **独立监督多轮修正的行级注释**：
  2026-11-28 监督组对 `beat_injured_rider` 逐条审查；当前累计 **6,146 条**（round2 全量 + round3/4/5 覆盖）。
  注释面是**全量**（7,123 条，含辅助/框架行；用户明确否掉“辅助留空”）。
  - 用法：被 `rdr2_script_viewer.py` import；重跑 `--beat beat_injured_rider` 生效
  - 类别：只读数据表（只对 injured_rider）

- `rdr2_input_names.py`  **控制名 / 场景点翻译表**：`INPUT_LOOT`→搜刮/拾取、`INPUT_PICKUP_CARRIABLE`→扛起/背起；
  `RANSACK_ATTACHED_P_WALNUTHUTCH01X`→翻找：胡桃木柜。查不到保留原名，不猜。
  - 被 `rdr2_beat_storyteller.py` / `rdr2_beat_line_annotate.py` 使用（`DISABLE_CONTROL_ACTION`、
    `SET_SCENARIO_TYPE_ENABLED` 两类行不再写"某个操作"或留空）
  - 类别：只读数据表

- `rdr2_beat_roles.py`  **逐 beat 的实体角色表**：把关键变量点名（如 `uLocal_860`=伤者、
  `sLocal_740`=医生、`vLocal_969`=事件点），注释和悬浮提示不再写"他"。
  只收能从脚本用法证实的角色；没收的 beat 退回通用说法。
  - 被 `rdr2_script_viewer.py`（悬浮标签/距离注释）使用
  - 类别：只读数据表

- `_check_script_viewer.py`  **阅读器静态体检**：116 编号不重不漏 / 每个事件有中文名 /
  `.c` 都在 / `manifest.js` 119 条且顺序正确 / 每个脚本有 `data/<beat>.js` / 外壳含清单元素与函数。
  - 用法：`python -X utf8 tools\_check_script_viewer.py`（退出码 1 = 有硬错误）
  - 类别：只读断言（秒级）

- `rdr2_beat_gameplay_map.py`  **玩法分块分析**：把每个 beat 切成固定 8 个语义桶
  （全局区 / 装载 / 生成 / 主驱动 / 判定 / 结算 / 表现 / 辅助），标出 🔴 玩法核心 / 🟡 表现层 / ⚪ 可跳过，
  并输出主驱动的状态卡片、必看函数清单、可跳过的大函数清单。
  - 用法：`--all` / `--beat <名> --md`
  - 产物：`export/story/beat_gameplay_map.{json,csv}`（119 beat / 906 桶行）、`beat_gameplay_<beat>.md`
  - 判据：状态变量=被 `switch` 且赋值最多的 `iLocal_*`；主驱动=含该 switch 的最大函数；
    结算=写主数据结构 `.f_4x` / 荣誉 / 钱；表现=ANIMSCENE/AUDIO/HUD/BLIP/CAMERA/TASK 原语
  - 类别：只读分析（全量约 40 s）
  - 导读：[`docs/任务与剧情/RDR2_beat脚本玩法分块导读.md`](../docs/任务与剧情/RDR2_beat脚本玩法分块导读.md)

- `rdr2_beat_gvar_gloss.py`  **变量用途推测**：给脚本里每个 `i/u/f/b/s/vLocal_*` 猜一句话——
  ped 句柄 / 计时器 / 旗标位域 / 状态变量 / 演出句柄 / 播放段名数组 / 生成参数表 / beat 主数据结构 …
  判据是"它在哪些原语/helper 的参数位上出现"，不是符号表；命中不了的退化为"作 X 的参数"或"未使用"。
  - 用法：`--beat <名> --show 40`（直接看）；被 `rdr2_script_viewer.py` import，写进声明行的右侧注释
  - 自检：EVID 每条模式的每个 `|` 分支都必须含 `%s`（否则会整份文件命中，曾在测试里抓到两处）
  - 类别：只读分析（单 beat <1 s）

- 
- `rdr2_beat_storyteller.py`  **把脚本翻成人话**（给玩法策划看）：每行只回答「在判断/触发什么、玩家会看到什么、改玩法该改哪」。
  - 两张表：ASK（条件类原语 → 问句，如 DOES_ENTITY_EXIST → 他还在场吗）、ACT（动作类 → 动宾，如 SET_PLAYER_CONTROL → 接管/交还玩家操作）
  - 上下文推导：状态名（每个 case 在等/做什么）、开关含义（按置位行最近的那句动作）、语音标签/提示文本的中文说法、本地函数动词（递归看它调了什么）
  - 术语黑名单：置位/判标志/原语/句柄/参数/构造/投射 —— 一律不输出；**认不出就留空，宁可空不写术语**
  - 用法：--beat <名> --from 2331 --to 2445 / --stats
  - 被 
dr2_script_viewer.py 调用（逐行注释的主来源）


- `rdr2_beat_coverage.py`  **解说覆盖率看板**：每个 beat 的行数 / 有注释行 / 覆盖率 / 人工校订行。
  - 用法：`python -X utf8 tools/rdr2_beat_coverage.py [--md 输出.md] [--top 20]`
  - 现状（全量）：119 beat / 3,040,585 行 / 686,515 行有注释（22.6%）/ 人工 477 行
  - 用途：判断"哪个事件还只有自动解说、值得先写人工层"

- `rdr2_beat_funcs.py`  **每个本地函数一句话 + 参数含义**（解决"func_187() 为什么没解释"）：
  - 动词来自函数体里调用了哪类原语（演出/标记/声音/镜头/任务/玩家操作…），共 40 条规则；
    没命中的按形态兜底（只做判断 / 更新数值 / 按状态分情况），void 函数不写"检查…"避免说错
  - 参数含义看它被传给了谁：房间编号 / 位置 / 对象 / 台词 / 进度位 / 名字哈希
  - 覆盖率：`beat_injured_rider` 580/878 个函数能说清楚（**宁缺勿错**：兜底只认真身，不猜）；调用点会连参数一起写，
    例如 `func_187(0)` → 「设置室内灯光（房间编号 0）」
  - 用法：`python -X utf8 tools/rdr2_beat_funcs.py --beat <名> --show 20`
  - 两个已修的坑（监督员 r11 全量体检发现，影响 116/119 个 beat）：
    ① 兜底曾用 start+40 行窗口，短函数会吃到下一个函数的 `return true`，被误判成"判断条件" → 改用函数真实范围；
    ② 动词曾按规则表顺序取第一个命中，一句顺带调用会盖过主行为（func_237 血迹贴花写成"让某人说一句话"）→ 改成按命中次数选。

- `rdr2_beat_curated.py`  **人工校订层**：对已吃透的事件按行写策划语，优先级最高（覆盖自动层）。
  - 只有一条规矩：**必须是真的**；写不出来就不放，自动层会给或留空
  - 覆盖量：`beat_injured_rider` 231 条；状态机 2331–2900 共 213 行**全覆盖**（其余事件逐步补）
  - 为什么要有它：纯启发式在"开关含义/正负"上会猜错，而**猜错比留空更糟**
    （监督 agent r2 抓到 3 行说反话：2812 重复、2659 主语错、2690 正负反）

- `rdr2_beat_curated_check.py`  **人工校订层的机械校验**（改完必跑）：
  - 实体断言：写"马还在 / 医生还没生成 / 被牵着的马"时，相邻行必须有 `uLocal_860[1]` / `sLocal_740`
  - 数字：条件行里写"N 秒 / N 米"，附近 ±6 行必须有同值常量
  - 命名：禁止 `PBLn` 旧写法，统一 `DIA_0x` / `SURGERY_*`
  - 用法：`python -X utf8 tools/rdr2_beat_curated_check.py --beat <名>`；退出码 1 = 有硬错误
  - 由来：监督 agent 在 r4 抓到 5 处事实错误（把马写成"路人"、把"玩家走远"写成"到地方了"…），
    其中 4 处能被这三条规则挡住

## 统一工作台（2026-11-28 新增，6 个文件 + 1 个体检）

> 把「台词检索 / 脚本解读 / 台词一览 / 状态机」四个入口合成一个本地 HTML 工作台，一个端口、四个 tab。
> 入口：`python -X utf8 tools\rdr2_event_studio.py --open` → `http://127.0.0.1:8792/`。
> 说明：[`docs/任务与剧情/RDR2_随机事件工作台.md`](../docs/任务与剧情/RDR2_随机事件工作台.md)。

- `rdr2_event_studio.py`  **统一工作台服务端**（单入口、四 tab）。
  - 输入：`export/script_viewer/`（阅读器数据）、`export/story/`（台词索引/OCR/音频）、
    `export/story/speech_by_beat.json`（台词一览：116 事件 / 5,604 调用点 / 角色名 / 可解码 AWC）、
    `rdr2_video_map.py`（145P 视频 → beat 修正表，给台词页挂 B 站分P链接）、
    `_scratch/state_graphs_20261127/state_graph.json`（050 状态机；启动时同步一份到 `export/story/state_graph_050.json`）、
    `export/story/state_graph_023.json`（023 状态机；`rdr2_state_graph_023.py` 生成）、
    `大镖客2随机事件分析/03_成品/状态图/sm_001..116.png`
  - 输出/接口：`/` 外壳；`/api/health`、`/api/events`、`/api/graph?beat=`、`/api/graph/node?beat=&m=&n=`、
    `/api/speech?beat=`、`/api/speech/audio?beat=&i=`、`/api/video?beat=`、`/api/dialogue/search`、`/api/dialogue/stats`、
    `/api/dialogue/audio`、`/audio/<key>.wav`；`/script/*` 阅读器静态；`/graph/png/sm_NNN.png` 静态图
  - 只绑 `127.0.0.1`；`--port` 默认 8792；`--skip-dialogue-index` 只用于调 UI
  - 类别：本地服务（启动加载索引约 10 s；页面真身 = `rdr2_event_studio_shell.html`）

- `rdr2_video_map.py`  **145P 视频 → beat 对照表**（B 站 `BV1UP4y1a7Yg`）。
  - 输入：无（数据内嵌；来自 2026-12-02 人工核对，生成器 `_scratch/video_map_20261202/mapping_curated.py`）
  - 输出：`pages_for(beat)` / `url(page)` / `page_beat(page)`；被 `rdr2_event_studio.py` 的 `/api/speech`、`/api/video`
    和 `find_dialogue.load_ocr()` 调用（后者用它覆盖旧 `视频标题对照.csv` 的错位脚本名）
  - 类别：只读数据模块（144 行；141 个 beat 片段 / 3 个非事件；同一 beat 可有多个分P）

- `rdr2_event_gameplay_docs.py`  **116 事件「玩法还原说明」批量生成器**。
  - 输入：`export/story/curated/state_graph_*_multism.json`（114 份）+ `export/story/state_graph_{025,050}_multism.json`
    + `export/story/speech_by_beat.json` + `export/story/beats_dossier_enhanced.json` + `rdr2_video_map.py`
  - 输出：`docs/任务与剧情/玩法还原说明/` 116 份 `<编号>_<中文名>.md` + `索引.csv`；
    人工补充放 `_manual/<编号>.md`，生成时追加到 §9
  - 用法：`python -X utf8 tools/rdr2_event_gameplay_docs.py`；`--only 002` 单篇
  - 类别：文档生成（只读数据；生成物进 git，重跑前先确认没有要保留的手改）

- `build_asr_audio_matches.py`  **事件语音 bank → ASR 文本匹配**：把 `reir_rider.yldb` / `redj_woman1.yldb`
  的台词与 050/025 的 ASR 转写做相似匹配，补“非调用点/备用行”的精确音频；
  输出 `export/story/dialogue_audio_asr.csv`（含 ASR/相似度，卡片标“ASR 匹配”）。

- `build_awc_stream_index.py`  **全量 AWC stream 索引 + 任务台词音频匹配**：扫 **4,383 个 AWC bank / 115,754 个 stream（含 PEDS）**，
  用 `<line_id>_01` / `<speech_name>_01` 的 `joaat & 0x1FFFFFFF` 唯一匹配；输出
  `export/story/awc_stream_index.json`、`export/story/dialogue_audio_mission.csv`（38,040 行，唯一 38,023）。

- `build_bank_asr_audio.py` / `build_bank_asr_audio_all.py`  **单个 ped/语音库 ASR**：定位 bank 及其 `_HOSR`/`_TWO` 等 AWC 子包，
  逐 stream 解码 + Whisper 转写，按文本匹配回 yldb key；输出 `export/story/bank_audio_asr/<bank>.json`。
  `_all` 版本自动发现同前缀全部 AWC（0867 的 3 个包即由它收口）。

- `build_all_ped_asr.py`  **PEDS 批量 ASR**：遍历 567 个 ped yldb bank，逐库生成 `bank_audio_asr/*.json`；
  服务端 `audio_for(key, bank)` 动态读取，新生成的库无需重建 attribution 即可播放。

- `build_dialogue_attribution.py`  **台词归属索引**：把 050/023/025 的事件行、事件专属 bank 的整库归属、
  `dialogue_bank_map.csv` 的 302 个任务 bank（含 `UNMATCHED_AUD`）、`<mission_id>.yldb` 目标/UI 库、
  任务对话行合成 `export/story/dialogue_attribution.json`（75,503 key / 55,051 任务）；
  同时把调用点精确 AWC + 任务 `<line_id>_01` 音频 + ASR 匹配写成
  `export/story/dialogue_audio_exact.json`（38,345 个可播 key）。

- `_check_dialogue_lookup.py`  **台词检索闸门**：中文→英文、事件/任务归属、精确音频 HTTP 播放。
  - 用法：`python -X utf8 tools\_check_dialogue_lookup.py --url http://127.0.0.1:8792`
  - 类别：只读断言（PASS = 050/025/023 + 用户截图行 + PHM5 未匹配任务都能查到英文、归属、音频/无音频说明）

- `rdr2_event_studio_shell.html`  **统一工作台外壳**（单文件 CSS/JS，无外链）。
  - 四 tab：台词检索（中文→英文 + 随机事件/任务归属 + 精确音频播放；OCR 命中的 `P` 号可直接点开 B 站分P）/
    脚本解读（iframe 嵌入阅读器，
    `?embed=1` 隐藏第二套标题与事件选择器）/ 台词一览（当前事件逐调用点：行号/归属/中英字幕/台词名/
    语音 bank#stream/角色名/状态机节点；筛选 + 搜索 + 展开详情 + 点行号跳脚本 + `▶` 逐条播放；
    顶部 `B站核对` 按钮和摘要里的 `B站 PNN` 链接直跳 `BV1UP4y1a7Yg?p=NN`，同一 beat 多分P时全部列出）/
    状态机（116 个事件全部多状态机；旧单机 JSON/静态 PNG 入口已下线，`mode=json` 旧链会转到嵌套；
    单击节点 → 右侧表演面板：台词 + TASK/动画动作 + 节点说明）
  - 统一：一个 appbar、一套 `:root` token、侧栏/工具栏同宽同色；脚本 iframe 通过 `postMessage`
    把 `[` `]` 切换同步回父窗口；状态机支持 `?node=` / `?q=` / `?fit=1` 深链
  - 类别：页面真身（改完不需要重建，服务直接读；建议同步跑体检）

- `rdr2_state_graph.py`  **状态机 JSON 校验 + 规则布局渲染**（无 Graphviz / 无 Node）。
  - 数据源：`state_graph.json`（唯一语义真身，不写坐标）；`--check` 只校验引用/枚举/计数；
    `--theme dark|paper` 输出规则 SVG（默认 `fig_6_10_rules_<theme>.svg`）
  - 口径：17 状态 / 25 边 / 3 监视器；渲染时收起 3 条 5/6/18→19 的边、另加 4 条善后汇合边 = 26 条路径；
    布局仍是 050 实例的固定主轴/车道（换事件要重排，已知边界）
  - 类别：只读渲染（秒级）

- `rdr2_state_graph_generic.py`  **通用多状态机 builder（不需要每事件手写 seed 模块）**。
  - 输入：`大镖客2随机事件分析/01_原材料/01_游戏脚本/beat_*.c`（只读）；用 `rdr2_state_graph_source.Ledger`
    提取事件局部 `switch(iLocal_*)`、case、写入点、跨机写入。
  - 输出：`export/story/auto/state_graph_<NNN>_<beat>_multism.json`（schema 同 025/050）+ `index.csv`；
    每个 JSON 带 `meta.intro`（玩法介绍）与 `meta.forks`（主要流程分叉）。
  - 口径：文案是自动草案（`semantic_status=auto_unreviewed`），只保证每句有源码行号；
    演出语义与人工命名待 P3 精修。跨机边只含写状态变量，调用关系未生成。
  - 用法：`python -X utf8 tools/rdr2_state_graph_generic.py --beat beat_dead_john` / `--all`
- 接入：`rdr2_event_studio.py` 的 `multism_index()` 现在「人工版优先、auto/ 兜底」，`graph_payload(auto)` 优先多状态机；
  状态机 tab 左侧顶部新增「玩法介绍 + 主要流程分叉」卡片（自动草案会打 `自动草案` 标）。
- 闸门：标题 ≤22 字、详情 ≤30 字（含 `L####`），可过 `_check_state_graph_quality.py` 的 460×165 溢出规则；
  语义（机名/文案）仍是草案，P3 才按 025/050 精修。
  - 类别：结构生成（116 事件约 15–25 分钟）

- `rdr2_graph_copy.py`  **人工文案 overlay 合并器（P3）**。
  - 输入：`export/story/auto/state_graph_*.json`（结构，只读）+ `export/story/copy/<beat>.json`（人工文案 overlay）
  - 输出：`export/story/curated/state_graph_*.json`；阅读器优先级：人工手写版 > curated > auto
  - 校验：机/节点 id 必须存在、数字节点 title 以 `"<id> "` 开头且 ≤22 字、details ≤2 条 × ≤30 字、
    forks 节点与 L#### 行号、合并后过 `multism.validate` + `_check_state_graph_quality.check_file`
  - 用法：`python -X utf8 tools/rdr2_graph_copy.py --beat <beat>` / `--all`；
    手写图（如 023）用 `--source <json> --out <json>` 直接补丁
  - `--all` 会跳过 023/025/050（`CANON_ONLY`）：这三份是手写版，**禁止用 auto 图覆盖**；
    `--beat` 不带 `--source` 同样拒绝（exit=1，不写盘）。
  - 023 特例：canonical `export/story/state_graph_023_multism.json` 现在 = curated 文案版（旧占位备份在 `_scratch/script_core/backup/`）；
    **重跑 `rdr2_state_graph_build.py 023` 会把占位文案写回来**，重建后必须再用 `--source/--out` 补一次
  - 规范：`_scratch/script_core/curate_brief.md`
- `_check_event_studio.py`  **统一工作台体检**（静态 + 可选连服务实测）。
  - 静态：三 tab/pane/API/iframe 标记；阅读器 shell 与 `index.html` 同哈希；embed 去重；manifest 116+3；
    状态机 JSON PASS + 耐久副本同哈希；116 张 PNG 齐全；README 登记
  - 联机：health 数字、events 116+3、050 JSON 17/25/3、023 JSON 12/13/0、116 PNG 模式、台词 3 条命中/0 命中、
    静态 MIME、`sm_999` 404、`../` 403
  - 用法：`python -X utf8 tools\_check_event_studio.py --url http://127.0.0.1:8792`
  - 类别：只读断言（秒级；退出码 1 = 有硬错误）

- `rdr2_state_diagram_023.py`  **重绘 023 暗巷捅人静态状态图**（修正旧批过滤外部目标的问题）。
  - 根因：`enhance_transitions.py` 把 `iLocal_647` 指向 8/9/10/11/13/14 的边全部过滤，
    旧 `sm_023.png` 只剩 5 状态 / 3 边 + 孤立 7；源码实际 **24 次写入**
    （主 switch 19 + 外部 5；外部含 L6475=12）。
  - 输入：`export/story/beats_dossier_enhanced.json` 的 `iLocal_647` transitions +
    `大镖客2随机事件分析/01_原材料/01_游戏脚本/beat_dark_alley_stabber.c`（回扫 1-based 行号）
  - 输出：`03_成品/状态图/sm_023.png` + `02_解析过程/状态图/sm_023.png` +
    `export/book_all/状态图/sm_023.png` + `_scratch/book_all/figures/sm_023.png` + 恢复包 figures
    （12 状态 / 13 条不同边 / 24 次写入，含 `EXT` 外部写入节点）；同时同步三份
    `状态图索引.csv` 第 23 行为 `12,13,0→1→3→4→14`。
  - 用法：`python -X utf8 tools\rdr2_state_diagram_023.py --check`（只校验）/ 不带参数（重绘并改索引）
  - 类别：数据修正（秒级；生成 PNG 约 2 秒）

- `rdr2_state_graph_023.py`  **从源码生成 023 的 JSON 状态机**（工作台的正规数据源）。
  - 输入：`rdr2_state_diagram_023.load_source_writes()` 的 24 次写入（主 switch 19 + 外部 5）
  - 输出：`export/story/state_graph_023.json`（schema `rdr2-state-graph/v1`；12 状态 / 13 边 / 0 监视器；
    13 节点含 EXT；行号 1-based；节点/边写成玩法话术，`meta.notes` 标注人工解读非源码）
  - 用法：`python -X utf8 tools\rdr2_state_graph_023.py --check` / 不带参数（写 JSON）
  - 类别：数据生成（秒级；被 `rdr2_event_studio.py` 的 graph_index 自动发现）


## 多状态机 JSON（2026-11-30 源码账本重建）

- `rdr2_state_graph_multism_050.py`  **生成 050 的多状态机 JSON**（`rdr2-state-graph-multism/v1`）：
  - 10 个源码账本分组：M1 `iLocal_887` 外层阶段、M2 `iLocal_885` 加载、M3 `iLocal_659` 监视轮询、
    M4 `iLocal_886` 主事件机、M5 `iLocal_1002` 交互/回应、M6 `iLocal_656` 交通动作、
    M7 `iLocal_657` 台词/提示步号、M8 `iLocal_664` 伤者呼救、M9 `iLocal_666` 场景台词、
    M10 `iLocal_888` 生成检查。
  - 2026-11-30 `--check`：10 机 / 79 节点 / 78 机内边 / 19 跨机记录 / 80 写入。
  - 注意：分组是源码读写结构库存，含轮询/选择器/分析占位，不是 10 个已核时间 FSM；节点/边以 `--check` 现场输出为准。
  - 用法：`python -X utf8 tools\rdr2_state_graph_multism_050.py` / `--check`
  - 渲染：`python -X utf8 tools\rdr2_state_graph_multism.py --json export\story\state_graph_050_multism.json --out ...`
  - 工作台需**重启**后才会发现新 JSON（服务启动时扫描 `export/story`）。

- `rdr2_state_graph_multism_023.py`  **生成 023 的多状态机 JSON**（`rdr2-state-graph-multism/v1`）：
  - 8 个源码账本分组：M1 `iLocal_648`、M2 `iLocal_431`、M3 `iLocal_816`、M4 `iLocal_647`、
    M5 `iLocal_646`、M6 `iLocal_649`、M7 `iLocal_820`、M8 `sLocal_163.f_51.f_4`（配置选择器，不是时间 FSM）。
  - 2026-11-30 `--check`：8 机 / 56 节点 / 53 机内边 / 14 跨机记录 / 57 写入。
  - 用法：`python -X utf8 tools\rdr2_state_graph_multism_023.py` / `--check`

- `rdr2_state_graph_025.py` / `rdr2_state_graph_multism_025.py`  **025 瓦伦丁女杀手（`beat_dead_john`）单机 + 多状态机**：
  - 真源：`raw/script_full/1491.50/beat_dead_john.c`（33,900 行）；主步骤 `iLocal_1026`（`func_66` switch L3283）。
  - 单机 2026-11-30：10 状态 / 10 边；主链 `0→1→2→4→5→8→10→11`，`13/14` 是清理/善后（另有 9 次外部写入）。
  - 多机 2026-11-30：**21 机 / 186 节点 / 234 机内边（含 20 条台词链）/ 96 跨机记录 / 269 写入**（21 个事件局部 switch lvalue 全进账本）。
  - 反编译缺损：`func_312` 缺一个右花括号（L12977）。`rdr2_state_graph_source.py` 改为 tolerant brace pairing，
    把未配对的 `{` 记进 `source_ledger.brace_defects` 并合成函数边界，不伪造状态边；119 个 beat 里 47 个有同类缺损。
  - 输出：`export/story/state_graph_025.json`、`export/story/state_graph_025_multism.json`。
  - 用法：`python -X utf8 tools\rdr2_state_graph_025.py [--check]`；`python -X utf8 tools\rdr2_state_graph_multism_025.py [--check]`。
  - 工作台**重启**后：状态机 → 025 → `JSON`（主链）/ `嵌套`（21 机总览）。
  - 新增事件只需在 `rdr2_state_graph_build.py` 的 `CONFIG` 里加 `beat/source/order/cn/primary/curated_values`，
    再提供同名 `rdr2_state_graph_<key>.py` 的 `build()` 作为语义种子；seed 由 `importlib` 动态加载。

- `rdr2_state_graph_multism.py`  **渲染多状态机 JSON**（深色 SVG）：
  - 读 `layout` 的框/节点坐标；不写死事件
  - 布局：**4 列**、节点 460×165、横/纵间距 **100/85px**（旧 5 列/50/30 太挤，边和标签没有通道）；
    025 画布 2480×17,645，`全部机` 仍是纵向长图
  - **机内边正交避障路由**：候选路径只走机框内通道、边框外圈和拐角；
  - **端口角色固定**：出边只从右/下中点离开，入边只进左/上中点；
    “同一边又入又出”从结构上不可能，端口冲突恒 0；直连 0 折优先，
    同角色端口复用时按 `拐弯*100 + 长度*0.01` 取舍。
  - **并行边分道**：通道取**自由缝隙中心**（不再贴着方框 24px 走），
    额外生成 ±7px（竖）/±5px（横）车道 + 共线重叠计罚；
    最后对仍重叠的内部线段平移一个车道（端口/拐折数不变）。025 首次渲染约 2.4s。
  - **边框避让**：出/入端口必须先垂直向外再拐弯；`_border_hit` 逐段拒绝与任意节点矩形
    边框共线重叠的线段（贴边竖线/横线也算失败）。
  - **初值**：`INIT → 目标` 不画长途线，改画在目标节点上方的“初值 Lxxx”小标记，
    避免被误读成从上排节点指回来的反向边。
  - **自增白名单**：`iLocal_1173++` 在 M13 每个 case 末尾各出现一次，按源码证据解析为
    下一段（0→1→2→3→4），不再画“下一段/DYNAMIC”汇合节点；其他变量默认仍保留 DYNAMIC。
  - **每机文案**：025 的 21 台分组文案在 `tools/copy_025/*.json`（M1…M21 与 `_dynamic.json`），
    build 时深合并；节点标题/详情、初值含义、机框说明、跨机/机内边标签都在这里，
    2026-11-30 已做到 0 处“玩法待核”、0 条“源码条件满足”边标签。
  - `--check`：拒绝穿过非端点节点的边（fallback 必须 0），打印端口冲突数
    （2026-11-30：025 234/0、023 45/0、050 78/0，端口冲突均为 0）。
  - 跨机边仍画进 SVG，但工作台聚焦视图隐藏，只有「全部机」库存视图显示
  - 实线=机内，金虚线=跨状态机写入，紫点线=推断，自环单独画
  - 用法：`python -X utf8 tools\rdr2_state_graph_multism.py --json <json> --out <svg>`
  - 校验：`--check`（含路由闸门）
  - 工作台：状态机 → 023/025 → `嵌套`；默认同屏 **根机 + 主事件机**（025 为 M2+M1），
    双击父节点聚焦子机，`← 返回外层` 回同屏；`全部机` 才看全量账本分组（聚焦视图隐藏跨机边）。
  - JSON 在 `D:\BrainMaker\大镖客2解包分析\export\story\state_graph_023_multism.json`，
    **不在 git 工作树**；HTML/生成器/渲染器在 `Source\tools\`，当前未跟踪，等用户提交。


## 随机事件可读性与一致性体检（2026-11-28 深夜，历史快照）

> **2026-11-29重审推翻旧PASS：** 本节原数字/范围不能作当前验收结论。最新入口和严格欠账见下节，以及[持续补缺台账](../docs/任务与剧情/RDR2_050_023_解析补缺_20261129.md)；`--quality`和独立监督尚未通过。

- `_check_state_graph_source.py`  **状态机四方对账**（源码写入 ↔ parser ↔ 手绘图 ↔ 逐行注释）。
  - 账本：主 switch 内每一次 `iLocal_XXX = N`（含 `++/--`）+ switch 外监视器/外部函数写入；
  - 对账：每条写入是否有图上的边/监视器/EXT/终止；每条边的 `source` 是否真的含该写入；
    节点 `case N L####` 是否对得上；parser 的 transitions 与图按变体/重复分账；
    节点框两两不重叠；边标签禁用 `否则/guard/tick/case`；
  - 输出：`_scratch/state_consistency_<050|023>.md`（硬冲突/复核/口径说明 + 写入全表）；
  - 用法：`python -X utf8 tools\_check_state_graph_source.py --all [--no-write]`（`--strict` 连复核项一起算失败）
  - 类别：只读断言（秒级；退出码 1 = 有硬冲突）；默认写 `_scratch` 报告，监督复核请加 `--no-write`
  - 当前（2026-11-30）：050（25 边/3 监视器/17 态）base PASS；023（12 态/13 边）base PASS；
    严格口径仍 FAIL（050 47 待核 + 17 旧图标题；023 39 + 5），不是结构冲突。

- `_check_event_docs.py`  **随机事件文档总闸门**：按 6 轴顺序调用（状态/可读性/阅读器/语义/命名/章节），任一失败即 exit 1。
  - 用法：`python -X utf8 tools\_check_event_docs.py`（`--documents-only` 只查章节；`--quality` 含 strict/quality）
  - 类别：只读断言（秒级；交付前跑这一条就够）

- `_check_beat_readability.py`  **逐行注释可读性体检**（口径 = `docs/随机事件文档_工作标准.md §4.1.3`）。
  - 检查：核心区空白、术语黑名单、无主语、`改写为/推测` 审稿腔、通用模板、过长注释；
  - 核心区：050 = L496–600 / L2249–2330 / L2331–3513 / L3065–3190；023 = L2225–3030；
  - 用法：`python -X utf8 tools\_check_beat_readability.py --all`（`--strict` 全量行也要 100% 覆盖）
  - 类别：只读断言（秒级；退出码 1 = 核心区有硬问题）
  - 当前：050 核心区 **842/842 = 100%**、023 **556/556 = 100%**；术语/无主语/审稿腔/通用模板均为 0。
    函数首行摘要 050 **878/878**、023 **759/759**。全量非空代码行 **18,798/18,798、16,431/16,431 = 100%**。
    模板空话（`系统处理一项/执行一个步骤/重复这一段…`）050 **524 = 5.2%**、023 **471 = 5.6%**；
    `--quality` 会把模板空话算硬失败，用于逐段清零；默认模式只报提示。

## 050/023严格补缺工具（2026-11-29，进行中）

> 下列测试程序自身的PASS不等于事件完成；真实命名/状态控制流欠账仍由quality/strict阻塞，独立监督尚未PASS。

| 脚本 | 输入 | 输出 | 类别 |
|---|---|---|---|
| [rdr2_var_audit.py](rdr2_var_audit.py) | 两事件真源、阅读器快照、[命名真身](rdr2_beat_names.json) | var/temp/param/func/field全量CSV与缺陷报告；`--no-write`只输出stdout | 源侧审计；`--strict`核精确证据，`--quality`还拒绝剩余待核/auto |
| [_check_var_audit.py](_check_var_audit.py) | 合成源码/证据/行段scope | 正负回归PASS/FAIL，无真实数据写入 | 只读体检 |
| [_check_event_docs.py](_check_event_docs.py) | 源账本/可读性/阅读器/语义/命名/两章真身及镜像 | **六轴**总检查；quality强制状态strict、命名quality、章节逐端点/出口/证据级及旧链覆写检查 | 正式总闸门，报告PASS不能代替监督 |
| [_check_event_docs_regression.py](_check_event_docs_regression.py) | 合成完整章节、状态图和总闸门路由 | 节点/全部出口/边端点/行号/错OCR/Jump分级/三轴遗漏正负回归 | 只读体检 |
| [rdr2_event_chapters.py](rdr2_event_chapters.py) | 最新源码账本、真实对白库存、人工核实的结果判据 | 两章docs真身与既有D盘镜像；--check逐字重算；--publish语义欠账拒发 | 正式唯一章节重建/发布前置入口，旧gen_entries/build_all不获验收 |
| [_check_reader_names.js](_check_reader_names.js) | 实际[阅读器外壳](rdr2_script_viewer_shell.html)的命名/悬浮函数 | 按作用域参数替换、原名模式不串注、函数摘要不冒充已核、字段解释断言 | Node只读体检 |
| [_check_beat_semantics.py](_check_beat_semantics.py) | 两事件源码、内存重建注释、人工语义约束 | 正例与注入错误负例、对白/逃离/计时全调用族覆盖 | 只读语义体检，不重建共享阅读器数据 |
| [rdr2_state_graph_source.py](rdr2_state_graph_source.py) | 两事件C源码 | 内存Ledger：hash、全switch/写入、helper别名与转发欠账、调用关系 | 正式解析库 |
| [rdr2_state_graph_build.py](rdr2_state_graph_build.py) | 源码账本、已核玩法标签 | 两事件多状态机JSON（经各事件薄入口调用） | 正式生成库，不将旧图种子当源码 |
| [rdr2_state_graph_050.py](rdr2_state_graph_050.py) | 050源码与单图解释 | 单图JSON证据、返回/清理/结束路径刷新 | 正式证据刷新 |
| [_check_state_graph_regression.py](_check_state_graph_regression.py) | 合成源码oracle、两事件实图内存副本 | 覆盖/假边/假case/调用遗漏/哈希/Jump分级等正负回归 | 只读回归，无磁盘注入 |

新增语义覆盖必须在阅读器构建链末尾应用，不能再被旧监督快照或通用清洗覆盖。
函数编号解释必须带beat作用域；不同事件同号函数不共享玩法意义。

## 随机事件台词调用链（2026-11-30 突破）

| 脚本 | 输入 | 输出 | 类别 |
|---|---|---|---|
| [rdr2_speech_trace.py](rdr2_speech_trace.py) | `大镖客2随机事件分析/01_原材料/01_游戏脚本/beat_*.c` + `raw/story/speech/audio_banks.lua` | `export/story/beat_speech_trace.csv`（调用点×候选名）、`beat_speech_callsites.csv`（调用点）、`speech_trace_stats.json` | 正式解析（符号求值 func_31→func_30→func_164） |
| [build_speech_classification.py](build_speech_classification.py) | `export/story/beat_speech_calls.csv`（分母）+ `beat_speech_callsites_<beat>.csv` + 已 ASR 的填充表 + `yldb_index.csv` | `export/story/speech_classification_<beat>.csv`（每行：kind/说话人/候选名/audio bank/sub key+EN+ZH/检索证明） | 正式交付表（2026-12-01 新增；050=123 行、025=219 行，分母不去重不抽样） |
| [rdr2_speech_report.py](rdr2_speech_report.py) | 上述 CSV/JSON | `docs/任务与剧情/RDR2_随机事件台词调用链.md` | 正式生成（报告） |
| [_check_speech_trace.py](_check_speech_trace.py) | `export/story/beat_speech_callsites.csv` + 源脚本 | 行号/函数/名字/统计/关键事件覆盖/负例 | 只读闸门（改过 trace/report 必跑） |
| [rdr2_bark_asr.py](rdr2_bark_asr.py) | 某 beat 的 `beat_speech_trace.csv` 名字 + `raw/story/speech/S_RE` 的 AWC | `export/story/<beat>_bark_raw.csv`（bank/stream/line_name/Whisper 转写） | 需 GPU；依赖 `_scratch/speech/vgmstream/vgmstream-cli.exe` |
| [rdr2_bark_match.py](rdr2_bark_match.py) | 上一步 raw CSV + 全量 `raw/story/lang/american/*.yldb` | `<beat>_bark_global.csv`（转写→字幕，优先事件库） | 全量字幕模糊匹配；154k 条约 1 分钟 |
| [rdr2_bark_join.py](rdr2_bark_join.py) | call site CSV + `<beat>_bark_global.csv` | `<beat>_callsite_text.csv`（逐调用点字幕） | context 归一 + 模糊回退 |
| [rdr2_bark_generic.py](rdr2_bark_generic.py) | PEDS 语音 bank（含 `VICTIMIZED_REACT`/`GENERIC_*` 等通用 bark） | `export/story/generic_bark_text.csv` | 通用 bark ASR；需 GPU |
| [rdr2_bark_fill.py](rdr2_bark_fill.py) | 上一步通用 bark 表 + `<beat>_callsite_text.csv` | `<beat>_callsite_text_filled.csv` | 用通用 bark 补 023/025 缺口 |
| [_check_bark_map.py](_check_bark_map.py) | 050/023/025 的 callsite_text CSV | 行数/有文本数/非语言标记/行号/context | 只读闸门（改过 bark 映射必跑） |

> 关键：台词名不是字面量，是 `func_164` 运行时拼的 `RE_<事件>_<地区>_V<n>_<语境>`；
> 旧 `rdr2_speech_link.py` 抓字面量，故 3,641/5,484 对不上。新工具已对 108 个 beat
> 产出 3,436 个调用点、6,719 个不同 speech name，详见报告。
