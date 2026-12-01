#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""源码账本 ↔ 单/多机 JSON ↔ 旧解析器 ↔ 注释快照对账（只读体检）。

多机按全部事件局部switch lvalue检查：声明/聚合字段初值、表达式、++/--、
直接helper唯一槽位别名、节点全集合、全部call/inline、return与真正END路径。
源码快照hash使用UTF-8解码文本+LF通用换行规范。native/Stack出方向、
参数/结构体状态候选、Jump缺损与玩法待核是明确债项；--strict必须FAIL。
非strict PASS仅表示声明的机械提取口径，不是完整解析或语义PASS。

这不是"看图说话"的检查，而是拿源码里的每一次状态写入当账本，逐条对：
  1. 源码写入：`iLocal_XXX = N`（含主 switch 内、异常监视器、外部函数）；
  2. parser：`beats_dossier_enhanced.json` 的 transitions（按 to 值配对，行号不可信）；
  3. 手绘图：`export/story/state_graph_*.json` 的 nodes/edges；
  4. 逐行注释：`export/script_viewer/data/<beat>.js` 的 notes。

判定分四类：
  * 硬冲突：写入没进图、边指的行不含对应写入、节点 case 行对不上、parser 边缺失且不是变体；
  * 口径差异：短版/不下马版等变体边（必须在 EVENTS.variant_edges 里声明）；
  * 合并写入：同一 (from,to) 多次写，图只画一条边，但 source 必须列全行号；
  * 复核项：节点标题与 case 行注释没有共同词（人工改到有共同词为止）。

用法：
    python -X utf8 tools/_check_state_graph_source.py --event 050
    python -X utf8 tools/_check_state_graph_source.py --all
    python -X utf8 tools/_check_state_graph_source.py --event 023 --strict

退出码 1 = 有硬冲突（或 --strict 下有复核项）。
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from collections import Counter
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
ROOT = Path(os.environ.get("RDR2_ROOT") or r"D:/BrainMaker/大镖客2解包分析")
sys.path.insert(0, str(TOOLS))

import rdr2_state_graph as graph_tool  # noqa: E402
from rdr2_state_graph_source import Ledger, check_write_edges, source_lines
import rdr2_state_graph_multism as multism_tool

DOSSIER = ROOT / "export" / "story" / "beats_dossier_enhanced.json"
REPORT_DIR = ROOT / "_scratch"

EVENTS = {
    "050": {
        "beat": "beat_injured_rider",
        "source": ROOT / "raw" / "script_full" / "1491.50" / "beat_injured_rider.c",
        "var": "iLocal_886",
        "graph": ROOT / "export" / "story" / "state_graph_050.json",
        "notes": ROOT / "export" / "script_viewer" / "data" / "beat_injured_rider.js",
        "variant": "long",
        # 图注已声明不在本图：不下马版 3→19、短版 11→18
        "variant_edges": {(3, 19), (11, 18)},
        "region": (2331, 3513),
    },
    "023": {
        "beat": "beat_dark_alley_stabber",
        "source": ROOT / "大镖客2随机事件分析" / "01_原材料" / "01_游戏脚本" / "beat_dark_alley_stabber.c",
        "var": "iLocal_647",
        "graph": ROOT / "export" / "story" / "state_graph_023.json",
        "notes": ROOT / "export" / "script_viewer" / "data" / "beat_dark_alley_stabber.js",
        "variant": "source",
        "variant_edges": set(),
        "region": (2225, 3030),
    },
    "025": {
        "beat": "beat_dead_john",
        "source": ROOT / "大镖客2随机事件分析" / "01_原材料" / "01_游戏脚本" / "beat_dead_john.c",
        "var": "iLocal_1026",
        "graph": ROOT / "export" / "story" / "state_graph_025.json",
        "notes": ROOT / "export" / "script_viewer" / "data" / "beat_dead_john.js",
        "variant": "source",
        "variant_edges": set(),
        "region": (3283, 3950),
    },
}

STATEMENT = re.compile(r"^\s*(?:case\b|switch\b|if\b|else\s+if\b|for\b|while\b|return\b|break\b|"
                       r"[A-Z][A-Z0-9_]*::|\w+\s*=|func_\d+|TASK::|PED::|ENTITY::|ANIMSCENE::)")
