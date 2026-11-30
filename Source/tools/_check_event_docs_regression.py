#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""文档总闸门正负回归；纯内存，不修改章节/图/源码。
输入：合成章节/图与总闸门路由mock；输出unittest PASS/FAIL。
"""
import copy
import types
import unittest
from unittest.mock import Mock, patch
import _check_event_docs as gate


class DocumentGateTests(unittest.TestCase):
    def setUp(self):
        self.sha = 'a' * 64
        self.graph = {'meta': {'no': 23, 'source_sha256': self.sha}, 'machines': [
            {'id': 'M1', 'var': 'iLocal_647', 'nodes': [
                {'id': '0', 'source': 'case 0 L9', 'kind': 'state'},
                {'id': '1', 'source': 'L10', 'kind': 'external'}],
             'edges': [{'id': 'S1', 'from': '0', 'to': '1', 'source': 'L10'}]}],
            'cross_edges': [{'id': 'C2', 'from': {'machine': 'M1', 'node': '1'},
                             'to': {'machine': 'M1', 'node': '0'}, 'source': 'L20/L21'}]}
        self.text = ('# 口径卡\n' + self.sha + '\niLocal_647\n'
                     '## 状态表\n| M1.0 | 等待玩家靠近 | 系统准备人物 | M1.1 | case 0 L9 |\n'
                     '| M1.1 | 等待本帧处理 | 系统保持记录 | M1.0 | 外部目标 L10 |\n'
                     '## 边全表\n| S1 | M1.0 | M1.1 | 玩家靠近 | 源码 | L10 |\n'
                     '| C2 | M1.1 | M1.0 | 玩家打断 | 外部 | L20/L21 |\n'
                     '## 外部\n## 结果分类器\n## 对白\n## 未决项\n')

    def errors(self, text=None, graph=None):
        return gate.chapter_violations(self.text if text is None else text,
                                       self.graph if graph is None else graph, self.sha)

    def test_complete_fixture_passes(self):
        self.assertEqual(self.errors(), [])

    def test_missing_source_sha_fails(self):
        self.assertTrue(self.errors(self.text.replace(self.sha, 'old')))

    def test_stale_graph_sha_fails(self):
        graph = copy.deepcopy(self.graph)
        graph['meta']['source_sha256'] = 'b' * 64
        self.assertTrue(self.errors(graph=graph))

    def test_missing_machine_fails(self):
        self.assertTrue(self.errors(self.text.replace('iLocal_647', '未知')))

    def test_missing_or_duplicate_edge_row_fails(self):
        row = '| S1 | M1.0 | M1.1 | 玩家靠近 | 源码 | L10 |\n'
        self.assertTrue(self.errors(self.text.replace(row, '')))
        self.assertTrue(self.errors(self.text + row))

    def test_missing_real_assignment_line_fails(self):
        self.assertTrue(self.errors(self.text.replace('L21', 'L22')))

    def test_invented_edge_fails(self):
        self.assertTrue(self.errors(self.text + '| S999 | 1→2 | L33 | 假边 |\n'))

    def test_wrong_event_ocr_fails(self):
        self.assertTrue(self.errors(self.text + '| 0:12 | 她在楼上 | P129 |\n'))
        self.assertTrue(self.errors(self.text + '| 视频核查 | P128 |\n'))
        self.assertEqual(self.errors(self.text + '| 排除视频 | P129错误映射，已隔离不属于本事件 |\n'), [])

    def test_generic_plot_template_fails(self):
        self.assertTrue(self.errors(self.text + '\n主线推进\n'))

    def test_correct_id_and_line_but_wrong_endpoints_fails(self):
        self.assertTrue(self.errors(self.text.replace('| S1 | M1.0 | M1.1 |', '| S1 | M999.0 | M999.1 |')))

    def test_state_heading_without_state_rows_fails(self):
        text = '\n'.join(line for line in self.text.splitlines() if not line.startswith('| M1.'))
        self.assertTrue(self.errors(text))

    def test_state_outlet_omission_fails(self):
        self.assertTrue(self.errors(self.text.replace('系统准备人物 | M1.1', '系统准备人物 | 无出边')))

    def test_pending_node_cannot_be_certified_by_chapter(self):
        graph = copy.deepcopy(self.graph)
        graph['machines'][0]['nodes'][0]['semantic_status'] = 'pending'
        self.assertTrue(self.errors(graph=graph))

    def test_jump_source_requires_equal_evidence_grade(self):
        graph = copy.deepcopy(self.graph)
        graph['machines'][0]['edges'][0]['source_case_status'] = 'reconstructed_missing_case'
        self.assertTrue(self.errors(graph=graph))
        text = self.text.replace('玩家靠近 | 源码 | L10', 'Jump后来源缺损 | 待核/重建 | L10')
        self.assertEqual(self.errors(text, graph), [])

    def test_ocr_in_indented_table_or_list_fails(self):
        self.assertTrue(self.errors(self.text + '  | 视频 | P129 |\n'))
        self.assertTrue(self.errors(self.text + '- 深度版：瓦伦丁妓女杀手\n'))

    def test_quality_routes_all_axes_and_artifact_semantics(self):
        consistency = types.SimpleNamespace(main=Mock(return_value=0))
        readability = types.SimpleNamespace(main=Mock(return_value=0))
        semantics = types.SimpleNamespace(run=Mock(return_value=0))
        naming = types.SimpleNamespace(main=Mock(return_value=0))
        viewer = types.SimpleNamespace(main=Mock(return_value=0))
        with patch.dict('sys.modules', {'_check_state_graph_source': consistency,
                                      '_check_beat_readability': readability,
                                      '_check_beat_semantics': semantics,
                                      '_check_script_viewer': viewer,
                                      'rdr2_var_audit': naming,
                                      'rdr2_event_chapters': types.SimpleNamespace(check=Mock(return_value=0))}), patch.object(gate, 'check_documents', return_value=0):
            self.assertEqual(gate.main(['--quality']), 0)
        self.assertIn('--strict', consistency.main.call_args.args[0])
        self.assertIn('--quality', naming.main.call_args.args[0])
        self.assertIn('--no-write', naming.main.call_args.args[0])
        self.assertEqual(viewer.main.call_count, 1)
        self.assertEqual(semantics.run.call_count, 2)
        self.assertEqual(semantics.run.call_args.args, (True,))

    def test_quality_cannot_ignore_one_axis_failure(self):
        modules = {name: types.SimpleNamespace(main=Mock(return_value=0)) for name in
                   ('_check_state_graph_source', '_check_beat_readability', 'rdr2_var_audit',
                    '_check_script_viewer')}
        modules['_check_beat_semantics'] = types.SimpleNamespace(run=Mock(return_value=0))
        modules['rdr2_event_chapters'] = types.SimpleNamespace(check=Mock(return_value=0))
        modules['rdr2_var_audit'].main.return_value = 1
        with patch.dict('sys.modules', modules), patch.object(gate, 'check_documents', return_value=0):
            self.assertEqual(gate.main(['--quality']), 1)

    def test_viewer_axis_failure_propagates(self):
        modules = {name: types.SimpleNamespace(main=Mock(return_value=0)) for name in
                   ('_check_state_graph_source', '_check_beat_readability', 'rdr2_var_audit')}
        modules['_check_script_viewer'] = types.SimpleNamespace(main=Mock(return_value=1))
        modules['_check_beat_semantics'] = types.SimpleNamespace(run=Mock(return_value=0))
        modules['rdr2_event_chapters'] = types.SimpleNamespace(check=Mock(return_value=0))
        with patch.dict('sys.modules', modules), patch.object(gate, 'check_documents', return_value=0):
            self.assertEqual(gate.main(['--quality']), 1)


if __name__ == '__main__':
    unittest.main(verbosity=2)
