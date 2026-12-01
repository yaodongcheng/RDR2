#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""050/023解析交付闸门：三轴+语义回归+章节正文，不能把两项机械PASS叫文档完成。

默认运行结构/可读性/语义/文档检查；--quality强制状态strict、命名quality与生成快照语义。
检查会调用现有工具生成诊断报告，但不修改源码/命名/章节/图数据。
独立监督语义PASS仍是额外完成条件，本程序不能替代人工监督。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
ROOT = Path(os.environ.get('RDR2_ROOT') or r'D:/BrainMaker/大镖客2解包分析')
sys.path.insert(0, str(TOOLS))


def chapter_violations(text, graph, source_sha):
    """章节必须能与当前多机账本逐边对账，不以非空标题/旧主图充全事件。"""
    bad = []
    for heading in ('口径卡', '状态表', '边全表', '外部', '结果分类器', '对白', '未决项'):
        if heading not in text:
            bad.append('缺少标准章节：' + heading)
    if source_sha.lower() not in text.lower():
        bad.append('缺少当前真源SHA256，无法区分源码版本')
    if graph.get('meta', {}).get('source_sha256', '').lower() != source_sha.lower():
        bad.append('状态图源指纹与当前源码不一致或缺失')
    if re.search(r'主线推进|跳过/并行/异常|由状态出口/终止状态决定', text):
        bad.append('仍有无法解释玩法的自动模板正文')
    if graph.get('meta', {}).get('no') == 23:
        for row in text.splitlines():
            if re.search(r'P128|P129|瓦伦丁妓女杀手|偷窥3', row):
                if not re.search(r'不属于|隔离|拒绝|错误映射', row):
                    bad.append('023章节仍把其他事件视频/OCR当本事件证据：' + row[:110])
    def table_rows(key):
        return [line for line in text.splitlines() if re.search(r'^\s*\|\s*' + re.escape(key) + r'\s*\|', line)]
    def cells(row):
        return [part.strip() for part in row.strip().strip('|').split('|')]
    def endpoint(mid, value):
        if isinstance(value, dict):
            return str(value['machine']) + '.' + str(value['node'])
        return mid + '.' + str(value)
    for machine in graph.get('machines', []):
        mid = machine['id']
        if machine['var'] not in text:
            bad.append('遗漏状态变量：' + machine['var'])
        all_edges = [(mid, e) for e in machine.get('edges', [])] + [('CROSS', e) for e in graph.get('cross_edges', [])]
        for node in machine.get('nodes', []):
            nid = mid + '.' + str(node['id'])
            rows = table_rows(nid)
            if len(rows) != 1:
                bad.append('%s状态表应有且仅有一行，实际%d' % (nid, len(rows)))
                continue
            cols = cells(rows[0])
            if len(cols) < 5 or any(len(col) < 2 for col in cols[1:4]):
                bad.append(nid + '缺少可读的在等什么/作用/全部出口列')
                continue
            for line in re.findall(r'\bL\d+\b', node.get('source', '')):
                if not re.search(r'\b' + re.escape(line) + r'\b', rows[0]):
                    bad.append(nid + '状态表缺源码行' + line)
            if node.get('kind') == 'external' and not re.search(r'外部|初值', rows[0]):
                bad.append(nid + '外部目标/初值被冒充源码case')
            if node.get('semantic_status') == 'pending' and '待核' not in rows[0]:
                bad.append(nid + '图中玩法待核却被正文当已核')
            exits = [endpoint(owner, e['to']) for owner, e in all_edges if endpoint(owner, e['from']) == nid]
            for target in set(exits):
                if not re.search(r'(?<![\w.])' + re.escape(target) + r'(?![\w.])', cols[3]):
                    bad.append(nid + '全部出口列漏掉' + target)
            if not exits and not re.search(r'无出边|无出口', cols[3]):
                bad.append(nid + '无出边但状态表未明确说明')
    edges = [(m['id'], e) for m in graph.get('machines', []) for e in m.get('edges', [])]
    edges += [('CROSS', e) for e in graph.get('cross_edges', [])]
    seen = set()
    for machine, edge in edges:
        eid = edge['id']
        if eid in seen:
            bad.append('图中边ID重复，正文无法唯一对账：' + eid)
            continue
        seen.add(eid)
        rows = table_rows(eid)
        if len(rows) != 1:
            bad.append('%s/%s边全表应有且仅有一行，实际%d' % (machine, eid, len(rows)))
            continue
        cols = cells(rows[0])
        expected_from, expected_to = endpoint(machine, edge['from']), endpoint(machine, edge['to'])
        if len(cols) < 6 or cols[1] != expected_from or cols[2] != expected_to:
            bad.append('%s正文端点与图不符，必须%s→%s' % (eid, expected_from, expected_to))
        if len(cols) < 5 or len(cols[3]) < 2 or not re.search(r'源码|解析|人工补录|外部|待核|重建', cols[4]):
            bad.append(eid + '缺少条件/含义或证据等级列')
        if edge.get('source_case_status') == 'reconstructed_missing_case':
            if len(cols) < 5 or not re.search(r'待核|重建', cols[4]) or not re.search(r'Jump|缺损', rows[0]):
                bad.append(eid + '反编译缺损来源在正文被冒充确定源码')
        for line in re.findall(r'\bL\d+\b', edge.get('source', '')):
            if not re.search(r'\b' + re.escape(line) + r'\b', rows[0]):
                bad.append('%s边表缺少实际来源%s' % (eid, line))
    # 不允许在正文表中增入账本没有的状态边。
    for eid in re.findall(r'^\s*\|\s*((?:S|C)\d+)\s*\|', text, flags=re.M):
        if eid not in seen:
            bad.append('正文存在图中没有的边：' + eid)
    return bad


