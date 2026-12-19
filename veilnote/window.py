"""隐笺桌面端。原文与代号只在窗口会话内传递，由用户明确触发复制和保存。"""

from pathlib import Path

from PySide6.QtCore import Qt, QThread, QTimer
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import QApplication, QDialog, QFileDialog, QMainWindow, QMessageBox

from . import pages
from .dialogs import Scope
from .files import MAX_CHARS, read_document, save_text
from .motion import Motion
from .platform import copy_plain, local_path
from .records import DEFAULTS, LABELS, Session, restore
from .rules import scan
from .style import icon, theme
from .vault import load_map, save_map

DEMO = """项目：春溪计划
负责人：林小满
所属单位：青禾材料研究院
联系电话：138 0000 2468
邮箱：lin@example.org

会议纪要
林小满将在周五提交第一轮结果。
实验温度：25 ℃
电解液配方：1 M LiPF6，EC:DMC = 1:1
容量保持率：91.6%。"""

EN_DEMO = """Project: Spring Creek
Name: Nora Bell
Company: Cedar Materials
Phone: 138 0000 2468
Email: nora@example.org

Nora Bell will present the first results on Friday.
Temperature: 25 °C
Capacity retention: 91.6%"""


class Job(QThread):
    """耗时的文件解析和字词匹配放在后台，主窗只在任务成功后替换当前内容。"""

    def __init__(self, parent, work):
        super().__init__(parent)
        self.work = work
        self.result = None
        self.error = ""

    def run(self):
        try:
            self.result = self.work()
        except ValueError as exc:
            self.error = str(exc) or "error"
        except Exception:
            self.error = "error"