BANNED_LABEL = ("否则", "guard", "tick", "case ", "赋值", "写入", "外部写", "状态迁移")

TITLE_STOP = set("的了是在和与或对把被让给从到就都也还又很更最这那一个"
                 "玩家系统医生伤者女人她他它事件阶段状态步骤时候之后之前里面外面这里那里")


def load_js(path: Path) -> dict:
    text = path.read_text(encoding="utf-8")
    return json.JSONDecoder().raw_decode(text[text.index("=") + 1:])[0]


def load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def substantive(line: str) -> bool:
    t = line.strip()
    if not t or t in ("{", "}", "};", "break;", "else", "#pragma region Statics", "#pragma endregion"):
        return False
    if t.startswith("//") or t.startswith("#"):
        return False
    return bool(STATEMENT.match(t))


def match_brace(text: str, open_pos: int) -> int:
    depth = 0
    i = open_pos
    in_str = None
    while i < len(text):
        ch = text[i]
        if in_str:
            if ch == "\\":
                i += 2
                continue
            if ch == in_str:
                in_str = None
            i += 1
            continue
        if ch in ('"', "'"):
            in_str = ch
            i += 1
            continue
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return i
        i += 1
    return -1


def scan_writes(lines: list[str], var: str) -> tuple[list[dict], list[dict], int, int]:
    """返回 (主 switch 内写入, switch 外写入, switch 起行, switch 止行)。"""
    ledger = Ledger("\n".join(lines))
    switches = [s for s in ledger.switches if s['var'] == var]
    if not switches:
        raise ValueError(f"missing source switch {var}")
    main, external = [], []
    for w in ledger.scan(var):
        if w['initialization']:
            continue  # single graph excludes declarations; multism verifies them
        rec = {**w, 'main': w['case'] is not None,
               'case': int(w['case']) if w['case'] is not None and w['case'].lstrip('-').isdigit() else w['case'],
               'to': int(w['to']) if w['to'].lstrip('-').isdigit() else w['to']}
        (main if rec['main'] else external).append(rec)
    return main, external, min(s['line'] for s in switches), max(ledger.line(s['end']) for s in switches)


def edge_lines(edge: dict) -> list[int]:
    return [int(x) for x in re.findall(r"L(\d+)", edge.get("source", ""))]


def note_at(notes: dict, line: int) -> str:
    v = notes.get(str(line))
    return v[1] if isinstance(v, (list, tuple)) and len(v) > 1 else ""


def bigrams(text: str) -> set[str]:
    text = re.sub(r"[\s0-9A-Za-z_()（）,，.。:：;；、/\\'\"“”‘’\-—→×]+", "", text)
    out = set()
    for i in range(len(text) - 1):
        a, b = text[i], text[i + 1]
        if a in TITLE_STOP and b in TITLE_STOP:
            continue
        out.add(a + b)
    return out


def check_known_semantic_regressions(graph: dict, key: str) -> list[str]:
    """Finite independently sourced facts; deliberately NOT a general semantic PASS."""
    errors=[]; nodes={n['id']:n for n in graph.get('nodes',[])}
    if key=='023':
        title=graph.get('meta',{}).get('title','')
        if '暗巷捅人' not in title or '女杀手' in title: errors.append('023 known wrong event identity')
        source_titles={'0':'行凶','1':'凶手','3':'计时','4':'凶手','7':'干预'}
        for nid,word in source_titles.items():
            if word not in nodes.get(nid,{}).get('title',''): errors.append(f'023 known source gameplay mismatch node {nid}')
        if any(nodes.get(str(n),{}).get('kind')!='external' for n in range(8,15)):
            errors.append('023 external targets falsely promoted to source cases')
    elif key=='050':
        # 050 专用已知事实。此处原为 else，导致 025 等事件被套上 050 的
        # 节点号与文案断言（025 根本没有 9/12/15/16/18 号节点）。
        facts={'0':('当帧','等待'),'11':('等待','已摔'),'12':('0.1','玩家扶起'),
               '13':('准备','玩家扛着伤者走'),'15':('重置','10 秒限时'),'9':('启动','演出完进'),
               '16':('独立','手术结束后'),'8':('进入','说完话 2 秒'),'18':('放弃','不能再被扛')}
        for nid,(required,banned) in facts.items():
            n=nodes.get(nid,{}); text=n.get('title','')+' '.join(n.get('details',[]))
            if required not in text or banned in n.get('title',''): errors.append(f'050 known source gameplay mismatch node {nid}')
        for e in graph.get('edges',[]):
            if (e.get('from'),e.get('to'))==('9','16') and '开始' not in e.get('label',''):
                errors.append('050 SURGERY_DROPOFF starts before16, not completion')
            if 'L8062' in e.get('source','') and not all(word in e.get('label','') for word in ('计时','当帧','无语音')):
                errors.append('050 occlusion is current-frame predicate, not continuous25s')
    return errors


