# -*- coding: utf-8 -*-
"""145P 视频 → 116 随机事件 beat 对照（B 站 BV1UP4y1a7Yg）。

数据来源：`_scratch/video_map_20261202/mapping_curated.csv`（2026-12-02 人工核对）。
只读模块，被 `rdr2_event_studio.py` 的 `/api/speech` 调用，给“台词一览”加 B 站分P链接。
非随机事件的 P 也保留（beat 为空串），方便查“这一 P 为什么没有 beat”。
"""
from __future__ import annotations

BV = "BV1UP4y1a7Yg"
VIDEO_URL = "https://www.bilibili.com/video/%s/" % BV

# (page, beat, 视频标题, same/variant/nonbeat, 高/中/低)
PAGES = [
    (2, 'beat_lost_friend', '1.走失的猎人', 'same', '高'),
    (3, 'beat_poisoned', '2.中毒者', 'same', '高'),
    (4, 'beat_friendly_outdoorsman', '3.植物学家', 'same', '高'),
    (5, 'beat_hostage_rescue', '4.拯救人质', 'same', '高'),
    (6, 'beat_campfire_ambush', '5.营地中伏', 'same', '高'),
    (7, 'beat_gang_camp_reminder', '6.营地警告', 'same', '高'),
    (8, 'beat_player_camp_attack', '7.营地攻击', 'same', '高'),
    (9, 'beat_drunk_camp', '8.营地的酒醉人', 'same', '高'),
    (10, 'beat_coach_robbery', '9.驿站马车被劫', 'same', '高'),
    (11, 'beat_rally', '10.迎新仪式', 'same', '高'),
    (12, 'beat_rally_setup', '11.仪式准备', 'same', '高'),
    (13, 'beat_rally_dispute', '12.仪式争执', 'same', '高'),
    (14, 'beat_animal_mauling', '13.野兽袭击', 'same', '高'),
    (15, 'beat_animal_mauling', '14.野兽袭击2', 'variant', '中'),
    (16, 'beat_animal_attack', '15.野兽围攻', 'same', '高'),
    (17, 'beat_treasure_hunter', '16.寻宝人', 'same', '高'),
    (18, 'beat_treasure_hunter', '17.寻宝人2', 'variant', '高'),
    (19, 'beat_booby_trap', '18.陷阱-莫弗里', 'same', '高'),
    (20, 'beat_booby_trap', '19.陷阱-瓜马岛', 'variant', '中'),
    (21, 'beat_odriscoll_town_encounter', '20.闲逛警告-奥德里斯科帮', 'same', '高'),
    (22, 'beat_bear_trap', '21.腿被捕兽夹夹住', 'same', '高'),
    (23, 'beat_stranded_rider', '22.抢马人', 'same', '高'),
    (24, 'beat_gold_panner', '23.淘金者', 'same', '高'),
    (25, 'beat_fleeing_trespasser', '24.逃跑的入侵者', 'same', '高'),
    (26, 'beat_crashed_wagon', '25.损坏的马车', 'same', '高'),
    (27, 'beat_outlaw_looter', '26.搜刮尸体的人', 'same', '高'),
    (28, 'beat_injured_rider', '27.受重伤的人', 'same', '高'),
    (29, 'beat_fussar_chase', '28.士兵追杀逃犯', 'same', '中'),
    (30, 'beat_trapped_woman', '29.尸体中活着的女人-莫弗里', 'same', '高'),
    (31, 'beat_sharp_shooter', '30.神枪手对决', 'same', '高'),
    (32, 'beat_sharp_shooter', '31.神枪手对决2', 'variant', '高'),
    (33, 'beat_locked_safe', '32.上锁的保险箱', 'same', '高'),
    (34, 'beat_bounty_transport', '33.赏金猎人', 'same', '高'),
    (35, 'beat_horse_race', '34.赛马', 'same', '高'),
    (36, 'beat_skipping_stones', '35.仍石头的男孩', 'same', '高'),
    (37, 'beat_chain_gang', '36.囚犯逃跑', 'same', '高'),
    (38, 'beat_parlor_ambush', '37.桥伏击', 'same', '中'),
    (39, 'beat_dead_bodies', '38.抛尸喂鳄鱼-夜行人', 'same', '高'),
    (40, '', '39.女人陷阱', 'unknown', '低'),
    (41, 'beat_torturing_captive', '40.虐待俘虏', 'same', '高'),
    (42, 'beat_moonshine_camp', '41.酿造私酒', 'same', '高'),
    (43, 'beat_player_camp_attack', '42.莫弗里袭击营地', 'variant', '中'),
    (44, 'beat_player_camp_stranger', '43.陌生女子', 'same', '高'),
    (45, 'beat_lost_man', '44.迷路的人', 'same', '高'),
    (46, 'beat_disabled_beggar', '45.盲人先知', 'same', '高'),
    (47, 'beat_injured_rider', '46.马上掉落的人', 'variant', '高'),
    (48, 'beat_prison_wagon', '47.马车囚犯-草莓镇女人', 'same', '高'),
    (49, 'beat_prison_wagon', '48.马车囚犯2-瓦伦丁医生', 'variant', '高'),
    (50, 'beat_coach_robbery', '49.马车抢劫-拉雷米帮', 'same', '高'),
    (51, 'beat_wagon_threat', '50.马车抢劫', 'same', '高'),
    (52, 'beat_kidnap_victim', '51.路见不平', 'same', '高'),
    (53, 'beat_hunter', '52.猎熊人', 'same', '高'),
    (54, 'beat_hunter', '53.猎狼人', 'variant', '高'),
    (55, 'beat_wild_man', '54.狼孩', 'same', '高'),
    (56, 'beat_foot_robbery', '55.拦路抢劫', 'same', '高'),
    (57, 'beat_train_holdup', '56.莱默恩火车抢劫', 'same', '高'),
    (58, 'beat_laramie_gang_rustling', '57.拉雷米帮杀牛', 'same', '高'),
    (59, 'beat_duel_winner', '58.快枪手决斗', 'same', '中'),
    (60, 'beat_town_widow', '59.哭泣的女人', 'same', '高'),
    (61, 'beat_posse_breakout', '60.解救比尔', 'same', '高'),
    (62, 'beat_outlaw_transport', '61.解救帮派成员（奥德里斯科帮）', 'same', '高'),
    (63, 'beat_arms_deal', '62.交易出错（黑吃黑）', 'same', '高'),
    (64, 'beat_checkpoint', '63.货物打劫', 'same', '高'),
    (65, 'beat_trapped_woman', '64.护花使者（困在马下的女人）', 'same', '高'),
    (66, 'beat_trapped_woman', '65.护花使者2', 'variant', '高'),
    (67, 'beat_boat_attack', '66.湖中抛尸', 'same', '高'),
    (68, 'beat_wealthy_couple', '67.黑人情侣遭袭--剥皮帮', 'same', '高'),
    (69, 'beat_voice', '68.疯狂的传教士', 'same', '中'),
    (70, 'beat_burning_bodies', '69.焚尸人', 'same', '高'),
    (71, 'beat_naked_swimmer', '70.钓鱼游泳的人', 'same', '高'),
    (72, 'beat_odriscoll_town_encounter', '71.道中埋伏(原奥德里斯科帮)', 'variant', '中'),
    (73, 'beat_stalking_shadows', '72.道中埋伏(夜行人)恐怖', 'same', '低'),
    (74, 'beat_del_lobo_posse', '73.道中埋伏(哮狼帮打劫)', 'same', '高'),
    (75, 'beat_wilderness_hanging', '74.道中埋伏(莫弗里帮打劫-悬吊的死者)', 'same', '高'),
    (76, 'beat_traffic_attack', '75.道中埋伏(莫弗里帮打劫)', 'same', '中'),
    (77, 'beat_traffic_attack', '76.道中埋伏(拉雷米帮)', 'same', '高'),
    (78, 'beat_savage_fight', '77.道中埋伏(剥皮帮打劫)', 'same', '中'),
    (79, 'beat_odriscoll_town_encounter', '78.道中埋伏(奥德里斯科帮)', 'variant', '中'),
    (80, 'beat_lone_prisoner', '79.带脚镣的囚犯', 'same', '中'),
    (81, 'beat_executions', '80.处决', 'same', '高'),
    (82, 'beat_dead_bodies', '81.吃瓜群众', 'same', '中'),
    (83, 'beat_stalking_shadows', '82.残忍的夜行人', 'same', '低'),
    (84, 'beat_savage_warning', '83.袭击准备', 'same', '低'),
    (85, 'beat_spooked_horse', '84.不幸的骑士(逃跑的马)', 'same', '高'),
    (86, 'beat_spooked_horse', '85.不幸的骑士(马踢主人)', 'variant', '高'),
    (87, 'beat_savage_aftermath', '86.剥皮帮袭击营地', 'same', '高'),
    (88, 'beat_people_in_need_snake_bite', '87.被蛇咬的人-吸出毒液', 'same', '高'),
    (89, 'beat_people_in_need_snake_bite', '88.被蛇咬的人', 'variant', '高'),
    (90, 'beat_savage_wagon', '89.被残害的马车和车夫--剥皮帮', 'same', '高'),
    (91, 'beat_wilderness_hanging', '90.被绑在树上的尸体', 'same', '高'),
    (92, 'beat_inbred_kidnap', '91.绑架女人-莫弗里帮', 'same', '高'),
    (93, '', '92.“傻吃猛涨”手册', 'unknown', '低'),
    (94, 'beat_lemoyne_town_encounter', '93.帮派威胁-莱默恩掠夺者', 'same', '高'),
    (95, '', '94.帮修士一把--支线任务', 'nonbeat', '高'),
    (96, 'beat_foot_robbery', '95被打劫的百姓-奥德里斯科帮', 'same', '高'),
    (97, 'beat_dark_alley_stabber', '96.追债人', 'same', '高'),
    (98, 'beat_lemoyne_town_encounter', '97.被欺压的百姓-莱默恩掠夺者', 'same', '高'),
    (99, 'beat_taunting', '98.被小孩子嘲讽下套', 'same', '中'),
    (100, 'beat_bronte_patrol', '99.勃朗特的手下', 'same', '高'),
    (101, 'beat_lost_drunk', '100.不认识路的酒鬼', 'same', '高'),
    (102, 'beat_town_confrontation', '101.草莓镇镇长', 'same', '低'),
    (103, 'beat_drunk_dueler', '102.单挑醉鬼', 'same', '高'),
    (104, 'beat_town_burial', '103.悼念死去的人', 'same', '中'),
    (105, 'beat_lost_dog', '104.丢失的狗狗', 'same', '高'),
    (106, 'beat_domestic_dispute', '105.夫妻吵架', 'same', '高'),
    (107, 'beat_public_hanging', '106.公开处刑-圣丹尼斯奥德里斯科帮', 'same', '高'),
    (108, 'beat_public_hanging', '107.公开处刑-瓦伦丁失足女或施暴人', 'variant', '高'),
    (109, 'beat_consequence', '108好人好报-蛇咬', 'same', '高'),
    (110, 'beat_consequence', '109.好人好报--陷阱夹', 'variant', '高'),
    (111, 'beat_dark_alley_ambush', '110.后巷行凶抢劫', 'same', '高'),
    (112, 'beat_on_the_run', '111.假药风波', 'same', '中'),
    (113, 'beat_police_chase', '112.警察当场枪决犯人', 'same', '中'),
    (114, 'beat_pickpocket', '113.警察抓小偷', 'same', '高'),
    (115, 'beat_intimidation_tactics', '114.酒吧威胁-莱默恩掠夺者', 'same', '高'),
    (116, 'beat_fleeing_family', '115.举家出逃', 'same', '高'),
    (117, 'beat_town_trouble', '116.莱默恩掠夺者放火', 'same', '低'),
    (118, 'beat_town_robbery', '117.旅馆抢劫', 'same', '高'),
    (119, 'beat_voice', '118.牧师', 'same', '低'),
    (120, 'beat_show_off', '119.男子打中自己的腿--炫耀新枪', 'same', '高'),
    (121, 'beat_piss_pot', '120.泼粪便', 'same', '高'),
    (122, 'beat_disabled_beggar', '121.乞丐', 'same', '高'),
    (123, 'beat_rat_infestation', '122.清理老鼠', 'same', '高'),
    (124, 'beat_dead_bodies', '123.清理尸体的人', 'same', '高'),
    (125, 'beat_wealthy_couple', '124.情侣遭抢劫-几率遇到阿拉伯精英马', 'same', '中'),
    (126, 'beat_peeping_tom', '125.偷窥-瓦伦丁1', 'same', '高'),
    (127, 'beat_peeping_tom', '126.偷窥-瓦伦丁2', 'variant', '高'),
    (128, 'beat_peeping_tom', '127.偷窥3-亚瑟专属-剧情第三章后触发', 'variant', '高'),
    (129, 'beat_dead_john', '128.瓦伦丁失足女连环杀人案', 'same', '高'),
    (130, 'beat_slum_ambush', '129.仙人跳', 'same', '高'),
    (131, 'beat_pickpocket', '130.小偷', 'same', '中'),
    (132, 'beat_bandito_breakout', '131.哮狼帮拿钱赎人', 'same', '中'),
    (133, 'beat_town_trouble', '132.哮狼帮骚扰城镇', 'same', '高'),
    (134, '', '133.亚瑟捐钱弄教堂', 'nonbeat', '高'),
    (135, 'beat_drown_murder', '134.淹死女人-范霍恩', 'same', '高'),
    (136, 'beat_drown_murder', '135.淹死女人-瓦伦丁施暴人', 'variant', '高'),
    (137, 'beat_rowdy_drunks', '136.一群醉鬼', 'same', '高'),
    (138, 'beat_town_burial', '137.葬礼', 'same', '高'),
    (139, 'beat_town_widow', '138.镇上寡妇指责亚瑟杀了她丈夫', 'same', '高'),
    (140, 'beat_street_fight', '139.醉汉打架', 'same', '高'),
    (141, 'beat_voice', '140.神婆', 'same', '低'),
    (142, 'beat_rally', '141.妇女选举拉票', 'same', '高'),
    (143, 'beat_disabled_beggar', '142.盲人乞丐', 'same', '高'),
    (144, '', '143.优生宣传', 'nonbeat', '中'),
    (145, 'beat_drunk_camp', '144.大叔遇到麻烦', 'same', '中'),
]

BY_BEAT: dict[str, list[tuple]] = {}
for _p in PAGES:
    if _p[1]:
        BY_BEAT.setdefault(_p[1], []).append(_p)


def url(page: int) -> str:
    """B 站分P链接；page 是 145P 里的页码。"""
    return "%s?p=%d" % (VIDEO_URL, int(page))


def pages_for(beat: str) -> list[dict]:
    """该 beat 在视频里的全部分P；同一事件可能有多个变体/前后段。"""
    out = []
    for page, b, title, relation, confidence in BY_BEAT.get(beat, []):
        out.append({
            "page": page,
            "title": title,
            "relation": relation,
            "confidence": confidence,
            "url": url(page),
        })
    rank = {"高": 0, "中": 1, "低": 2}
    out.sort(key=lambda x: (rank.get(x["confidence"], 9), x["page"]))
    return out


def first_page(beat: str) -> dict | None:
    pages = pages_for(beat)
    return pages[0] if pages else None


def page_beat(page: int) -> str:
    for p, b, _t, _r, _c in PAGES:
        if p == int(page):
            return b
    return ""
