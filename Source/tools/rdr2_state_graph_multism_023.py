# -*- coding: utf-8 -*-
"""生成 023 瓦伦丁女杀手的多状态机 JSON（rdr2-state-graph-multism/v1）。

结构：
  machines[]   每个状态变量一个 State Machine；M4 用 parent=M1 / parent_state=4 嵌在 M1.4 内
  cross_edges[] 跨变量写入；source 保留行号
  layout{}      画布/框/节点坐标；渲染器只读坐标，不写死事件

用法：
  python -X utf8 tools\\rdr2_state_graph_multism_023.py
  python -X utf8 tools\\rdr2_state_graph_multism_023.py --check
"""
import json
import sys
from pathlib import Path

ROOT = Path(r"D:\BrainMaker\大镖客2解包分析")
OUT = ROOT / "export" / "story" / "state_graph_023_multism.json"


def N(nid, title, details, source="", kind="state", terminal=False):
    return {"id": nid, "title": title, "details": details, "source": source,
            "kind": kind, "terminal": terminal}


def E(eid, frm, to, condition, label, source, style="solid", kind="switch"):
    return {"id": eid, "from": frm, "to": to, "condition": condition,
            "label": label, "source": source, "style": style, "kind": kind}


# ---------- 机器与节点 ----------
M1_NODES = [
    N("0", "0 加载资源", ["游戏加载场景/角色资源", "加载完才继续"], "L450"),
    N("1", "1 事件准备", ["游戏定位女人/尸体/触发区", "准备开始"], "L456"),
    N("3", "3 布置场景", ["玩家看不到", "系统摆好触发区/镜头/追踪点"], "L474"),
    N("4", "4 事件开始", ["女人在街上叫住玩家", "主事件开始运行"], "L509/L712"),
]
M1_EDGES = [
    E("E1", "0", "1", "系统加载完场景/角色资源", "资源加载完成", "L451"),
    E("E2", "1", "3", "系统初始化完事件参数", "初始化完成", "L467"),
    E("E3", "3", "4", "系统布置完触发区/镜头/追踪点", "布置完成", "L509"),
]

M2_NODES = [
    N("0", "0 她喊住玩家", ["她开口喊住玩家", "看玩家反应"], "L6443"),
    N("1", "1 确认状态", ["她问玩家：你还好吗"], "L6452"),
    N("2", "2 给钱 / 道谢", ["她把钱给玩家", "玩家向她道谢"], "L6475/L6523"),
    N("3", "3 负面收场", ["她说难听话/离开", "事件收场"], "L6482", "failure", True),
]
M2_EDGES = [
    E("E7", "2", "3", "她给完钱/道谢结束", "给完钱/道谢结束", "L6458/6509"),
]

M3_NODES = [
    N("0", "0 她喊话", ["她大声喊人"], "L6610"),
    N("1", "1 她给钱", ["她说：给你钱"], "L6621"),
    N("2", "2 她求救", ["她喊：救命"], "L6631"),
    N("3", "3 最后机会", ["她喊：最后机会"], "L6641"),
    N("4", "4 她惊恐", ["她惊恐"], "L6651"),
    N("5", "5 她尖叫", ["她尖叫"], "L6660"),
    N("6", "6 喊话结束", ["她停止喊话"], "L6669", "end", True),
]
M3_EDGES = [
    E("E11", "0", "1", "她喊话后停顿 1 秒", "喊话后停 1 秒", "L6617"),
    E("E12", "1", "2", "给钱的话说完 4.5 秒", "给钱说完 4.5 秒", "L6628"),
    E("E13", "2", "3", "求救的话说完 3 秒", "求救说完 3 秒", "L6638"),
    E("E14", "3", "4", "最后机会说完 6 秒", "最后机会 6 秒", "L6648"),
    E("E15", "4", "5", "惊恐的话说完 4 秒", "惊恐说完 4 秒", "L6657"),
    E("E16", "5", "6", "尖叫声结束", "尖叫结束", "L6666"),
]