def validate_terminal_edge(edge: dict, ledger: Ledger, var: str) -> list[str]:
    errors=[]; lns=set(source_lines(edge))
    returns=[r for r in re.finditer(r'\breturn\s+true\s*;',ledger.code)
             if any(c['var']==var and c['case']==str(edge.get('from')) for c in ledger.contexts(r.start()))]
    expected={ledger.line(r.start()) for r in returns}
    if not expected or not expected.issubset(lns): errors.append('terminal source-case return coverage mismatch')
    owner=next((s['function'] for s in ledger.switches if s['var']==var),None)
    proof=False
    for call in ledger.calls:
        if call['function']!=owner or call['line'] not in lns: continue
        # Only an actual success guard permits a callee return to end the thread.
        guards=[g for g in re.finditer(r'\bif\s*\(\s*'+re.escape(owner or '')+r'\s*\(\s*\)\s*\)\s*\{',ledger.code) if g.start()<=call['pos']<g.end()]
        for guard in guards:
            b=ledger.code.rfind('{',guard.start(),guard.end())
            for cleanup_call in ledger.calls:
                if not (b<cleanup_call['pos']<ledger.braces[b]) or cleanup_call['line'] not in lns: continue
                f=next((f for f in ledger.functions if f['name']==cleanup_call['function']),None)
                if not f: continue
                if any(f['body']<t.start()<f['end'] and ledger.line(t.start()) in lns for t in re.finditer(r'\bSCRIPT::TERMINATE_THIS_THREAD\s*\(',ledger.code)):
                    proof=True
    if not proof: errors.append('terminal lacks source-backed success-call/cleanup/thread path')
    return errors