def check_documents(root=ROOT):
    fails = 0
    sources = {
        '050': root / 'raw/script_full/1491.50/beat_injured_rider.c',
        '023': root / '大镖客2随机事件分析/01_原材料/01_游戏脚本/beat_dark_alley_stabber.c',
        '025': root / '大镖客2随机事件分析/01_原材料/01_游戏脚本/beat_dead_john.c',
    }
    for event, source in sources.items():
        chapter = root / '大镖客2随机事件分析/02_解析过程/生成源' / ('ch_' + event + '.md')
        graph_path = root / 'export/story' / ('state_graph_' + event + '_multism.json')
        try:
            graph = json.loads(graph_path.read_text(encoding='utf-8'))
            text = chapter.read_text(encoding='utf-8')
            errors = chapter_violations(text, graph,
                                        hashlib.sha256(source.read_text(encoding='utf-8').encode('utf-8')).hexdigest())
            canonical = root / 'docs/任务与剧情' / ('RDR2_' + event + '_解析.md')
            if not canonical.is_file():
                errors.append('缺少进git的章节真身：' + str(canonical))
            elif canonical.read_text(encoding='utf-8') != text:
                errors.append('章节真身与D盘生成镜像不一致，可能旧脚本覆盖或产物未重建')
        except (OSError, ValueError, KeyError) as exc:
            errors = ['无法读取必要交付源：' + str(exc)]
        print('CHAPTER %s %s defects=%d path=%s' % (event, 'FAIL' if errors else 'PASS', len(errors), chapter))
        for message in errors[:16]:
            print('  ' + message)
        fails += len(errors)
    return 1 if fails else 0


def run_gate(fn, *args):
    try:
        rc = fn(*args)
        return 0 if rc is None else int(rc)
    except SystemExit as exc:
        return int(exc.code or 0)
    except Exception as exc:
        print('GATE ERROR: %s: %s' % (type(exc).__name__, exc))
        return 1


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--strict', action='store_true', help='复核项/全量可读性问题也算失败')
    ap.add_argument('--quality', action='store_true', help='三轴完成口径，包含strict状态、命名quality与生成物语义')
    ap.add_argument('--documents-only', action='store_true', help='只读章节正文与源码/图对账，不运行其他工具')
    args = ap.parse_args(argv)
    if args.documents_only:
        return check_documents()
    import _check_beat_readability as readability
    import _check_state_graph_source as consistency
    import _check_beat_semantics as semantics
    import _check_script_viewer as viewer
    import rdr2_var_audit as naming
    import rdr2_event_chapters as chapters
    results = {}
    print('=== 1/6 全状态写入/调用对账 ===', flush=True)
    results['state_graph'] = run_gate(consistency.main, ['--all', '--no-write'] + (['--strict'] if args.strict or args.quality else []))
    print('\n=== 2/6 逐行可读性 ===', flush=True)
    results['readability'] = run_gate(readability.main, ['--all'] + (['--strict'] if args.strict else [])
                                      + (['--quality'] if args.quality else []))
    print('\n=== 3/6 阅读器快照/外壳 ===', flush=True)
    results['viewer'] = run_gate(viewer.main, [])
    print('\n=== 4/6 源码语义正负回归 ===', flush=True)
    results['semantics'] = run_gate(semantics.run)
    if args.quality:
        results['published_semantics'] = run_gate(semantics.run, True)
    print('\n=== 5/6 全量命名与精确证据 ===', flush=True)
    results['naming'] = run_gate(naming.main, ['--all', '--no-write', '--quality' if args.quality else '--strict'])
    print('\n=== 6/6 章节正文与图表源码对账 ===', flush=True)
    results['chapters'] = run_gate(check_documents)
    results['chapter_pipeline'] = run_gate(chapters.check)
    ok = all(rc == 0 for rc in results.values())
    print('\n=== EVENT DOCS %s GATE: %s ===' % ('QUALITY' if args.quality else 'STRUCTURAL', 'PASS' if ok else 'FAIL'))
    print(json.dumps(results, ensure_ascii=False))
    print('即便机器PASS，仍需独立监督语义PASS及页面冷读/渲染验收；本程序不签发完成。')
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
