# -*- coding: utf-8 -*-
"""beat 脚本里出现的 RDR2 全局变量 —— 只收能由脚本用法证实的几条。

`Global_35` / `Global_36` 不属于反编译出来的 `iLocal_*` 局部变量，所以
`rdr2_beat_gvar_gloss` 的用法归纳表里没有它们；阅读器悬浮提示要靠这张表补上。

证据（`beat_injured_rider.c`）：
  - `Global_35` 被当实体用：`ENTITY::IS_ENTITY_IN_VOLUME(Global_35, ...)`（func_633），
    也在 `func_31(Global_35, 伤者, ...)` 里当"说话人"——就是玩家自己的 ped。
  - `Global_36` 被当坐标用：`BUILTIN::VDIST(Global_36, ENTITY::GET_ENTITY_COORDS(...))`（func_633）
    ——玩家位置。

**只加有证据的**；其它 `Global_*`（如 `Global_1310750` 等大结构）语义未证实，宁可留空。
"""
GLOBAL_GLOSS = {
    'Global_35': '玩家角色（玩家自己的 ped）——常当说话人/听者，或放进 volume、距离判定',
    'Global_36': '玩家坐标（Vector3）——常与 GET_ENTITY_COORDS 做 VDIST',
}