def check_multism_data(data: dict, ledger: Ledger) -> list[str]:
    errors = multism_tool.validate(data) + check_write_edges(data, ledger)
    machines = {m['id']: m for m in data.get('machines', [])}
    by_var = {m['var']: m for m in machines.values()}
    for m in machines.values():
        expected = {}
        for s in ledger.switches + ledger.alias_switches:
            if s['var'] == m['var']:
                for c in s['cases']:
                    expected.setdefault(c['value'], []).append(c['line'])
        if m.get('alias_case_sites',[]) != [s for s in ledger.alias_switches if s['var']==m['var']]:
            errors.append(f"{m['id']}: helper alias case evidence mismatch")
        got = {n['id']: n.get('case_lines', []) for n in m['nodes'] if n.get('case_lines')}
        if got != expected:
            errors.append(f"{m['id']}: case coverage/source mismatch")
        allowed_nodes=set(expected)
        for w in ledger.writes:
            if w['var']!=m['var']: continue
            allowed_nodes.add(w['to'])
            other=[c for c in w['contexts'] if c['var'] in by_var and c['var']!=w['var']]
            if w['initialization']: allowed_nodes.add('INIT')
            elif w['case'] is not None: allowed_nodes.add(w['case'])
            elif not other: allowed_nodes.add('EXT')
        if any(any(c['var']==m['var'] for c in ledger.contexts(r.start())) for r in re.finditer(r'\breturn\s+true\s*;',ledger.code)):
            allowed_nodes.add('RETURN_TRUE')
        if {n['id'] for n in m['nodes']} != allowed_nodes:
            errors.append(f"{m['id']}: source node-set mismatch (invented/missing targets)")
        for n in m['nodes']:
            if n['id']=='default' and n.get('kind')!='default': errors.append(f"{m['id']}: default is branch, not numeric state")
            if n.get('case_lines'):
                evidence = '/'.join((f"default L{ln}" if n['id']=='default' else f"case {n['id']} L{ln}") for ln in n['case_lines'])
                if n.get('source') != evidence: errors.append(f"{m['id']}/{n['id']}: case source text mismatch")
        expected_returns = Counter((c['case'],ledger.line(r.start()),ledger.case_grade(r.start())) for r in re.finditer(r'\breturn\s+true\s*;',ledger.code)
                                   for c in ledger.contexts(r.start()) if c['var']==m['var'])
        got_returns = Counter((e['from'],ln,e.get('source_case_status')) for e in m['edges'] if e.get('kind')=='return' for ln in source_lines(e))
        if expected_returns != got_returns: errors.append(f"{m['id']}: return coverage mismatch")
        if m.get('parent'):
            p = machines.get(m['parent'])
            pair = {'machine': m['id'], 'at_state': m.get('parent_state')}
            if not p or pair not in p.get('contains', []):
                errors.append(f"{m['id']}: parent/contains mismatch")
            if not any(e.get('style') == 'call' and e.get('from') == {'machine': m['parent'], 'node': m.get('parent_state')}
                       and e.get('to', {}).get('machine') == m['id'] for e in data.get('cross_edges', [])):
                errors.append(f"{m['id']}: parent lacks source-backed call")
        for c in m.get('contains', []):
            child = machines.get(c.get('machine'))
            if not child or child.get('parent') != m['id'] or child.get('parent_state') != c.get('at_state'):
                errors.append(f"{m['id']}: contains/child mismatch")
        chain, cur = set(), m
        while cur and cur.get('parent'):
            if cur['id'] in chain:
                errors.append(f"{m['id']}: cyclic parent graph"); break
            chain.add(cur['id']); cur = machines.get(cur['parent'])
        for n in m['nodes']:
            if n.get('terminal'):
                errors.append(f"{m['id']}/{n['id']}: no source proof for terminal badge")
        for e in m.get('edges', []):
            if e.get('kind') in ('write', 'initialization'):
                if not e.get('write_ids'): errors.append(f"{m['id']}/{e['id']}: missing write ids")
            elif e.get('kind') == 'return':
                lns = source_lines(e)
                matches = [r for r in re.finditer(r'\breturn\s+true\s*;', ledger.code)
                           if ledger.line(r.start()) in lns and any(c['var'] == m['var'] and c['case'] == e['from'] for c in ledger.contexts(r.start()))]
                if len(matches) != len(lns) or not lns or e['to'] != 'RETURN_TRUE':
                    errors.append(f"{m['id']}/{e['id']}: invalid return evidence (not thread END)")
            else:
                errors.append(f"{m['id']}/{e['id']}: unsupported/unproved edge kind")
    for e in data.get('cross_edges', []):
        if e.get('style') == 'write':
            if not e.get('write_ids'): errors.append(f"{e['id']}: missing cross write ids")
            continue
        if e.get('style') != 'call':
            errors.append(f"{e['id']}: unproved cross edge style"); continue
        target = machines.get(e.get('to', {}).get('machine'))
        src = machines.get(e.get('from', {}).get('machine'))
        valid = False
        if target and src and e.get('to',{}).get('node') == target.get('entry'):
            for sw in ledger.switches:
                if sw['var'] != target['var']: continue
                if e.get('kind') == 'inline':
                    candidates = [{'line': sw['line'], 'contexts': ledger.contexts(sw['start'])}]
                else:
                    candidates = [c for c in ledger.calls if c['function'] == sw['function']]
                for call in candidates:
                    if source_lines(e) == [call['line']] and any(c['var'] == src['var'] and c['case'] == e['from']['node'] for c in call['contexts']):
                        valid = True
        if not valid: errors.append(f"{e['id']}: call/inline source context mismatch")
    actual_relations = Counter()
    for e in data.get('cross_edges', []):
        if e.get('style') != 'call': continue
        src=machines.get(e.get('from',{}).get('machine')); target=machines.get(e.get('to',{}).get('machine'))
        if src and target:
            for ln in source_lines(e):
                actual_relations[(target['var'],src['var'],e['from']['node'],ln,e.get('kind'),e.get('source_case_status'))] += 1
    if actual_relations != Counter(ledger.call_relations()):
        errors.append('complete source call/inline relation coverage mismatch')
    counts = data.get('meta',{}).get('counts',{})
    real = {'machines':len(machines), 'nodes':sum(len(m['nodes']) for m in machines.values()),
            'edges':sum(len(m['edges']) for m in machines.values()), 'cross_edges':len(data.get('cross_edges', [])), 'writes':len(ledger.writes)}
    for k,v in real.items():
        if counts.get(k) != v: errors.append(f'count {k}: declared {counts.get(k)}, actual {v}')
    return errors


