#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""命名闸门正/负回归（纯内存，不改实际命名与生成物）。
输入：合成源码/命名；输出：unittest PASS/FAIL。类别：只读体检。
对应2026-11-29解析补缺：精确证据、作用域、函数/字段不能漏审。
"""
import unittest
from unittest.mock import patch
import rdr2_var_audit as audit


class NamingGateTests(unittest.TestCase):
    def setUp(self):
        self.data = {"rows": [
            "int iLocal_1;", "void func_1(int iParam0)", "{",
            "int iVar0;", "iVar0 = iParam0;", "PED::SET_PED_KEEP_TASK(iParam0, true);",
            "iLocal_1.f_3 = iParam0;", "}", "void func_2(int iParam0)", "{",
            "int iVar0;", "iVar0 = iParam0;", "}",
        ], "funcs": {"func_1": 2, "func_2": 9}, "meta": {"vars": {}}}
        self.row = ["test", "param", "func_1", "iParam0", "保留任务的人物", "known", 2, 0, 2,
                    "目标人物，保留当前任务"]

    def evidence(self, line=6, text=None):
        return {"evidence": {"func_1::iParam0": [{"line": line,
                "text": self.data["rows"][line - 1] if text is None else text}]}}

    def errors(self, core):
        with patch.object(audit, "source_rows", return_value=("test.c", self.data["rows"])):
            return audit.evidence_violations("test", self.data, [self.row], core)

    def test_exact_evidence_passes(self):
        self.assertEqual(self.errors(self.evidence()), [])

    def test_no_evidence_fails(self):
        self.assertTrue(self.errors({}))

    def test_fabricated_quote_fails(self):
        self.assertTrue(self.errors(self.evidence(text="iParam0 = 999;")))

    def test_other_function_same_name_fails(self):
        self.assertTrue(self.errors(self.evidence(12)))

    def test_signature_only_fails(self):
        self.assertTrue(self.errors(self.evidence(2)))

    def test_unrelated_symbol_fails(self):
        self.assertTrue(self.errors(self.evidence(1)))

    def test_field_evidence_cannot_cross_function(self):
        self.data["rows"][6] = "iParam0->f_3 = 1;"
        self.data["rows"][11] = "iParam0->f_3 = 1;"
        self.row = ["test", "field", "func_1", "iParam0.f_3", "检测阶段", "known", 7, 0, 1, "检测阶段"]
        core = {"evidence": {"func_1::iParam0.f_3": [{"line": 12, "text": self.data["rows"][11]}]}}
        self.assertTrue(self.errors(core))
        core["evidence"]["func_1::iParam0.f_3"][0] = {"line": 7, "text": self.data["rows"][6]}
        self.assertEqual(self.errors(core), [])

    def test_comment_or_string_is_not_symbol_evidence(self):
        self.data["rows"][5] = 'DEBUG("iParam0"); // iParam0'
        self.assertTrue(self.errors(self.evidence(6)))

    def test_function_string_is_not_call_evidence(self):
        self.data["rows"][5] = 'DEBUG("func_1()"); // func_1()'
        self.row = ["test", "func", "func_1", "func_1", "核对人物", "known", 2, 0, 1, "核对人物"]
        core = {"evidence": {"func_1::func_1": [{"line": 6, "text": self.data["rows"][5]}]}}
        self.assertTrue(self.errors(core))

    def test_field_evidence_substring_not_accepted(self):
        # .f_3 不能被 .f_30 满足（裸子串旧洞）
        self.data["rows"][6] = "iLocal_1.f_30 = 1;"
        self.row = ["test", "field", "script", "iLocal_1.f_3", "字段", "known", 1, 0, 1, "字段"]
        core = {"evidence": {"script::iLocal_1.f_3": [{"line": 7, "text": self.data["rows"][6]}]}}
        self.assertTrue(self.errors(core))

    def test_call_line_ending_in_paren_is_not_signature(self):
        # 行尾是 “)” 但属于 if 内调用，不是函数签名
        self.data["rows"][5] = "if (bParam2 || func_22(iParam0, 0, 0))"
        self.assertEqual(self.errors(self.evidence(6)), [])

    def test_out_of_bounds_fails(self):
        self.assertTrue(self.errors({"evidence": {"func_1::iParam0": [{"line": 1000, "text": "x"}]}}))

    def test_stale_source_snapshot_fails(self):
        with patch.object(audit, "source_rows", return_value=("test.c", ["wrong"] * 13)):
            self.assertTrue(audit.source_violations("test", self.data))

    def test_truncated_source_fails(self):
        with patch.object(audit, "source_rows", return_value=("test.c", ["wrong"])):
            self.assertTrue(audit.source_violations("test", self.data))

    def test_scope_lookup_checks_symbol_not_first_range(self):
        core = {"scopes": [
            {"from": 2, "to": 8, "vars": {"iVar0": "任务人物"}},
            {"from": 2, "to": 8, "vars": {"iParam0": "保留任务的人物"},
             "notes": {"iParam0": "人物输入"}},
        ]}
        self.assertEqual(audit.scoped_entry(core, "iParam0", 6), ("保留任务的人物", "人物输入"))
        self.assertEqual(audit.scope_violations(core, self.data), [])

    def test_overlapping_same_symbol_fails(self):
        core = {"scopes": [
            {"from": 2, "to": 8, "vars": {"iParam0": "甲"}},
            {"from": 4, "to": 7, "vars": {"iParam0": "乙"}},
        ]}
        self.assertTrue(audit.scope_violations(core, self.data))
        self.assertEqual(audit.scoped_entry(core, "iParam0", 6), ("", ""))

    def test_cross_function_scope_fails(self):
        self.assertTrue(audit.scope_violations({"scopes": [
            {"from": 2, "to": 13, "vars": {"iParam0": "人物"}}]}, self.data))

    def test_struct_temp_declaration_and_first_use_resolve_scope(self):
        core = {"test": {"scopes": [{"from": 2, "to": 8, "vars": {"sVar3": "人物反应配置"},
                                             "notes": {"sVar3": "输入输出配置"}}]}}
        self.data["rows"][3] = "struct<13> /*104*/ sVar3;"
        self.data["rows"][4] = "sVar3.f_1 = iParam0;"
        with patch.object(audit, "load_data", return_value=self.data):
            _, rows = audit.audit("test", core)
        rec = next(r for r in rows if r[1] == "temp" and r[3] == "sVar3")
        self.assertEqual((rec[4], rec[6]), ("人物反应配置", 4))
        self.data["rows"][3] = "// declaration unavailable"
        with patch.object(audit, "load_data", return_value=self.data):
            _, rows = audit.audit("test", core)
        rec = next(r for r in rows if r[1] == "temp" and r[3] == "sVar3")
        self.assertEqual(rec[4], "人物反应配置")
        self.assertEqual(rec[6], 0)  # 首次使用不是伪造的声明行

    def test_function_field_and_missing_metadata_are_in_inventory(self):
        with patch.object(audit, "load_data", return_value=self.data):
            _, rows = audit.audit("test", {})
        keys = {(r[1], r[2], r[3]) for r in rows}
        self.assertIn(("var", "script", "iLocal_1"), keys)
        self.assertIn(("func", "func_1", "func_1"), keys)
        self.assertIn(("field", "script", "iLocal_1.f_3"), keys)
        self.assertIn(("param", "func_1", "iParam0"), keys)
        self.assertIn(("param", "func_2", "iParam0"), keys)
        self.assertIn(("temp", "func_1", "iVar0"), keys)
        self.assertIn(("temp", "func_2", "iVar0"), keys)

    def test_story_container_not_auto(self):
        self.assertEqual(audit.auto_var("演出等待标志：等医生"), "")
        self.assertEqual(audit.auto_var("医生演出数据"), "")
        self.assertEqual(audit.auto_var("事件点坐标：诊所"), "事件点坐标")

    def test_struct_return_size_comment_and_false_signatures(self):
        data = {"rows": ["/*", "void func_999()", "*/", 'char* x = "void func_888()";',
                         "struct<18> /*144*/ func_674(int iParam0)", "{", "return iParam0;", "}"]}
        self.assertEqual(audit.source_functions(data), [(5, "func_674")])
        self.assertEqual(audit.scope_of(7, audit.func_ranges(data)), "func_674")

    def test_missing_function_index_cannot_merge_scopes(self):
        self.data["funcs"].pop("func_2")
        self.assertEqual(audit.scope_of(12, audit.func_ranges(self.data)), "func_2")
        with patch.object(audit, "source_rows", return_value=("test.c", self.data["rows"])):
            self.assertTrue(audit.source_violations("test", self.data))

    def test_function_body_evidence_is_explicit_and_scoped(self):
        self.row = ["test", "func", "func_1", "func_1", "保留人物任务", "known", 2, 0, 1, "保留人物任务"]
        rec = {"line": 6, "text": self.data["rows"][5], "function": "func_1"}
        self.assertEqual(self.errors({"evidence": {"func_1::func_1": [rec]}}), [])
        rec.update(line=12, text=self.data["rows"][11])
        self.assertTrue(self.errors({"evidence": {"func_1::func_1": [rec]}}))

    def test_ghost_names_rejected(self):
        with patch.object(audit, "load_data", return_value=self.data):
            _, rows = audit.audit("test", {})
        core = {"vars": {"iLocal_999": "幽灵"}, "funcs": {"func_99": "幽灵函数"},
                "fields": {"func_99::iParam0.f_3": {"alias": "幽灵字段"}}}
        self.assertEqual(len(audit.inventory_violations(core, rows)), 3)

    def test_known_with_unknown_label_fails(self):
        self.row[-1] = "未核：没有逐函数核查"
        self.assertTrue(audit.strict_violations("test", [self.row]))

    def test_array_or_commented_struct_declaration_not_evidence(self):
        for code in ("int iLocal_1[9] = { 0 };", "struct<23> /*184*/ iLocal_1 = { 0 };"):
            self.data["rows"][0] = code
            self.row = ["test", "var", "script", "iLocal_1", "角色数据", "known", 1, 0, 1, "人物数据"]
            with patch.object(audit, "source_rows", return_value=("test.c", self.data["rows"])):
                errors = audit.evidence_violations("test", self.data, [self.row],
                    {"evidence": {"script::iLocal_1": [{"line": 1, "text": code}]}})
            self.assertTrue(errors)

    def test_no_write_mode_never_opens_output(self):
        with patch.object(audit, "load_data", return_value=self.data), \
             patch.object(audit, "load_names", return_value={}), \
             patch("sys.argv", ["audit", "--all", "--no-write"]), \
             patch("builtins.open") as opened:
            audit.main()
        opened.assert_not_called()

    def test_unused_proof_validates_complete_zero_reference_body(self):
        self.data['rows'][4] = 'iVar0 = 1;'
        self.data['rows'][5] = 'DEBUG("iParam0"); /* iParam0 */'
        self.data['rows'][6] = 'iLocal_1.f_3 = 0;'
        self.row[-1] = '本版本函数体未显式引用此形参，不证明调用实参表达式无副作用'
        proof = audit.unused_parameter_proof(self.data, 'func_1', 'iParam0')
        self.assertEqual(self.errors({'evidence': {'func_1::iParam0': [proof]}}), [])
        self.row[-1] = '玩家收到十美元奖励'
        self.assertTrue(self.errors({'evidence': {'func_1::iParam0': [proof]}}))
        self.row[-1] = '本版本函数体未显式引用此形参，不证明调用实参表达式无副作用'
        # 同名实参在func_2被读取，不影响func_1的无引用事实。
        self.assertIn('iParam0', self.data['rows'][11])
        self.data['rows'][4] = 'iVar0 = iParam0;'
        self.assertTrue(self.errors({'evidence': {'func_1::iParam0': [proof]}}))

    def test_unused_proof_rejects_shortened_body_or_missing_declaration(self):
        self.data['rows'][4:7] = ['iVar0 = 1;', 'PED::X();', 'iLocal_1.f_3 = 0;']
        self.row[-1] = '本版本函数体未显式引用此形参，不证明调用实参表达式无副作用'
        proof = audit.unused_parameter_proof(self.data, 'func_1', 'iParam0')
        self.assertEqual(self.errors({'evidence': {'func_1::iParam0': [proof]}}), [])
        proof['end_line'] -= 1
        self.assertTrue(self.errors({'evidence': {'func_1::iParam0': [proof]}}))
        with self.assertRaises(ValueError):
            audit.unused_parameter_proof(self.data, 'func_1', 'iParam9')
        self.data['rows'][5] = 'return StackVal;'
        with self.assertRaises(ValueError):
            audit.unused_parameter_proof(self.data, 'func_1', 'iParam0')

    def test_unused_proof_requires_real_braces_and_exposes_storage_escape(self):
        self.data['rows'][4:7] = ['iVar0 = 1;', 'PED::X();', 'iLocal_1.f_3 = 0;']
        original = list(self.data['rows'])
        self.data['rows'][7] = ''
        with self.assertRaises(ValueError):
            audit.unused_parameter_proof(self.data, 'func_1', 'iParam0')
        self.data['rows'] = list(original)
        self.data['rows'][2] = '// missing opening brace'
        with self.assertRaises(ValueError):
            audit.unused_parameter_proof(self.data, 'func_1', 'iParam0')
        self.data['rows'] = list(original)
        self.data['rows'][1] = 'void func_1(int iParam0, int iParam1)'
        self.data['rows'][5] = 'COPY_SCRIPT_STRUCT(&iParam1, input, 2);'
        proof = audit.unused_parameter_proof(self.data, 'func_1', 'iParam0')
        self.assertTrue(proof['storage_flags'])
        self.assertEqual(proof['claim'], 'source-no-explicit-reference-only')
        self.data['rows'][5] = 'iVar0 = anotherValue & iParam1;'
        proof = audit.unused_parameter_proof(self.data, 'func_1', 'iParam0')
        self.assertEqual(proof['storage_flags'], [])  # 位与不是形参取址

    def test_known_alias_with_partial_semantics_does_not_complete(self):
        self.row[-1] = '已知检测原因码，其他原因仍须逐项核清'
        self.assertTrue(audit.completion_violations([self.row]))
        self.row[-1] = '输入目标人物，本函数保持当前任务'
        self.assertEqual(audit.completion_violations([self.row]), [])

    def test_bad_name_source_is_not_silently_replaced_by_empty_map(self):
        import io
        import rdr2_script_viewer as viewer
        with patch('builtins.open', return_value=io.StringIO('{bad json')):
            with self.assertRaises(ValueError):
                viewer.load_names()

    def test_curated_line_notes_refuse_changed_source_version(self):
        import hashlib
        import rdr2_script_viewer as viewer
        lines = self.data['rows']
        sha = hashlib.sha256(('\n'.join(lines) + '\n').encode('utf-8')).hexdigest()
        with patch.object(viewer, 'CURATED_SOURCE_SHA256', {'test': sha}):
            viewer.validate_curated_source(lines, 'test')
            with self.assertRaises(ValueError):
                viewer.validate_curated_source(['// inserted'] + lines, 'test')
            viewer.validate_curated_source(lines, 'unreviewed_other_beat')

    def test_explicit_function_and_field_placeholders_keep_pending_status(self):
        core = {"test": {"funcs": {"func_1": {"alias": "待定函数_1"}},
                         "func_notes": {"func_1": "待核：尚缺调用语义"},
                         "fields": {"script::iLocal_1.f_3": {"alias": "待核_iLocal_1.f_3", "note": "待核：值域未证"}}}}
        with patch.object(audit, "load_data", return_value=self.data):
            _, rows = audit.audit("test", core)
        function = next(r for r in rows if r[1] == "func" and r[3] == "func_1")
        field = next(r for r in rows if r[1] == "field")
        self.assertEqual(function[5], "placeholder")
        self.assertEqual(field[5], "placeholder")
        self.assertEqual(audit.strict_violations("test", [function, field]), [])

    def test_function_placeholder_is_valid_not_complete(self):
        row = ["test", "func", "func_1", "func_1", "待定函数_1", "placeholder", 2, 0, 0,
               "未核：尚未核清输入输出和副作用"]
        self.assertEqual(audit.strict_violations("test", [row]), [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