M4_NODES = [
    N("0", "0 女人求助", ["她拦住玩家：帮帮我", "我会付钱"], "L2227"),
    N("1", "1 跟她上楼", ["玩家跟女人进酒馆、上楼"], "L2238"),
    N("3", "3 看到尸体", ["她解释：不杀他", "死的就是我"], "L2297"),
    N("4", "4 求处理尸体", ["她承诺把钱都给玩家"], "L2339"),
    N("7", "7 玩家回应", ["她等玩家回答", "可答应/拒绝/动手/报警"], "L2403"),
    N("8", "8 她翻脸/逃跑", ["她拔刀/逃跑", "她的结局"], "L2459…", "failure", True),
    N("9", "9 她跑掉了", ["她跑远", "她的结局"], "L2734/L2743", "failure", True),
    N("10", "10 她掏钱", ["她把钱袋递给玩家", "她的结局"], "L2870", "end", True),
    N("11", "11 玩家走开", ["她放弃请求", "她的结局"], "L2934", "end", True),
    N("12", "12 收下报酬", ["玩家收下钱并道谢", "她的结局"], "L6475", "end", True),
    N("13", "13 玩家拒绝", ["她收场离开", "她的结局"], "L2886", "end", True),
    N("14", "14 事件结束", ["她死/逃/被抓", "任务清掉"], "L2817…", "cleanup", True),
    N("EXT", "EXT 外部阶段", ["外部写入汇总", "接到14/12"], "L708/L6523/L6475", "external"),
]
M4_EDGES = [
    E("E17", "0", "1", "动画场景加载完成", "动画加载完成", "L2235"),
    E("E18", "1", "3", "玩家跟她进入房间并看见尸体（推断靠近）", "玩家跟到房间", "L2293", "inferred"),
    E("E19", "3", "4", "玩家在尸体旁停留 4 秒且视线可见", "停留4秒/看见尸体", "L2336"),
    E("E20", "4", "14", "她演到逃跑节拍", "她演到逃跑节拍", "L2387/L2399"),
    E("E21", "4", "7", "（推断）她提出请求后，玩家转向她回应", "推断：玩家回应", "非源码/推断", "inferred"),
    E("E22", "7", "8", "玩家拒绝她或对她动手", "玩家拒绝/动手", "L2459…"),
    E("E23", "7", "9", "玩家没拦住，她跑出 7 米", "她跑出7米", "L2734/L2743"),
    E("E24", "7", "10", "玩家收下她递来的钱", "玩家收下钱", "L2870"),
    E("E25", "7", "11", "玩家走出 20 米", "玩家走出20米", "L2934"),
    E("E26", "7", "13", "玩家拒绝她", "玩家拒绝她", "L2886"),
    E("E27", "7", "14", "她死/逃/被抓", "她死/逃/被抓", "L2817…"),
    E("E35", "7", "7", "她被打/被套索/被捆绑（玩家造成）", "被打/套索/捆绑→仍在7", "L7066–L7084", "self"),
    E("E29", "EXT", "14", "其他阶段触发收尾", "其他阶段收尾", "L708/L6523"),
    E("E30", "EXT", "12", "玩家向她道谢/收钱", "玩家道谢/收钱", "L6475"),
]

M5_NODES = [
    N("0", "0 加载事件资源", ["游戏加载场景/角色资源"], "L943"),
    N("1", "1 资源就绪", ["资源到位，事件可开始"], "L952", "end", True),
]
M5_EDGES = [E("E31", "0", "1", "系统加载完场景/角色资源", "资源加载完成", "L952")]

M6_NODES = [N("0", "0 检查任务对象", ["游戏确认任务对象已生成", "玩家看不到"], "L1197")]

M7_NODES = [
    N("0", "0", ["次"], "820++"),
    N("1", "1", ["次"], "820++"),
    N("2", "2", ["次"], "820++"),
    N("3", "3", ["次"], "820++"),
]
M7_EDGES = [
    E("E32", "0", "1", "她做出第一次反应", "第一次反应", "820++"),
    E("E33", "1", "2", "她做出第二次反应", "第二次反应", "820++"),
    E("E34", "2", "3", "她做出第三次反应", "第三次反应", "820++/bit24"),
]