def check_event(key: str, strict: bool) -> dict:
    cfg = EVENTS[key]
    lines = cfg["source"].read_text(encoding="utf-8", errors="replace").splitlines()
    graph = load_json(cfg["graph"])
    notes = load_js(cfg["notes"]).get("notes") or {}
    ledger_snapshot = Ledger(cfg['source'].read_text(encoding='utf-8'))
    main, external, sw_line, end_line = scan_writes(lines, cfg["var"])
    writes = main + external
    by_line = {w["line"]: w for w in writes}

    hard: list[str] = []
    warn: list[str] = []
    info: list[str] = []

    errs = graph_tool.validate(graph)
    hard.extend(check_known_semantic_regressions(graph,key))
    if graph.get('meta',{}).get('source_sha256') != ledger_snapshot.sha256:
        hard.append('单机图源码快照SHA256不符或缺失')
    for e in errs:
        hard.append(f"JSON 校验失败：{e}")

    # ---------- 1. 写入覆盖 ----------
    covered: dict[int, list[str]] = {}
    for e in graph["edges"]:
        for ln in edge_lines(e):
            covered.setdefault(ln, []).append(e["id"])
    missing = []
    for w in writes:
        if w["line"] in covered:
            continue
        if (w["case"], w["to"]) in cfg["variant_edges"]:
            info.append(f"变体写入 L{w['line'] or w['line']}：{w['case']}→{w['to']}（图注声明不在本图）")
            continue
        missing.append(w)
    for w in missing:
        hard.append(f"未覆盖写入 L{w['line']}：{w['case']}→{w['to']}，源码：{w['text'][:72]}")
    info.append(f"源码写入 {len(writes)} 条（主 switch {len(main)} + 外部 {len(external)}）；"
                f"图实际覆盖 {sum(w['line'] in covered for w in writes)}，"
                f"声明变体 {sum(w['line'] not in covered and (w['case'],w['to']) in cfg['variant_edges'] for w in writes)}，漏 {len(missing)}")

    # ---------- 2. 边的 source 是否真的写目标 ----------
    for e in graph["edges"]:
        if e.get("kind") == "terminal" and e.get("to") == "END":
            hard.extend(f"终止边 {e['id']}：{err}" for err in validate_terminal_edge(e, ledger_snapshot, cfg['var']))
            continue
        lns = edge_lines(e)
        if not lns:
            hard.append(f"边 {e['id']} 没有 source 行号")
            continue
        ok = [ln for ln in lns if ln in by_line and str(by_line[ln]["to"]) == str(e["to"])]
        if not ok:
            if e.get("kind") in ("monitor_write", "external"):
                cond = [ln for ln in lns if ln in by_line]
                if cond:
                    warn.append(f"边 {e['id']} 的 source 是条件行，写值行未列全：{e['source']}")
                else:
                    hard.append(f"边 {e['id']} 的 source 不含 {cfg['var']} = {e['to']}：{e['source']}")
            else:
                hard.append(f"边 {e['id']} 的 source 不含 {cfg['var']} = {e['to']}：{e['source']}")
        else:
            for ln in lns:
                w = by_line.get(ln)
                if w and (str(w['to']) != str(e['to']) or (w['main'] and str(w['case']) != str(e['from']))):
                    hard.append(f"边 {e['id']} 的来源/目标与 L{ln} 不符：{w['case']}→{w['to']}")
            cond = [ln for ln in lns if ln not in by_line]
            if cond:
                info.append(f"边 {e['id']} 含条件行 {cond}（写值行 {ok}），可在备注里说明")
    # ---------- 3. 节点 case 行 ----------
    node_case_bad = []
    for n in graph["nodes"]:
        m = re.search(r"case\s+(-?\d+)\s+L(\d+)", n.get("source", ""))
        if not m:
            continue
        num, ln = int(m.group(1)), int(m.group(2))
        got = lines[ln - 1].strip() if 0 < ln <= len(lines) else ""
        if str(n['id']) != str(num) or not re.match(rf"case\s+{num}\s*:", got):
            node_case_bad.append(n["id"])
            hard.append(f"节点 {n['id']} 的 case 行错：L{ln} 实际是 {got[:48]}")
    info.append(f"节点 case 行：{len([n for n in graph['nodes'] if 'case ' in n.get('source', '')]) - len(node_case_bad)}/"
                f"{len([n for n in graph['nodes'] if 'case ' in n.get('source', '')])} 对")

    # ---------- 4. 标题 vs case 注释 ----------
    title_review = []
    for n in graph["nodes"]:
        m = re.search(r"case\s+-?\d+\s+L(\d+)", n.get("source", ""))
        if not m:
            continue
        ln = int(m.group(1))
        note = note_at(notes, ln)
        if not note:
            warn.append(f"节点 {n['id']} 的 case 行 L{ln} 没有逐行注释")
            continue
        tb, nb = bigrams(n.get("title", "")), bigrams(note)
        if not (tb & nb):
            title_review.append((n["id"], n.get("title", ""), note))
    for nid, title, note in title_review:
        warn.append(f"标题待复核 {nid}：图「{title}」 vs 注释「{note[:56]}」")

    # ---------- 5. parser 对账 ----------
    parser_rows = load_json(DOSSIER)
    row = next((r for r in parser_rows if r.get("script") == cfg["source"].name), None)
    parser_pairs = Counter()
    if row is None:
        hard.append(f"parser 缺少脚本 {cfg['source'].name}，不能静默跳过对账")
    else:
        machine = next((m for m in row.get("state_machines") or [] if m.get("var") == cfg["var"]), None)
        if machine is None:
            hard.append(f"parser 缺少状态机 {cfg['var']}，不能静默跳过对账")
        else:
            parser_pairs = Counter((int(t["from"]), int(t["to"]))
                                   for t in machine.get("transitions") or []
                                   if t.get("from") is not None and t.get("to") is not None)
    graph_pairs = Counter((int(e["from"]), int(e["to"])) for e in graph["edges"]
                          if str(e.get("from", "")).lstrip("-").isdigit()
                          and str(e.get("to", "")).lstrip("-").isdigit())
    parser_missing = []
    for pair, cnt in parser_pairs.items():
        if pair in cfg["variant_edges"]:
            info.append(f"parser 变体边 {pair[0]}→{pair[1]}（图注声明不在本图）")
            continue
        if pair not in graph_pairs:
            parser_missing.append((pair, cnt))
            continue
        if cnt > graph_pairs[pair]:
            info.append(f"合并写入 {pair[0]}→{pair[1]}：parser {cnt} 次，图 source 列 "
                        f"{len([ln for ln in edge_lines(next(e for e in graph['edges'] if (e['from'], e['to']) == (str(pair[0]), str(pair[1])))) if ln in by_line])} 行")
    for pair, cnt in parser_missing:
        hard.append(f"parser 有、图没有的边 {pair[0]}→{pair[1]}（{cnt} 次），不是声明的变体")
    info.append(f"parser transitions {sum(parser_pairs.values())} 次 / 去重 {len(parser_pairs)} 条；"
                f"图数字边 {len(graph_pairs)} 条 / {sum(graph_pairs.values())} 条 source")

    # ---------- 6. 边标签禁用词 ----------
    for e in graph["edges"]:
        label = e.get("label", "")
        hits = [w for w in BANNED_LABEL if w in label]
        if hits:
            hard.append(f"边 {e['id']} 标签含结构词 {hits}：{label}")
        if not label:
            hard.append(f"边 {e['id']} 没有标签")

    # ---------- 7. 节点框重叠 ----------
    try:
        layout = graph_tool.LAYOUTS.get(cfg["beat"])
        if layout:
            nodes = list(graph["nodes"])
            if cfg["beat"] == "beat_injured_rider" and any(
                    e.get("from") in ("5", "6", "18") and e.get("to") == "19" for e in graph["edges"]):
                nodes.append({"id": "J", "title": "善后汇合", "kind": "external",
                              "details": ["5/6/18 的善后边在此汇合", "逻辑连接点，不是状态"], "source": ""})
            boxes = {n["id"]: graph_tool._node_box(n, layout["pos"], layout["small"],
                                                   layout["node_w"], layout["small_w"]) for n in nodes}
            ids = list(boxes)
            for i in range(len(ids)):
                for j in range(i + 1, len(ids)):
                    a, b = boxes[ids[i]], boxes[ids[j]]
                    if not (a[0] + a[2] <= b[0] or b[0] + b[2] <= a[0]
                            or a[1] + a[3] <= b[1] or b[1] + b[3] <= a[1]):
                        hard.append(f"节点框重叠：{ids[i]} 与 {ids[j]}")
            info.append(f"节点框 {len(boxes)} 个，重叠检查完成")
    except Exception as exc:  # noqa: BLE001
        warn.append(f"节点框检查跳过：{exc}")

    # ---------- 8. 多状态机、全部局部switch、父子/跨机/快照 ----------
    ledger = Ledger(cfg['source'].read_text(encoding='utf-8'))
    multi_path = ROOT / 'export/story' / f'state_graph_{key}_multism.json'
    if not multi_path.is_file():
        hard.append('缺少多状态机产物')
    else:
        multi = load_json(multi_path)
        hard.extend('多机：' + e for e in check_multism_data(multi, ledger))
        pending = sum(n.get('semantic_status') == 'pending' for m in multi['machines'] for n in m['nodes'])
        curated = sum(n.get('semantic_status') == 'curated_unreviewed' for m in multi['machines'] for n in m['nodes'])
        candidates = [s for s in ledger.switch_inventory if s['status'] == 'unresolved_scoped_state_candidate']
        if pending:
            warn.append(f'多机玩法语义真实欠账：{pending} 个新增节点待核；结构覆盖不代表解析完成')
        if curated:
            msg = f'沿用旧图未复核标题 {curated} 个节点（curated_unreviewed），不能当源码语义'
            (hard if strict else warn).append(msg)
        if candidates:
            warn.append(f'参数/结构体作用域真实欠账：{len(candidates)} 个switch候选已入源码账本，但尚需别名/调用者分析，不能声明全状态语义覆盖')
        symbolic=[w for w in ledger.writes if w['to']=='DYNAMIC']
        if symbolic:
            warn.append(f'符号目标真实欠账：{len(symbolic)} 次非字面写入保留表达式；未证明case入口到本语句值流，禁止猜++/贯穿/调用后的数值')
        ambiguous = [w for w in ledger.writes if w['source_case_status'] == 'reconstructed_missing_case']
        if ambiguous:
            warn.append(f'反编译Jump控制流缺损：{len(ambiguous)} 次写入仅能确认目标，source_case_status=reconstructed_missing_case，词法case不是运行时来源证明')
        unresolved = [e for e in ledger.escapes if e['status'] != 'resolved_direct_alias']
        if unresolved:
            warn.append(f'转发状态结构体别名真实欠账 {len(unresolved)} 处：{unresolved}')
        info.append(f'直接helper别名绑定 {len(ledger.escapes)} 处；已解析间接写入 {sum("call_line" in w for w in ledger.writes)} 条')
        info.append(f"多机源码写入 {len(ledger.writes)}（含声明初值）；{len(ledger.variables)} 局部switch变量；"
                    f"全部switch库存 {len(ledger.switches)}，非数字标签 {sum(len(s['non_numeric_cases']) for s in ledger.switch_inventory)}；SHA256 {ledger.sha256}")

    # ---------- 9. 写值行注释 ----------
    for w in writes:
        if w["line"] not in covered:
            continue
        if not note_at(notes, w["line"]):
            warn.append(f"写值行 L{w['line']}（{cfg['var']} = {w['to']}）没有逐行注释")

    return {
        "key": key, "cfg": cfg, "hard": hard, "warn": warn, "info": info,
        "writes": writes, "missing": missing, "title_review": title_review,
        "parser_pairs": parser_pairs, "graph_pairs": graph_pairs,
        "covered": covered, "range": (sw_line, end_line), "strict": strict,
        "source_ledger": ledger.snapshot(),
    }


