"""用真实 Qt 控件和合成文字测试交互，不使用真实桌面或系统剪贴板。"""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic
from unittest.mock import patch

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from veilnote.dialogs import Scope
from veilnote.vault import save_map
from veilnote.window import DEMO, Window


class DesktopTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setStyle("Fusion")

    def setUp(self):
        self.w = w = Window()
        w.setAttribute(Qt.WA_DontShowOnScreen, True)
        w.show()
        self.messages = []
        w.alert = self.messages.append
        w.confirm = lambda _: True
        self.app.processEvents()

    def tearDown(self):
        self.wait()
        self.w.close()
        self.w.deleteLater()
        self.app.processEvents()

    def wait(self):
        deadline = monotonic() + 12
        while self.w.worker and monotonic() < deadline:
            QTest.qWait(30)
        self.assertIsNone(self.w.worker)
        self.app.processEvents()

    def example(self):
        self.w.example_btn.click()
        self.w.run_btn.click()
        self.wait()
        self.assertEqual(self.w.stack.currentIndex(), 1)
        self.assertEqual(self.messages, [])

    def test_round_trip_and_changed_token(self):
        w = self.w
        self.example()
        r = w.review
        self.assertEqual(len(r.marks), 7)
        self.assertNotIn("春溪计划", r.text)
        self.assertIn("91.6%", r.text)
        self.assertIn("【项目", r.text)
        w.nav_reply.click()
        w.answer.edit.setPlainText(r.text + "【访客99_AAAAAA】")
        QTest.qWait(220)
        self.assertEqual(w.revealed.edit.toPlainText(), DEMO + "【访客99_AAAAAA】")
        self.assertIn("橙色", w.reply_note.text())
        self.assertEqual(len(w.revealed.edit.extraSelections()), 8)
        w.nav_main.click()
        self.assertEqual(w.stack.currentIndex(), 1)

    def test_manual_selection_after_emoji(self):
        w = self.w
        w.type_btn.click()
        w.source.setPlainText("🍃 苍蓝箴言")
        w.run_btn.click()
        self.wait()
        self.assertFalse(w.copy_btn.isEnabled())
        self.assertTrue(w.left.edit.find("苍蓝箴言"))
        w.add_btn.click()
        self.wait()
        self.assertNotIn("苍", w.review.text)
        self.assertTrue(w.review.text.startswith("🍃 【"))
        self.assertTrue(w.copy_btn.isEnabled())

    def test_scope(self):
        dlg = Scope(self.w)
        dlg.options["temperature"].click()
        dlg.words.setPlainText("测试项目\n测试项目\n 另一个 ")
        enabled, words = dlg.values()
        self.assertIn("temperature", enabled)
        self.assertEqual(words, ("测试项目", "另一个"))
        dlg.defaults()
        self.assertNotIn("temperature", dlg.values()[0])
        dlg.reject()

    def test_keep_and_undo(self):
        w = self.w
        self.example()
        w.following.click()
        self.assertIn("【项目", w.match_count.toolTip())
        w.keep_btn.click()
        self.wait()
        self.assertIn("春溪计划", w.review.text)
        w.undo_btn.click()
        self.wait()
        self.assertNotIn("春溪计划", w.review.text)
        w.toggle_language()
        self.assertIn("temperature", w.rules_line.text())
        self.assertIn("【项目", w.review.text)

    def test_configure_before_import(self):
        w = self.w
        w.instruction.setText("隐藏项目名称")
        w.terms = ("春日",)
        with TemporaryDirectory() as d:
            path = Path(d) / "中文样本.txt"
            path.write_text("项目名称：春溪\n春日", encoding="utf8")
            w.read_file(path)
            self.wait()
            self.assertEqual(w.instruction.text(), "隐藏项目名称")
            self.assertEqual(w.terms, ("春日",))
            w.run_btn.click()
            self.wait()
            self.assertNotIn("春溪", w.review.text)
            self.assertNotIn("春日", w.review.text)
            self.assertEqual(path.read_text(encoding="utf8"), "项目名称：春溪\n春日")

    def test_unknown_requirement_needs_confirmation(self):
        w = self.w
        w.example()
        w.instruction.setText("隐藏某些比较重要的信息")
        w.run_btn.click()
        self.wait()
        self.assertTrue(w.review.warnings)
        with patch("veilnote.window.copy_plain") as copy:
            w.confirm = lambda _: False
            w.copy_btn.click()
            copy.assert_not_called()
            w.confirm = lambda _: True
            w.copy_btn.click()
            copy.assert_called_once_with(w.review.text)

    def test_switch_between_keys(self):
        w = self.w
        self.example()
        old = w.review.mapping
        with TemporaryDirectory() as d:
            path = Path(d) / "k.vkey"
            save_map(path, {"【客户22_CCC777】": "小许"})
            w.open_key(path)
            w.answer.edit.setPlainText("【客户22_CCC777】")
            w.restore_reply()
            self.assertEqual(w.revealed.edit.toPlainText(), "小许")
            w.current_key.click()
            self.assertEqual(w.mapping(), old)
            self.assertFalse(w.copy_reply.isEnabled())
        w.nav_main.click()
        w.edit_page()
        w.clear_btn.click()
        self.assertFalse(w.mapping())
        self.assertFalse(w.answer.edit.toPlainText())

    def test_published_code_survives_review(self):
        w = self.w
        self.example()
        code = w.review.marks[0].token
        with patch("veilnote.window.copy_plain"):
            w.copy_btn.click()
        w.following.click()
        w.keep_btn.click()
        self.wait()
        self.assertIn(code, w.mapping())
        self.assertNotIn(code, w.review.mapping)

    def test_search_manual_protection_overrides_keep(self):
        w = self.w
        w.type_btn.click()
        w.source.setPlainText("联系人：周乐乐。电话：13900001100。请致电周乐乐。")
        w.instruction.setText("隐藏电话，保留“周乐乐”")
        w.run_btn.click()
        self.wait()
        self.assertIn("周乐乐", w.review.text)
        w.find_box.setText("周乐乐")
        QTest.keyClick(w.find_box, Qt.Key_Return)
        self.assertTrue(w.add_btn.isEnabled())
        w.add_btn.click()
        self.wait()
        self.assertNotIn("周乐乐", w.review.text)
        self.assertIn("自定义词", w.rules_line.text())
        w.nav_reply.click()
        w.answer.edit.setPlainText(w.review.text + "【姓名01】")
        w.restore_reply()
        self.assertIn("橙色", w.reply_note.text())
        self.assertIn("【姓名01】", w.revealed.edit.toPlainText())

    def test_empty_selection_and_scroll(self):
        w = self.w
        w.type_btn.click()
        w.source.setPlainText("13800001111\n" + "普通段落\n" * 140 + "苍蓝箴言")
        w.run_btn.click()
        self.wait()
        self.assertTrue(w.review.marks)
        self.assertEqual(w.review.marks[0].start, 0)
        self.assertFalse(w.keep_btn.isEnabled())
        w.find_box.setText("苍蓝箴言")
        w.find_next()
        w.add_btn.click()
        self.wait()
        self.assertGreater(w.left.edit.verticalScrollBar().value(), 70)
        self.assertGreater(w.right.edit.verticalScrollBar().value(), 70)
        self.assertNotIn("苍蓝箴言", w.review.text)