MACHINES = [
    {"id": "M1", "var": "iLocal_648", "cases": "0/1/3/4", "name": "事件阶段推进", "role": "outer",
     "parent": None, "entry": "0", "color": "#a879e0",
     "contains": [{"machine": "M4", "at_state": "4"}],
     "nodes": M1_NODES, "edges": M1_EDGES},
    {"id": "M2", "var": "iLocal_431", "cases": "0/1/2/3", "name": "交涉与报酬", "role": "sibling",
     "parent": None, "entry": "0", "color": "#e39a55",
     "nodes": M2_NODES, "edges": M2_EDGES},
    {"id": "M3", "var": "iLocal_816", "cases": "0–6", "name": "她的喊话 / 呼救", "role": "sibling",
     "parent": None, "entry": "0", "color": "#d86b7c",
     "nodes": M3_NODES, "edges": M3_EDGES},
    {"id": "M4", "var": "iLocal_647", "cases": "0/1/3/4/7", "name": "主事件", "role": "inner",
     "parent": "M1", "parent_state": "4", "entry": "0", "color": "#4d9fd0",
     "nodes": M4_NODES, "edges": M4_EDGES},
    {"id": "M5", "var": "iLocal_646", "cases": "0/1", "name": "事件资源加载", "role": "helper",
     "parent": None, "entry": "0", "color": "#4fb3ad",
     "nodes": M5_NODES, "edges": M5_EDGES},
    {"id": "M6", "var": "iLocal_649", "cases": "0", "name": "任务对象检查", "role": "helper",
     "parent": None, "entry": "0", "color": "#8aa0b2",
     "nodes": M6_NODES, "edges": []},
    {"id": "M7", "var": "iLocal_820", "cases": "0（计数器）", "name": "她的反应计数", "role": "helper",
     "parent": None, "entry": "0", "color": "#b3c45f",
     "nodes": M7_NODES, "edges": M7_EDGES},
]

CROSS = [
    {"id": "X1", "from": {"machine": "M1", "node": "4"}, "to": {"machine": "M4", "node": "0"},
     "condition": "M1.4 事件开始，游戏启动主事件", "label": "事件开始：启动 M4",
     "source": "L712", "style": "call"},
    {"id": "X2", "from": {"machine": "M1", "node": "4"}, "to": {"machine": "M4", "node": "7"},
     "condition": "玩家走到女人 3.5 米内且视线可见，或与女人/男人交互",
     "label": "进入玩家回应", "source": "L553", "style": "write"},
    {"id": "X3", "from": {"machine": "M1", "node": "4"}, "to": {"machine": "M2", "node": "1"},
     "condition": "玩家靠近女人并开始与她交涉", "label": "进入交涉",
     "source": "L541", "style": "write"},
    {"id": "X4", "from": {"machine": "M4", "node": "7"}, "to": {"machine": "M2", "node": "2"},
     "condition": "玩家在回应中选择给钱/收尾（人工归纳）", "label": "进入交涉结算",
     "source": "L2907/L2924", "style": "write"},
    {"id": "X5", "from": {"machine": "M2", "node": "2"}, "to": {"machine": "M4", "node": "12"},
     "condition": "玩家收下她递来的钱并道谢（人工归纳）", "label": "按帮她结束",
     "source": "L6475", "style": "write"},
    {"id": "X6", "from": {"machine": "M2", "node": "2"}, "to": {"machine": "M4", "node": "14"},
     "condition": "交涉结束/她离开（人工归纳）", "label": "事件结束",
     "source": "L6523", "style": "write"},
    {"id": "X7", "from": {"machine": "M1", "node": "4"}, "to": {"machine": "M4", "node": "14"},
     "condition": "玩家在场景里打断/她离开", "label": "场景收尾",
     "source": "L708", "style": "write"},
]

