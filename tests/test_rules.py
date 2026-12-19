"""脱敏识别回归测试。测试文本均为临时编写的虚构样本。"""

import unittest

from veilnote.rules import scan

DEFAULT = set("name org phone email id card address secret".split())
EXAMPLE = """项目：春溪计划
负责人：林小满
所属单位：青禾材料研究院
联系电话：138 0000 2468
邮箱：lin@example.org

会议纪要
林小满将在周五提交第一轮结果。
实验温度：25 ℃
电解液配方：1 M LiPF6，EC:DMC = 1:1
容量保持率：91.6%。"""


class ProtectionRules(unittest.TestCase):
    def detected(self, text, instruction="", terms=(), enabled=None, lang="zh"):
        rules = scan(text, DEFAULT if enabled is None else enabled, instruction, terms, lang=lang)
        self.assertEqual(rules.warnings, [])
        previous = 0
        values = []
        for hit in rules.hits:
            self.assertTrue(previous <= hit.start < hit.end <= len(text))
            previous = hit.end
            values.append((hit.kind, text[hit.start : hit.end]))
        return values

    def test_example_and_positions(self):
        self.assertEqual(
            self.detected("🔐\n" + EXAMPLE, "隐藏项目名称和实验温度，保留容量保持率"),
            [
                ("custom", "春溪计划"),
                ("name", "林小满"),
                ("org", "青禾材料研究院"),
                ("phone", "138 0000 2468"),
                ("email", "lin@example.org"),
                ("name", "林小满"),
                ("temperature", "25 ℃"),
            ],
        )

    def test_natural_language_chemistry(self):
        instruction = "隐藏电解液的具体配方和实验温度，保留电池性能数据"
        self.assertEqual(
            self.detected(EXAMPLE, instruction, enabled=set()),
            [("temperature", "25 ℃"), ("formula", "1 M LiPF6，EC:DMC = 1:1")],
        )
        self.assertFalse(self.detected("容量保持率：91.6%。", instruction))

    def test_reference_scope_is_local(self):
        src = (
            "作者：张三、李四\n所属单位：清华大学\n基金编号：NSFC-12345\n"
            "张三和李四来自清华大学。\n参考文献\n[1] 张三、李四. 论文. 2024.\n"
            "邮箱：foo@example.org\n附录\n张三提供了协助。"
        )
        values = self.detected(src, "隐藏所有作者姓名、所属单位和基金编号，保留参考文献中的作者信息")
        self.assertEqual(values.count(("name", "张三")), 3)
        self.assertEqual(values.count(("name", "李四")), 2)
        self.assertEqual(values.count(("org", "清华大学")), 2)
        self.assertIn(("custom", "NSFC-12345"), values)
        self.assertIn(("email", "foo@example.org"), values)

    def test_exclusions_and_disabled_types(self):
        text = "姓名：陈宁，单位：清华大学，电话：139 2333 4112，邮箱：abc@example.org"
        found = self.detected(text, "隐藏姓名、单位和电话，保留邮箱", enabled={"email"})
        self.assertEqual(found, [("name", "陈宁"), ("org", "清华大学"), ("phone", "139 2333 4112")])
        self.assertEqual(self.detected(text, enabled=set()), [])
        self.assertEqual(self.detected("姓名：张三、李四", "保留“李四”"), [("name", "张三")])

    def test_english(self):
        src = "John Smith\nName: John Smith\nAffiliation: Oxford University\nEmail: j@example.org\nPhone: +1 (415) 333-3333"
        values = self.detected(src, "Protect names, institutions and phone numbers, keep emails", lang="en")
        self.assertEqual(
            values,
            [
                ("name", "John Smith"),
                ("name", "John Smith"),
                ("org", "Oxford University"),
                ("phone", "+1 (415) 333-3333"),
            ],
        )

    def test_identifiers_and_secrets(self):
        src = "身份证号：11010519491231002X，银行卡号：6222 0000 1234 5678。\n密码：s!2?ab$\nAPI_KEY=sk-casex123456"
        self.assertEqual(
            self.detected(src),
            [
                ("id", "11010519491231002X"),
                ("card", "6222 0000 1234 5678"),
                ("secret", "s!2?ab$"),
                ("secret", "sk-casex123456"),
            ],
        )

    def test_paragraph(self):
        src = "张三在北京大学工作，李四和王小明来自清华大学。张三的办公室在楼上。"
        self.assertEqual(
            self.detected(src),
            [
                ("name", "张三"),
                ("org", "北京大学"),
                ("name", "李四"),
                ("name", "王小明"),
                ("org", "清华大学"),
                ("name", "张三"),
            ],
        )

    def test_tsv_fields_and_repeated_names(self):
        src = "姓名\t样品编号\t实验温度\t邮箱\n张小雨\tS1\t45\ta@example.com\n李明\tS2\t85\tb@example.com\n签字：张小雨"
        values = self.detected(src, "隐藏实验温度、样品编号，保留邮箱")
        self.assertEqual(
            values,
            [
                ("name", "张小雨"),
                ("custom", "S1"),
                ("temperature", "45"),
                ("name", "李明"),
                ("custom", "S2"),
                ("temperature", "85"),
                ("name", "张小雨"),
            ],
        )

    def test_unrecognized_or_unsupported_instruction(self):
        for instruction in (
            "隐藏机密内容",
            "隐藏邮箱，保留所有其他资料",
            "隐藏基金编号",
            "保留参考文献中的作者信息",
        ):
            result = scan("姓名：王芳\n邮箱：w@example.org", DEFAULT, instruction)
            self.assertTrue(result.warnings)
            self.assertEqual(len(result.hits), 2)

    def test_user_strings_are_literal(self):
        src = "a+b(1)\n春风、雨露\n春风和细雨\n春风、雨露"
        values = self.detected(src, "隐藏“春风、雨露”和「春风和细雨」", ("a+b(1)", "春风"), enabled=set())
        self.assertEqual(
            values,
            [
                ("custom", "a+b(1)"),
                ("custom", "春风、雨露"),
                ("custom", "春风和细雨"),
                ("custom", "春风、雨露"),
            ],
        )

    def test_only_and_fallback(self):
        src = "姓名：李明\n邮箱：li@example.org\n手机号：13800138000\n单位：清华大学"
        enabled = DEFAULT.copy()
        first = scan(src, enabled, "只隐藏姓名和手机号")
        self.assertFalse(first.warnings)
        self.assertEqual(first.rules[0], "仅保护指定项")
        self.assertEqual([hit.kind for hit in first.hits], ["name", "phone"])
        self.assertEqual(enabled, DEFAULT)
        again = scan(src, enabled, "只保护姓名和商业机密")
        self.assertTrue(again.warnings)
        self.assertEqual([hit.kind for hit in again.hits], ["name", "email", "phone", "org"])
        self.assertEqual(self.detected(src, "Only hide emails", lang="en"), [("email", "li@example.org")])

    def test_json_and_project(self):
        src = '项目名称：Spring Creek\n{"password": "alpha! beta?"}'
        self.assertEqual(
            self.detected(src, "隐藏项目名称"), [("custom", "Spring Creek"), ("secret", "alpha! beta?")]
        )
        self.assertTrue(scan(src, DEFAULT, "隐藏\x1e99\x1f").warnings)

    def test_unknown_scope_restores_preselected_fields(self):
        src = "项目：春溪计划\n邮箱：test@example.org"
        for instruction in ("只隐藏项目名和基金编号", "仅隐藏“未找到”", "只保护项目编号"):
            result = scan(src, DEFAULT, instruction)
            self.assertTrue(result.warnings)
            self.assertIn("email", [h.kind for h in result.hits])
            self.assertNotIn("仅保护指定项", result.rules)
        self.assertEqual(self.detected(src, "只保护项目名称"), [("custom", "春溪计划")])
        self.assertEqual(
            self.detected('{"SampleCode":"XY-555"}', "隐藏字段“SampleCode”"), [("custom", "XY-555")]
        )

    def test_missing_quoted_term(self):
        src = "春溪计划\n邮箱：mail@example.com"
        for instruction in ("隐藏‘名字写错了’", "隐藏‘春溪计划’和‘名字写错了’"):
            result = scan(src, DEFAULT, instruction)
            self.assertIn("名字写错了", result.warnings[0])
            self.assertIn("email", [h.kind for h in result.hits])
        result = scan(src, DEFAULT, "只保护“春溪计划”和“漏写”")
        self.assertTrue(result.warnings)
        self.assertEqual([h.kind for h in result.hits], ["custom", "email"])
        result = scan(src, DEFAULT, 'Hide "not there"', lang="en")
        self.assertIn("not there", result.warnings[0])
        self.assertFalse(scan(src, DEFAULT, "隐藏‘春溪’和‘春溪计划’").warnings)

    def test_plain_language_concealment(self):
        src = "姓名：陈宁\n手机号：13800138000\n邮箱：abc@example.org"
        both = [("name", "陈宁"), ("phone", "13800138000")]
        for instruction in ("请把姓名和电话号码隐藏起来", "不要显示姓名和手机号", "姓名和手机号不要显示"):
            self.assertEqual(self.detected(src, instruction, enabled=set()), both)
        for instruction in (
            "不要显示手机号",
            "手机号不要显示",
            "别显示我的手机号",
            "手机号不能公开",
            "不要保留手机号",
            "Don't show phone numbers",
        ):
            self.assertEqual(self.detected(src, instruction, enabled=set()), both[1:])
        self.assertEqual(self.detected(src, "请对姓名进行脱敏", enabled=set()), both[:1])
        self.assertEqual(self.detected(src, "姓名和手机号不要隐藏"), [("email", "abc@example.org")])

    def test_keep_does_not_spread(self):
        src = "姓名：陈宁、周梅\n手机号：13800138000\n邮箱：abc@example.org"
        expected = [("name", "周梅"), ("phone", "13800138000"), ("email", "abc@example.org")]
        self.assertEqual(self.detected(src, "保留‘陈宁’，手机号和姓名隐藏起来"), expected)
        self.assertEqual(self.detected(src, "保留‘陈宁’；手机号不要显示"), expected)
        self.assertEqual(self.detected(src, "保留‘陈宁’。手机号和邮箱"), expected)
        text = "容量保持率：91%，13800138000，abc@example.org"
        self.assertEqual(self.detected(text, "保留容量保持率"), expected[1:])
        for instruction in (
            "保留‘未识别’和姓名，另有要求",
            "不要随意显示姓名和手机号",
            "保留邮箱，隐藏‘未命中’",
        ):
            result = scan(src, DEFAULT, instruction)
            self.assertTrue(result.warnings)
            self.assertEqual([h.kind for h in result.hits], ["name", "name", "phone", "email"])