class Window(QMainWindow):
    def __init__(self):
        super().__init__()
        self.lang = "zh"
        self.enabled = set(DEFAULTS)
        self.terms = ()
        self.skipped = set()
        self.history = []
        self.review = None
        self.session = Session()
        self.loaded_key = None
        self.published = {}
        self.last_settings = None
        self.key_saved = False
        self.used = False
        self.active_path = None
        self.is_example = False
        self.file_warnings = []
        self.file_messages = {}
        self.worker = None
        self.current = -1
        self.focus_next = None
        self.moving = False
        self.return_to = 0
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.restore_reply)
        self.motion = Motion(self)
        self._reply_shown = False
        self.setAcceptDrops(True)
        self.setWindowIcon(icon("logo"))
        self.resize(1100, 784)
        self.setMinimumSize(840, 605)
        self.create_pages()
        screen = self.screen().availableGeometry()
        self.resize(min(1100, screen.width() - 32), min(800, screen.height() - 65))
        self.move(screen.center() - self.rect().center())

    def localize(self, zh, en):
        return zh if self.lang == "zh" else en

    def create_pages(self):
        self.setWindowTitle(self.localize("隐笺  VeilNote", "VeilNote"))
        self.setStyleSheet(theme(self.lang))
        pages.build(self)
        self.scope_summary()
        self.update_source()
        self.switch(0)
        self.restore_reply()

    def toggle_language(self):
        if self.worker:
            return
        pos = self.stack.currentIndex()
        previous_page = self.return_to
        text = self.source.toPlainText()
        instruction = self.instruction.text()
        reply = self.answer.edit.toPlainText()
        typing = self.deck.currentIndex()
        self.lang = "en" if self.lang == "zh" else "zh"
        self.file_warnings = self.file_messages.get(self.lang, self.file_warnings)
        self.timer.stop()
        self.create_pages()
        self.return_to = previous_page
        self.source.blockSignals(True)
        self.source.setPlainText(text)
        self.source.blockSignals(False)
        self.deck.setCurrentIndex(typing)
        self.instruction.setText(instruction)
        self.answer.edit.setPlainText(reply)
        self.update_source()
        if self.review:
            if self.last_settings:
                enabled, inst, terms = self.last_settings
                result = scan(self.review.source, enabled, inst, terms, lang=self.lang)
                self.review.rules = result.rules
                self.review.warnings = result.warnings
            self.draw_review()
        self.switch(pos)
        self.restore_reply()

    def switch(self, index):
        self.motion.stop()
        self.stack.setCurrentIndex(index)
        self.nav_main.setChecked(index != 2)
        self.nav_reply.setChecked(index == 2)
        if index != 2:
            self.return_to = index
        self.statusBar().hide()

    def protection_page(self):
        self.switch(self.return_to)

    def restore_page(self):
        self.switch(2)
        self.restore_reply()
        self.answer.edit.setFocus()

    def edit_page(self):
        self.switch(0)
        self.source.setFocus()

    def toast(self, text):
        self.statusBar().show()
        self.statusBar().showMessage(text, 5200)
        QTimer.singleShot(5300, self.hide_status)

    def hide_status(self):
        if not self.statusBar().currentMessage():
            self.statusBar().hide()

    def alert(self, text):
        box = QMessageBox(self)
        box.setWindowTitle("VeilNote")
        box.setTextFormat(Qt.PlainText)
        box.setText(text)
        box.addButton(self.localize("知道了", "OK"), QMessageBox.AcceptRole)
        box.exec()

    def confirm(self, text):
        box = QMessageBox(self)
        box.setWindowTitle("VeilNote")
        box.setTextFormat(Qt.PlainText)
        box.setText(text)
        yes = box.addButton(self.localize("继续", "Continue"), QMessageBox.AcceptRole)
        no = box.addButton(self.localize("取消", "Cancel"), QMessageBox.RejectRole)
        box.setDefaultButton(no)
        box.exec()
        return box.clickedButton() == yes

    def task(self, work, success):
        if self.worker:
            return
        self.worker = Job(self, work)
        self.worker.finished.connect(self.finish_task)
        self.on_success = success
        self.centralWidget().setEnabled(False)
        self.statusBar().show()
        self.statusBar().showMessage(self.localize("正在本机处理…", "Processing on this device…"))
        self.worker.start()

    def finish_task(self):
        job = self.worker
        self.worker = None
        self.centralWidget().setEnabled(True)
        self.statusBar().clearMessage()
        self.statusBar().hide()
        success = self.on_success
        self.on_success = None
        job.deleteLater()
        if job.error:
            return self.alert(
                job.error
                if job.error != "error"
                else self.localize(
                    "处理失败，请检查文件或分段粘贴文字。",
                    "Could not process the text. Try a smaller section.",
                )
            )
        success(job.result)

    def settings(self):
        dlg = Scope(self)
        try:
            if dlg.exec() != QDialog.Accepted:
                return
            enabled, terms = dlg.values()
        finally:
            dlg.deleteLater()
        if len(terms) > 500 or any(len(t) > 500 for t in terms):
            return self.alert(
                self.localize(
                    "最多 500 个字词，每个不超过 500 字。", "Use up to 500 terms of 500 characters each."
                )
            )
        old = (self.enabled, self.terms)
        self.enabled, self.terms = enabled, terms
        self.scope_summary()
        if old != (enabled, terms):
            self.history = []
            self.skipped = set()
            if self.stack.currentIndex() == 1:
                self.edit_page()
                self.analyze()

    def scope_summary(self):
        L = self.localize
        items = [L(*pair) for k, pair in LABELS.items() if k in self.enabled]
        n = len(items)
        self.scope_btn.setText(L(f"保护范围  ·  {n} 项", f"Settings  ·  {n} types"))
        words = "、".join(items) if self.lang == "zh" else ", ".join(items)
        if self.terms:
            words += L(f"    自定义 {len(self.terms)} 个字词", f"    {len(self.terms)} custom terms")
        self.summary.setText(
            (L("自动识别  ", "Detecting  ") + words)
            if n
            else (
                words
                or L(
                    "尚未选择类别，可直接填写保护要求。",
                    "No categories selected. You can describe what to protect.",
                )
            )
        )

    def keyPressEvent(self, e):
        if self.worker:
            return
        if (
            self.stack.currentIndex() == 0
            and e.matches(QKeySequence.Paste)
            and self.deck.currentIndex() == 0
            and not self.instruction.hasFocus()
        ):
            self.paste_source()
            return
        if e.matches(QKeySequence.Open):
            self.choose_file()
            return
        super().keyPressEvent(e)

    def dragEnterEvent(self, e):
        if not self.worker and e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        if self.worker:
            return
        urls = e.mimeData().urls()
        if len(urls) == 1 and urls[0].isLocalFile():
            self.read_file(urls[0].toLocalFile())
        else:
            self.bad_drop()
        e.acceptProposedAction()

    def bad_drop(self):
        self.alert(self.localize("请一次拖入一个本地文件。", "Drop one local file at a time."))

    def choose_file(self):
        L = self.localize
        name, _ = QFileDialog.getOpenFileName(
            self,
            L("打开本机文件", "Open a local file"),
            "",
            L("支持的文档", "Documents") + " (*.docx *.xlsx *.pdf *.txt *.md *.csv *.tsv)",
        )
        if name:
            self.read_file(name)

    def read_file(self, name):
        if self.worker:
            return
        try:
            path = local_path(name)
        except (OSError, ValueError):
            return self.bad_drop()
        if path.suffix.lower() == ".vkey":
            self.open_key(path)
            return
        if not self.can_replace():
            return
        language = self.lang
        self.task(lambda: read_document(path, language), lambda doc: self.imported(doc, path))

    def imported(self, doc, path):
        self.set_document(doc.text, path, doc.warnings)
        self.file_messages = {lang: doc.warning_texts(lang) for lang in ("zh", "en")}

    def can_replace(self):
        if not (self.source.toPlainText() or self.mapping() or self.answer.edit.toPlainText()):
            return True
        return self.confirm(
            self.localize(
                "继续会清空当前内容和对照表。如需稍后还原，请先保存对照表。",
                "This clears the current text and key. Save the key first if you need it later.",
            )
        )

    def set_document(self, text, path=None, warnings=(), example=False):
        self._reply_shown = False
        preserve = path is not None and not (
            self.source.toPlainText() or self.review or self.loaded_key or self.answer.edit.toPlainText()
        )
        self.session = Session()
        self.published = {}
        self.last_settings = None
        self.loaded_key = None
        self.used = False
        self.key_saved = False
        self.history = []
        self.skipped = set()
        self.review = None
        self.active_path = path
        self.is_example = example
        self.file_warnings = list(warnings)
        self.file_messages = {}
        if not preserve:
            self.terms = ()
            self.instruction.setText("")
        self.scope_summary()
        self.left.edit.clear()
        self.find_box.setText("")
        self.right.edit.clear()
        self.answer.edit.clear()
        self.revealed.edit.clear()
        self.deck.setCurrentIndex(1 if text else 0)
        self.source.setPlainText(text)
        self.update_source()
        self.switch(0)
        if text:
            self.source.setFocus()

    def example(self):
        if not self.can_replace():
            return
        self.enabled = set(DEFAULTS)
        self.set_document(self.localize(DEMO, EN_DEMO), example=True)
        self.instruction.setText(
            self.localize(
                "隐藏项目名称和实验温度，保留容量保持率",
                "Hide project name and temperature, keep capacity retention",
            )
        )

    def type_text(self):
        self.deck.setCurrentIndex(1)
        self.source.setFocus()
        self.update_source()

    def clear_all(self):
        if self.can_replace():
            self.enabled = set(DEFAULTS)
            self.set_document("")

    def paste_source(self):
        text = QApplication.clipboard().text()
        if not text.strip():
            return self.alert(self.localize("剪贴板里没有文字。", "There is no text on the clipboard."))
        if len(text) > MAX_CHARS:
            return self.too_long()
        self.type_text()
        self.source.insertPlainText(text)

    def too_long(self):
        self.alert(
            self.localize("一次最多处理 20 万字，请分段粘贴。", "Paste up to 200,000 characters at a time.")
        )

    def source_changed(self):
        self.reset_exceptions()
        self.update_source()

    def reset_exceptions(self):
        self.skipped = set()
        self.history = []
        self.focus_next = None

    def update_source(self):
        L = self.localize
        editing = self.deck.currentIndex() == 1
        n = max(0, self.source.document().characterCount() - 1)
        self.run_btn.setEnabled(n > 0)
        self.example_btn.setVisible(not editing)
        self.type_btn.setVisible(not editing)
        self.open_btn.setVisible(editing)
        self.clear_btn.setVisible(editing)
        self.count.setText(L(f"{n:,} 字", f"{n:,} characters"))
        title = self.active_path.name if self.active_path else L("输入的文字", "Entered text")
        if self.is_example:
            title = L("内置示例 · 虚构资料", "Built-in example · Fictitious data")
        self.origin.setText(title)
        self.origin.setToolTip(title)
        self.file_note.setVisible(bool(self.file_warnings))
        self.file_note.setText("  ".join(self.file_warnings))

    def analyze(self):
        if self.worker:
            return
        text = self.source.toPlainText()
        if not text.strip():
            return self.alert(self.localize("请先导入文件或输入文字。", "Import a file or enter text first."))
        if len(text) > MAX_CHARS:
            return self.too_long()
        self.loaded_key = None
        args = (text, set(self.enabled), self.instruction.text(), self.terms, self.skipped.copy(), self.lang)
        self.task(lambda: self.session.build(*args), lambda r: self.result_ready(r, args[1:4]))

    def result_ready(self, review, settings):
        first = self.review is None or review.source != self.review.source
        self.last_settings = settings
        self.review = review
        self.current = -1
        self.key_saved = False
        self.draw_review()
        self.switch(1)
        if self.focus_next:
            start, end = self.focus_next
            self.focus_next = None
            self.locate(start, end)
        elif first and review.marks:
            self.motion.play("protect", len(review.marks))

    def draw_review(self):
        r = self.review
        L = self.localize
        self.left.edit.put(r.source, [(m.start, m.end) for m in r.marks], "#FFE7B8")
        self.right.edit.put(r.text, [(m.out_start, m.out_end) for m in r.marks], "#C4EFE4")
        self.match_count.setText(L(f"已替换 {len(r.marks)} 处", f"{len(r.marks)} replacements"))
        self.match_count.setToolTip("")
        self.previous.setEnabled(bool(r.marks))
        self.following.setEnabled(bool(r.marks))
        self.undo_btn.setEnabled(bool(self.history))
        notes = []
        if self.terms:
            notes.append(
                L(f"优先保护 {len(self.terms)} 个自定义词", f"{len(self.terms)} custom terms take priority")
            )
        if self.skipped:
            notes.append(L(f"手动保留 {len(self.skipped)} 处", f"{len(self.skipped)} kept manually"))
        if r.rules:
            notes.append(L("输入要求  ", "Instructions   ") + L("、", ", ").join(r.rules))
        summary = "    ·    ".join(notes)
        self.rules_line.setText(summary if len(summary) < 115 else summary[:112] + "…")
        self.rules_line.setToolTip(summary)
        self.rules_line.setVisible(bool(notes))
        warnings = list(r.warnings)
        if not r.marks:
            warnings.insert(
                0,
                L(
                    "没有识别到需要替换的内容。请在原文中选中要保护的字词。",
                    "No matches. Select words in the original to protect them.",
                ),
            )
        self.warning.setText("  ".join(warnings)[:280])
        self.warning.setVisible(bool(warnings))
        self.warning.setToolTip("\n".join(warnings))
        self.copy_btn.setEnabled(bool(r.marks))
        self.save_btn.setEnabled(bool(r.marks))
        self.controls()

    def navigate(self, delta):
        marks = self.review.marks
        if not marks:
            return
        self.current = (
            (self.current + delta) % len(marks) if self.current >= 0 else (0 if delta > 0 else len(marks) - 1)
        )
        mark = marks[self.current]
        self.moving = True
        try:
            self.left.edit.show_range(mark.start, mark.end)
            self.right.edit.show_range(mark.out_start, mark.out_end)
        finally:
            self.moving = False
        self.match_count.setText(f"{self.current + 1} / {len(marks)}")
        self.match_count.setToolTip(mark.token)

    def sync_pair(self, leader, follower):
        if self.moving or self.stack.currentIndex() != 1:
            return
        self.moving = True
        try:
            a, b = leader.verticalScrollBar(), follower.verticalScrollBar()
            if a.maximum() and b.maximum():
                b.setValue(round(b.maximum() * a.value() / a.maximum()))
        finally:
            self.moving = False

    def focus_search(self):
        self.find_box.setFocus()
        self.find_box.selectAll()

    def find_next(self):
        """仅查找原文，按回车继续寻找下一处，也允许直接补选漏掉的词。"""
        word = self.find_box.text().strip()
        if not word or not self.review:
            return
        text = self.review.source
        _, offset = self.left.edit.selection()
        start = text.find(word, offset)
        if start < 0:
            start = text.find(word)
        if start < 0:
            self.left.edit.setTextCursor(self.left.edit.range_cursor(0, 0))
            return self.toast(self.localize("原文中未找到这个词", "No match in the original"))
        self.locate(start, start + len(word))
        self.left.edit.show_range(start, start + len(word))

    def locate(self, start, end):
        """调整后在原文和结果中同时回到刚才的位置。"""
        shift = 0
        for index, mark in enumerate(self.review.marks):
            if mark.start <= start < mark.end:
                self.current = index
                self.navigate(0)
                break
            if mark.end <= start:
                shift = mark.out_end - mark.end
        else:
            self.left.edit.show_range(start, end)
            self.right.edit.show_range(start + shift, min(end + shift, len(self.review.text)))
        self.moving = True
        try:
            self.left.edit.centerCursor()
            self.right.edit.centerCursor()
        finally:
            self.moving = False

    def selected_hit(self):
        if not self.review or not self.left.edit.textCursor().hasSelection():
            return None
        a, b = self.left.edit.selection()
        for m in self.review.marks:
            if m.start <= a < m.end and b <= m.end:
                return m
        return None

    def controls(self):
        if not hasattr(self, "add_btn"):
            return
        self.add_btn.setEnabled(self.left.edit.textCursor().hasSelection())
        self.keep_btn.setEnabled(self.selected_hit() is not None)

    def remember_edit(self):
        self.history.append((self.terms, self.skipped.copy()))
        self.history = self.history[-50:]

    def protect_word(self):
        a, b = self.left.edit.selection()
        value = self.review.source[a:b].strip()
        if not value or len(value) > 500 or "\n" in value:
            return self.alert(
                self.localize(
                    "请选择一行内的字词，最多 500 字。",
                    "Select a phrase of up to 500 characters on one line.",
                )
            )
        if len(self.terms) >= 500 and value not in self.terms:
            return self.alert(self.localize("最多添加 500 个字词。", "Add up to 500 custom terms."))
        self.remember_edit()
        a = self.review.source.index(value, a, b)
        self.focus_next = (a, a + len(value))
        self.terms = tuple(dict.fromkeys((*self.terms, value)))
        self.skipped = {(i, j) for i, j in self.skipped if self.review.source[i:j] != value}
        self.scope_summary()
        self.analyze()

    def keep_one(self):
        hit = self.selected_hit()
        if hit:
            self.remember_edit()
            self.focus_next = hit.start, hit.end
            self.skipped.add((hit.start, hit.end))
            self.analyze()

    def undo(self):
        if self.history:
            self.focus_next = self.left.edit.selection()
            self.terms, self.skipped = self.history.pop()
            self.scope_summary()
            self.analyze()

    def mapping(self):
        if self.loaded_key is not None:
            return self.loaded_key
        return self.document_key()

    def document_key(self):
        return self.published | (self.review.mapping if self.review else {})

    def use_current_key(self):
        self.loaded_key = None
        self.restore_reply()

    def save_current_key(self):
        self.save_key(current=True)

    def save_key(self, *, current=False):
        data = self.document_key() if current else self.mapping()
        if not data:
            return self.alert(self.localize("请先完成一次脱敏。", "Protect some text first."))
        name = self.save_as("VeilNote.vkey", "VeilNote (*.vkey)", ".vkey")
        if name:
            try:
                save_map(name, data)
            except Exception:
                return self.alert(
                    self.localize(
                        "保存失败，请检查本机目录的写入权限。",
                        "Could not save. Check access to the destination folder.",
                    )
                )
            if current or self.loaded_key is None:
                self.key_saved = True
            self.toast(
                self.localize(
                    "对照表已加密。请使用本机同一 Windows 账户打开。",
                    "Key saved. Reopen it on this computer with the same Windows account.",
                )
            )

    def open_key(self, path=None):
        if not path:
            name, _ = QFileDialog.getOpenFileName(
                self, self.localize("打开加密对照表", "Open encrypted key"), "", "VeilNote (*.vkey)"
            )
            if not name:
                return
            path = Path(name)
        try:
            data = load_map(local_path(path))
        except Exception:
            return self.alert(
                self.localize(
                    "无法打开对照表。请确认文件完整，并使用保存时的 Windows 账户和电脑。",
                    "Check the key file and use the Windows account and computer that saved it.",
                )
            )
        if self.mapping() and not self.confirm(
            self.localize(
                "切换对照表后，将用新表还原当前回复。", "Use this key to restore the current reply?"
            )
        ):
            return
        self.loaded_key = data
        self.restore_page()

    def save_as(self, default, filters, suffix):
        name, _ = QFileDialog.getSaveFileName(
            self, self.localize("保存到本机", "Save locally"), default, filters
        )
        if not name:
            return
        try:
            path = local_path(name)
            if not path.suffix:
                path = path.with_suffix(suffix)
                if path.exists() and not self.confirm(
                    self.localize("文件已存在，确认覆盖吗？", "This file exists. Replace it?")
                ):
                    return
            if path.suffix.lower() != suffix or (
                self.active_path and path.resolve() == self.active_path.resolve()
            ):
                raise ValueError()
            return path
        except (OSError, ValueError):
            self.alert(
                self.localize(f"请在本机另存为新的 {suffix} 文件。", f"Choose a new local {suffix} file.")
            )

    def export(self, content, title):
        file = self.save_as(title + ".txt", "Text (*.txt)", ".txt")
        if not file:
            return False
        try:
            save_text(file, content)
        except (ValueError, OSError):
            self.alert(self.localize("导出失败，请换一个可写的本机目录。", "Choose a writable local folder."))
            return False
        self.toast(self.localize("已导出纯文本", "Text file saved"))
        return True

    def confirm_review(self):
        if not self.review or not self.review.marks:
            return False
        if not self.review.warnings:
            return True
        return self.confirm(
            "\n".join(self.review.warnings)[:500]
            + "\n\n"
            + self.localize(
                "确认已核对这些内容，继续使用右侧文字？", "Have you checked these items and want to continue?"
            )
        )

    def copy_review(self):
        if self.confirm_review():
            copy_plain(self.review.text)
            self.published.update(self.review.mapping)
            self.used = True
            self.toast(
                self.localize(
                    "已复制脱敏文本。收到回答后，点上方“还原回复”。",
                    "Protected text copied. Use Restore when you receive the answer.",
                )
            )

    def export_review(self):
        if self.confirm_review() and self.export(
            self.review.text, self.localize("脱敏文本", "Protected text")
        ):
            self.published.update(self.review.mapping)
            self.used = True

    def schedule_restore(self):
        if self.answer.edit.document().isEmpty():
            self._reply_shown = False
            self.motion.stop()
        self.copy_reply.setEnabled(False)
        self.save_reply.setEnabled(False)
        self.timer.start(140)

    def paste_reply(self):
        s = QApplication.clipboard().text()
        if not s.strip():
            return self.alert(self.localize("剪贴板里没有文字。", "There is no text on the clipboard."))
        if len(s) > MAX_CHARS:
            return self.too_long()
        self.answer.edit.setPlainText(s)
        self.restore_reply()

    def restore_reply(self):
        self.timer.stop()
        L = self.localize
        mapping = self.mapping()
        self.current_key.setVisible(self.loaded_key is not None and bool(self.document_key()))
        self.key_btn.setEnabled(bool(mapping))
        if mapping:
            scope = (
                L("已打开加密对照表", "Saved key loaded")
                if self.loaded_key is not None
                else L("当前文档", "Current document")
            )
            message = scope + L(
                f"  ·  {len(mapping)} 个代号。只还原完全匹配的代号。",
                f"  ·  {len(mapping)} tokens. Exact matches only.",
            )
        else:
            message = L(
                "请先脱敏一份文档，或打开以前保存的对照表。",
                "Protect a document or open a previously saved key.",
            )
        self.key_note.setText(message)
        text = self.answer.edit.toPlainText()
        too_long = len(text) > MAX_CHARS
        result, ranges, unknown = "", [], []
        if not too_long and mapping:
            try:
                result, ranges, unknown = restore(text, mapping, highlight=True)
            except ValueError:
                too_long = True
        ready = bool(ranges)
        self.revealed.edit.put(result if ready or unknown else "", ranges, "#C4EFE4", unknown)
        self.reveal_count.setText(L(f"已还原 {len(ranges)} 处", f"{len(ranges)} restored") if ready else "")
        self.copy_reply.setEnabled(ready)
        self.save_reply.setEnabled(ready)
        note = L(
            "还原后会显示真实信息，请留意分享对象。",
            "The restored text contains private information. Check who can see it.",
        )
        if too_long:
            note = L(
                "还原内容过长，请将回复分段粘贴。",
                "The result is too long. Paste the reply in smaller sections.",
            )
        elif unknown:
            extra = (
                L("已还原的内容含真实信息。", "Restored text contains private information.")
                if ready
                else L("请核对对照表。", "Check the key.")
            )
            note = (
                L(
                    f"橙色标出的 {len(unknown)} 处代号未还原，请核对。",
                    f"{len(unknown)} unrecognized tokens are marked in orange. ",
                )
                + extra
            )
        elif text and mapping and not ready:
            note = L(
                "未找到对应代号，请核对对照表及回复文字。", "No matching tokens. Check the key and the reply."
            )
        self.reply_note.setStyleSheet("color:#854811;" if text and (unknown or not ready) else "")
        self.reply_note.setText(note)
        if ready and not self._reply_shown and self.stack.currentIndex() == 2:
            self._reply_shown = True
            self.motion.play("restore", len(ranges))

    def copy_restored(self):
        if self.copy_reply.isEnabled():
            copy_plain(self.revealed.edit.toPlainText())
            self.toast(
                self.localize(
                    "已复制还原结果，其中含真实信息。",
                    "Restored text copied. It contains private information.",
                )
            )

    def export_reply(self):
        if self.save_reply.isEnabled():
            self.export(self.revealed.edit.toPlainText(), self.localize("还原结果", "Restored reply"))

    def closeEvent(self, e):
        self.motion.stop()
        if self.worker:
            e.ignore()
            return
        if self.used and not self.key_saved and self.document_key():
            if not self.confirm(
                self.localize(
                    "对照表还未保存。关闭后将无法用它还原回复。确认关闭？",
                    "The current key has not been saved. Closing will discard it. Continue?",
                )
            ):
                e.ignore()
                return
        e.accept()