LAYOUT = {
    "canvas": {"w": 2800, "h": 1900},
    "frames": {
        "M1": {"x": 60, "y": 110, "w": 1200, "h": 300},
        "M2": {"x": 2020, "y": 110, "w": 700, "h": 560},
        "M3": {"x": 2020, "y": 710, "w": 700, "h": 700},
        "M4": {"x": 60, "y": 480, "w": 1900, "h": 960},
        "M5": {"x": 60, "y": 1490, "w": 600, "h": 270},
        "M6": {"x": 700, "y": 1490, "w": 450, "h": 270},
        "M7": {"x": 1180, "y": 1490, "w": 560, "h": 270},
    },
    "nodes": {
        "M1": {"0": [110, 200, 220, 110], "1": [400, 200, 220, 110],
               "3": [690, 200, 220, 110], "4": [980, 200, 220, 110]},
        "M2": {"0": [2070, 205, 280, 90], "1": [2070, 315, 280, 90],
               "2": [2070, 425, 280, 90], "3": [2070, 535, 280, 90]},
        "M3": {"0": [2070, 770, 280, 66], "1": [2070, 850, 280, 66],
               "2": [2070, 930, 280, 66], "3": [2070, 1010, 280, 66],
               "4": [2070, 1090, 280, 66], "5": [2070, 1170, 280, 66],
               "6": [2070, 1250, 280, 66]},
        "M4": {"0": [160, 550, 220, 105], "1": [160, 710, 220, 105],
               "3": [160, 870, 220, 105], "4": [160, 1030, 220, 105],
               "7": [720, 870, 230, 105], "8": [1430, 550, 230, 95],
               "9": [1430, 690, 230, 95], "10": [1430, 830, 230, 95],
               "11": [1430, 970, 230, 95], "12": [1430, 1110, 230, 95],
               "13": [1430, 1250, 230, 95], "14": [160, 1250, 220, 105],
               "EXT": [400, 1320, 240, 100]},
        "M5": {"0": [110, 1540, 220, 100], "1": [390, 1540, 220, 100]},
        "M6": {"0": [760, 1540, 300, 100]},
        "M7": {"0": [1210, 1595, 82, 62], "1": [1325, 1595, 82, 62],
               "2": [1440, 1595, 82, 62], "3": [1555, 1595, 82, 62]},
    },
}

DATA = {
    "schema": "rdr2-state-graph-multism/v1",
    "meta": {
        "event": "beat_dark_alley_stabber",
        "no": 23,
        "cn": "瓦伦丁女杀手",
        "en": "Dark Alley Stabber",
        "title": "瓦伦丁女杀手 · 多状态机事件图",
        "root_machine": "M1",
        "counts": {
            "machines": len(MACHINES),
            "nodes": sum(len(m["nodes"]) for m in MACHINES),
            "edges": sum(len(m["edges"]) for m in MACHINES),
            "cross_edges": len(CROSS),
            "monitors": 0,
        },
        "notes": [
            "每个状态变量 = 一个 State Machine；M4 用 parent=M1 / parent_state=4 嵌在 M1.4 内。",
            "solid=机内顺序；write=父/其他变量写状态；inferred=人工推断，不是源码赋值；self=自环。",
            "8–13 在 iLocal_647 中只写不读，是本变量终点；没有 8→14。",
            "EXT 是外部写入汇总，不是监听器；本图没有持续监视器。",
        ],
    },
    "machines": MACHINES,
    "cross_edges": CROSS,
    "layout": LAYOUT,
}


def main(argv):
    check = "--check" in argv
    OUT.parent.mkdir(parents=True, exist_ok=True)
    if not check:
        OUT.write_text(json.dumps(DATA, ensure_ascii=False, indent=2), encoding="utf-8")
    # 校验
    ids = {m["id"] for m in MACHINES}
    errs = []
    for m in MACHINES:
        nids = {n["id"] for n in m["nodes"]}
        for e in m["edges"]:
            if e["from"] not in nids or e["to"] not in nids:
                errs.append(f"{m['id']} {e['id']} 节点引用无效")
        if m.get("parent") and m["parent"] not in ids:
            errs.append(f"{m['id']} parent 无效")
    for c in CROSS:
        if c["from"]["machine"] not in ids or c["to"]["machine"] not in ids:
            errs.append(f"{c['id']} machine 无效")
    if errs:
        print("[check] FAIL")
        for e in errs:
            print(" -", e)
        return 1
    print(f"[check] PASS {len(MACHINES)} machines / {DATA['meta']['counts']['nodes']} nodes / "
          f"{DATA['meta']['counts']['edges']} edges / {len(CROSS)} cross_edges")
    if not check:
        print("[json]", OUT)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))