def render_report(r: dict) -> str:
    cfg = r["cfg"]
    out = []
    out.append(f"# {r['key']} {cfg['beat']} · {cfg['var']} 四方对账\n")
    out.append(f"- 源码：`{cfg['source']}`")
    out.append(f"- 图：`{cfg['graph']}`（variant={cfg['variant']}）")
    out.append(f"- 主 switch：L{r['range'][0]}–L{r['range'][1]}")
    out.append(f"- 结论：**{'FAIL' if r['hard'] or (r['strict'] and r['warn']) else 'PASS（机械结构；不是语义完成）'}**"
               f"（硬冲突 {len(r['hard'])} / 复核 {len(r['warn'])} / 说明 {len(r['info'])}）\n")
    for title, items in (("硬冲突", r["hard"]), ("复核项", r["warn"]), ("口径与说明", r["info"])):
        out.append(f"## {title}（{len(items)}）\n")
        if not items:
            out.append("无。\n")
        for x in items:
            out.append(f"- {x}")
        out.append("")
    out.append("## 源码写入全表\n")
    out.append("| 行 | case | 写值 | 主/外 | 图覆盖 | 源码 |")
    out.append("|---:|---:|---:|---|---|---|")
    for w in r["writes"]:
        cov = r["covered"].get(w["line"])
        where = "、".join(cov) if cov else ("变体" if (w["case"], w["to"]) in cfg["variant_edges"] else "**漏**")
        out.append(f"| L{w['line']} | {w['case'] if w['case'] is not None else '—'} | {w['to']} | "
                   f"{'主' if w['main'] else '外'} | {where} | `{w['text'][:70]}` |")
    out.append('')
    out.append('## 全局部状态变量写入账本（含声明/表达式/直接helper）\n')
    out.append('| 变量 | 行 | 调用行 | 源case | 目标 | 写法 |')
    out.append('|---|---:|---:|---|---|---|')
    for w in r['source_ledger']['writes']:
        out.append(f"| {w['var']} | L{w['line']} | {w.get('call_line','—')} | {w['case']} | {w['to']} | `{w['text'].replace('|','/ ')}` |")
    out.append('\n## 全switch库存与未覆盖范围\n')
    out.append('| 行 | 函数作用域 | 表达式 | 口径 |')
    out.append('|---:|---|---|---|')
    for s in r['source_ledger']['switches']:
        out.append(f"| L{s['line']} | {s['function']} | `{s['var']}` | {s['status']} |")
    out.append('\n## 非数值case标签原文（不求hash、不提升数值状态）\n')
    out.append('| 行 | 函数作用域 | selector | 源标签表达式 |')
    out.append('|---:|---|---|---|')
    for s in r['source_ledger']['switches']:
        for c in s.get('non_numeric_cases',[]):
            out.append(f"| L{c['line']} | {s['function']} | `{s['var']}` | `{c['source_label_expression'].replace('|','/ ')}` |")
    out.append('')
    return "\n".join(out) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="状态机 JSON ↔ 源码/parser/注释 四方对账")
    ap.add_argument("--event", action="append", choices=sorted(EVENTS), help="050 / 023，可重复")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--strict", action="store_true", help="复核项也算失败")
    ap.add_argument("--json", action="store_true", help="额外输出 JSON")
    ap.add_argument("--no-write", action="store_true", help="只读：不写 _scratch/state_consistency_*.md")
    args = ap.parse_args(argv)
    keys = sorted(EVENTS) if args.all or not args.event else args.event
    results = []
    for key in keys:
        r = check_event(key, args.strict)
        results.append(r)
        print(f"\n=== {key} {r['cfg']['beat']} · {r['cfg']['var']} ===")
        for x in r["hard"]:
            print("  HARD", x)
        for x in r["warn"]:
            print("  WARN", x)
        for x in r["info"]:
            print("  INFO", x)
        if not args.no_write:
            report = render_report(r)
            path = REPORT_DIR / f"state_consistency_{key}.md"
            path.write_text(report, encoding="utf-8")
            print(f"  -> {path}")
    fails = sum(1 for r in results if r["hard"] or (args.strict and r["warn"]))
    print(f"\n=== STATE GRAPH CHECK: {'PASS' if not fails else 'FAIL'} ===")
    print(f"events={len(results)} fail={fails}")
    if args.json:
        print(json.dumps([{k: r[k] for k in ("key", "hard", "warn", "info")} for r in results],
                         ensure_ascii=False, indent=1))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())