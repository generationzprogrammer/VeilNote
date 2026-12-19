"""纯文本编辑器与并排校对控件。编辑区禁止接收富文本和外部资源。"""

from array import array
from bisect import bisect_right

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QTextCharFormat, QTextCursor
from PySide6.QtWidgets import QFrame, QPlainTextEdit, QTextEdit, QWidget

from .motion import picture
from .platform import plain_data
from .style import Paper, button, column, label, row


class Editor(QPlainTextEdit):
    dropped = Signal(str)
    refused = Signal()

    def __init__(self, title, readonly=False):
        super().__init__()
        self.setObjectName("paper")
        self.setAccessibleName(title)
        self.setReadOnly(readonly)
        self.setMinimumSize(50, 72)
        self.setTabChangesFocus(True)
        self.document().setDocumentMargin(9)
        self.offsets = None

    def dragEnterEvent(self, e):
        if not self.isReadOnly() and e.mimeData().hasUrls():
            e.acceptProposedAction()
            return
        super().dragEnterEvent(e)

    def dragMoveEvent(self, e):
        if not self.isReadOnly() and e.mimeData().hasUrls():
            e.acceptProposedAction()
            return
        super().dragMoveEvent(e)

    def dropEvent(self, e):
        if not self.isReadOnly() and e.mimeData().hasUrls():
            urls = e.mimeData().urls()
            if len(urls) == 1 and urls[0].isLocalFile():
                self.dropped.emit(urls[0].toLocalFile())
            else:
                self.refused.emit()
            e.acceptProposedAction()
            return
        super().dropEvent(e)

    def insertFromMimeData(self, data):
        if not self.isReadOnly() and data.hasText():
            self.insertPlainText(data.text())

    def createMimeDataFromSelection(self):
        return plain_data(self.textCursor().selectedText().replace("\u2029", "\n"))

    def put(self, text, ranges, color, uncertain=()):
        self.setPlainText(text)
        self.offsets = None
        # Qt 用 UTF-16 计数，补偿表情及生僻字等额外码元。
        if not text.isascii() and any(ord(c) > 65535 for c in text):
            self.offsets = array("I", [0])
            n = 0
            for c in text:
                n += 1 + (ord(c) > 65535)
                self.offsets.append(n)
        highlights = []
        for spans, shade in ((ranges, color), (uncertain, "#FFD48B")):
            fmt = QTextCharFormat()
            fmt.setBackground(QColor(shade))
            fmt.setForeground(QColor("#143A32"))
            for left, right in spans:
                entry = QTextEdit.ExtraSelection()
                entry.cursor = self.range_cursor(left, right)
                entry.format = fmt
                highlights.append(entry)
        self.setExtraSelections(highlights)

    def range_cursor(self, left, right):
        cursor = QTextCursor(self.document())
        cursor.setPosition(self.offsets[left] if self.offsets is not None else left)
        cursor.setPosition(self.offsets[right] if self.offsets is not None else right, QTextCursor.KeepAnchor)
        return cursor

    def selection(self):
        cursor = self.textCursor()
        positions = (cursor.selectionStart(), cursor.selectionEnd())
        if self.offsets is not None:
            return tuple(bisect_right(self.offsets, x) - 1 for x in positions)
        return positions

    def show_range(self, left, right):
        self.setTextCursor(self.range_cursor(left, right))
        self.ensureCursorVisible()


class DropArea(QWidget):
    def __init__(self, L, choose, paste):
        super().__init__()
        layout = column(12)
        layout.addStretch()
        self.setLayout(layout)
        self.illustration = picture("home", 276, 106)
        self.paper = self.illustration or Paper()
        if self.illustration:
            self.illustration.setScaledContents(True)
        layout.addWidget(self.paper, 0, Qt.AlignCenter)
        layout.addWidget(
            label(L("拖入文件，或粘贴文字", "Drop a file or paste text"), "empty"), 0, Qt.AlignCenter
        )
        self.formats = label(
            "Word   ·   PDF   ·   Excel   ·   TXT   ·   CSV   ·   TSV   ·   Markdown", "muted"
        )
        layout.addWidget(self.formats, 0, Qt.AlignCenter)
        actions = row(12)
        actions.addStretch()
        actions.addWidget(button(L("打开文件", "Open file"), choose, "primary", "folder", "Ctrl+O"))
        actions.addWidget(button(L("粘贴文字", "Paste text"), paste, "plain", "paste"))
        actions.addStretch()
        layout.addSpacing(5)
        layout.addLayout(actions)
        layout.addStretch()

    def resizeEvent(self, e):
        height = e.size().height()
        if self.illustration:
            # 紧凑窗口保留小幅插画，避免上传按钮被挤出可见范围。
            available = min(106, max(50, height - 132))
            self.layout().setSpacing(6 if height < 252 else 12)
            self.illustration.setFixedSize(round(available * 680 / 260), available)
            self.paper.setVisible(height >= 182)
        else:
            self.paper.setVisible(height >= 240)
        self.formats.setVisible(height >= 135)
        super().resizeEvent(e)


class TextCard(QFrame):
    def __init__(self, title, readonly=True, portrait=None):
        super().__init__()
        self.setObjectName("card")
        self.setMinimumWidth(190)
        layout = column(4)
        layout.setContentsMargins(14, 10, 14, 10)
        self.top = row(5)
        if portrait:
            avatar = picture(portrait, 34, 34)
            if avatar:
                self.top.addWidget(avatar)
                self.top.addSpacing(2)
        self.title = label(title, "section")
        self.title.setMinimumHeight(36)
        self.top.addWidget(self.title)
        self.top.addStretch()
        layout.addLayout(self.top)
        self.edit = Editor(title, readonly)
        layout.addWidget(self.edit, 1)
        self.setLayout(layout)
