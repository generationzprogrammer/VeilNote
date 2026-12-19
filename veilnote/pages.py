"""三个界面的原生布局，操作都委托给同一个本机会话。"""

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import QFrame, QLineEdit, QSizePolicy, QSplitter, QStackedWidget, QWidget

from .dialogs import guide
from .editors import DropArea, Editor, TextCard
from .motion import MotionButton
from .style import button, card, column, icon, label, row


def input_page(app):
    L = app.localize
    page = QWidget()
    v = column(15)
    page.setLayout(v)
    header = row(6)
    header.addWidget(label(L("准备分享的内容", "Prepare your text"), "heading"))
    header.addStretch()
    app.example_btn = button(L("试用示例", "Try an example"), app.example, "link", "example")
    app.clear_btn = button(L("清空", "Clear"), app.clear_all, "link", "clear")
    app.type_btn = button(L("输入文字", "Type text"), app.type_text, "link", "file")
    app.open_btn = button(L("更换文件", "Open another"), app.choose_file, "link", "folder")
    for b in (app.example_btn, app.type_btn, app.open_btn, app.clear_btn):
        header.addWidget(b)
    v.addLayout(header)
    block, body = card(10, 0)
    v.addWidget(block, 1)
    app.deck = QStackedWidget()
    body.addWidget(app.deck)
    app.empty = DropArea(L, app.choose_file, app.paste_source)
    app.deck.addWidget(app.empty)
    panel = QWidget()
    pv = column(3)
    panel.setLayout(pv)
    app.source = Editor(L("待处理的原文", "Original text"))
    app.source.textChanged.connect(app.source_changed)
    app.source.dropped.connect(app.read_file)
    app.source.refused.connect(app.bad_drop)
    pv.addWidget(app.source, 1)
    bar = row()
    app.origin = label("", "muted")
    app.origin.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
    app.count = label("", "muted")
    bar.addWidget(app.origin, 1)
    bar.addWidget(app.count)
    bar.addWidget(button(L("粘贴文字", "Paste text"), app.paste_source, "link", "paste"))
    pv.addLayout(bar)
    app.deck.addWidget(panel)
    app.file_note = label("", "warn", True)
    app.file_note.hide()
    v.addWidget(app.file_note)
    options, box = card(17, 9)
    v.addWidget(options)
    bar = row(8)
    bar.addWidget(label(L("要保护哪些信息？", "What should stay private?"), "section"))
    bar.addStretch()
    app.scope_btn = button("", app.settings, "link", "settings")
    bar.addWidget(app.scope_btn)
    box.addLayout(bar)
    app.instruction = QLineEdit()
    app.instruction.setMaxLength(600)
    app.instruction.setAccessibleName(L("保护要求", "Protection instructions"))
    app.instruction.setPlaceholderText(
        L("选填，例如：隐藏姓名和单位，保留邮箱", "Optional, e.g. hide names and organizations, keep emails")
    )
    app.instruction.setMinimumHeight(44)
    app.instruction.returnPressed.connect(app.analyze)
    app.instruction.textEdited.connect(app.reset_exceptions)
    app.instruction.setClearButtonEnabled(True)
    box.addWidget(app.instruction)
    app.summary = label("", "muted", True)
    box.addWidget(app.summary)
    bottom = row()
    app.input_note = label(
        L(
            "本机识别，无需登录。分享前请检查脱敏结果。",
            "No sign-in required. Review the protected text before sharing.",
        ),
        "muted",
        True,
    )
    bottom.addWidget(app.input_note, 1)
    app.run_btn = button(L("开始脱敏", "Protect text"), app.analyze, "primary", "shield", "Ctrl+Return")
    bottom.addWidget(app.run_btn)
    v.addLayout(bottom)
    return page


def compare_page(app):
    L = app.localize
    page = QWidget()
    v = column(12)
    page.setLayout(v)
    top = row()
    top.addWidget(button(L("返回编辑", "Edit text"), app.edit_page, "link", "back"))
    app.find_box = QLineEdit()
    app.find_box.setAccessibleName(L("在原文中查找", "Find in original"))
    app.find_box.setPlaceholderText(L("查找原文   Ctrl+F", "Find text   Ctrl+F"))
    app.find_box.setToolTip(
        L("输入字词，按回车查找下一处", "Type a phrase and press Enter for the next match")
    )
    app.find_box.setClearButtonEnabled(True)
    app.find_box.setMaxLength(500)
    app.find_box.setFixedWidth(167)
    app.find_box.returnPressed.connect(app.find_next)
    app.find_key = QShortcut(QKeySequence.Find, page)
    app.find_key.setContext(Qt.WidgetWithChildrenShortcut)
    app.find_key.activated.connect(app.focus_search)
    top.addWidget(app.find_box)
    top.addStretch()
    app.match_count = label("", "section")
    top.addWidget(app.match_count)
    app.previous = button("", lambda: app.navigate(-1), "plain", "prev")
    app.following = button("", lambda: app.navigate(1), "plain", "next")
    for w, name in [
        (app.previous, L("上一处", "Previous match")),
        (app.following, L("下一处", "Next match")),
    ]:
        w.setToolTip(name)
        w.setAccessibleName(name)
        w.setFixedWidth(42)
        top.addWidget(w)
    top.addStretch()
    top.addWidget(button(L("保护范围", "Settings"), app.settings, "link", "settings"))
    v.addLayout(top)
    app.rules_line = label("", "green", True)
    v.addWidget(app.rules_line)
    app.warning = label("", "warn", True)
    v.addWidget(app.warning)
    split = QSplitter(Qt.Horizontal)
    split.setChildrenCollapsible(False)
    split.setHandleWidth(12)
    app.left = TextCard(L("原文", "Original"))
    app.right = TextCard(L("脱敏文本", "Protected text"), portrait="girl")
    app.add_btn = button(L("保护所选词", "Protect selection"), app.protect_word, "link", "plus")
    app.keep_btn = button(L("保留此处", "Keep here"), app.keep_one, "link", "undo")
    app.left.top.addWidget(app.add_btn)
    app.left.top.addWidget(app.keep_btn)
    app.undo_btn = button(L("撤销调整", "Undo edit"), app.undo, "link", "undo")
    app.right.top.addWidget(app.undo_btn)
    app.left.edit.selectionChanged.connect(app.controls)
    app.left.edit.cursorPositionChanged.connect(app.controls)
    app.left.edit.verticalScrollBar().valueChanged.connect(
        lambda: app.sync_pair(app.left.edit, app.right.edit)
    )
    app.right.edit.verticalScrollBar().valueChanged.connect(
        lambda: app.sync_pair(app.right.edit, app.left.edit)
    )
    for frame in (app.left, app.right):
        split.addWidget(frame)
    split.setSizes([500, 500])
    v.addWidget(split, 1)
    v.addWidget(
        label(
            L(
                "在左侧选中文字可补充保护。请核对右侧的代号和仍可识别身份的细节。",
                "Select words on the left to protect them. Check the right side for details that could still identify someone.",
            ),
            "muted",
            True,
        )
    )
    actions = row(8)
    actions.addWidget(button(L("保存对照表", "Save key"), app.save_current_key, "link", "save"))
    actions.addStretch()
    app.save_btn = button(L("导出文本", "Export text"), app.export_review, "plain", "save")
    app.copy_btn = button(L("确认并复制", "Confirm and copy"), app.copy_review, "primary", "copy")
    actions.addWidget(app.save_btn)
    actions.addWidget(app.copy_btn)
    v.addLayout(actions)
    return page


def reply_page(app):
    L = app.localize
    page = QWidget()
    v = column(13)
    page.setLayout(v)
    top = row(4)
    top.addWidget(label(L("还原模型回复", "Restore a reply"), "heading"))
    top.addStretch()
    app.load_btn = button(L("打开对照表", "Open key"), app.open_key, "link", "folder")
    app.key_btn = button(L("保存对照表", "Save key"), app.save_key, "link", "save")
    top.addWidget(app.load_btn)
    top.addWidget(app.key_btn)
    v.addLayout(top)
    keyrow = row(5)
    app.key_note = label("", "muted", True)
    keyrow.addWidget(app.key_note, 1)
    app.current_key = button(L("使用当前文档", "Use current document"), app.use_current_key, "link", "back")
    keyrow.addWidget(app.current_key)
    v.addLayout(keyrow)
    split = QSplitter(Qt.Horizontal)
    split.setChildrenCollapsible(False)
    split.setHandleWidth(12)
    app.answer = TextCard(L("模型回复", "Model reply"), False)
    app.answer.edit.setPlaceholderText(L("把模型的回答粘贴到这里", "Paste the model’s response here"))
    app.answer.edit.textChanged.connect(app.schedule_restore)
    app.answer.top.addWidget(button(L("粘贴", "Paste"), app.paste_reply, "link", "paste"))
    app.answer.top.addWidget(button(L("清空", "Clear"), app.answer.edit.clear, "link", "clear"))
    app.revealed = TextCard(L("还原结果", "Restored text"), portrait="boy")
    app.revealed.edit.setPlaceholderText(
        L("匹配的代号会自动换回原文", "Recognized tokens will return to their original text")
    )
    app.reveal_count = label("", "green")
    app.revealed.top.addWidget(app.reveal_count)
    split.addWidget(app.answer)
    split.addWidget(app.revealed)
    split.setSizes([500, 500])
    v.addWidget(split, 1)
    app.reply_note = label("", "muted", True)
    v.addWidget(app.reply_note)
    actions = row(8)
    actions.addWidget(button(L("返回脱敏", "Back to protection"), app.protection_page, "link", "back"))
    actions.addWidget(button(L("清空会话", "Clear session"), app.clear_all, "link", "clear"))
    actions.addStretch()
    app.save_reply = button(L("导出还原文本", "Save restored text"), app.export_reply, "plain", "save")
    app.copy_reply = button(L("复制还原结果", "Copy restored text"), app.copy_restored, "primary", "copy")
    actions.addWidget(app.save_reply)
    actions.addWidget(app.copy_reply)
    v.addLayout(actions)
    return page


def build(app):
    L = app.localize
    base = QWidget()
    base.setObjectName("base")
    outer = column(0)
    base.setLayout(outer)
    bar = QFrame()
    bar.setObjectName("bar")
    bar.setFixedHeight(71)
    header = row(6)
    header.setContentsMargins(22, 0, 20, 0)
    bar.setLayout(header)
    logo = label("")
    logo.setPixmap(icon("logo").pixmap(QSize(35, 35)))
    header.addWidget(logo)
    if app.lang == "zh":
        header.addWidget(label("隐笺", "brand"))
    header.addWidget(label("VeilNote", "name"))
    header.addStretch(1)
    app.nav_main = button(L("文件脱敏", "Protect"), app.protection_page, "nav", "file")
    app.nav_reply = button(L("还原回复", "Restore"), app.restore_page, "nav", "refresh")
    for nav in (app.nav_main, app.nav_reply):
        nav.setCheckable(True)
        header.addWidget(nav)
    header.addStretch(1)
    status = label("")
    status.setPixmap(icon("shield").pixmap(QSize(17, 17)))
    header.addWidget(status)
    header.addWidget(label(L("本机处理", "Local only"), "green"))
    header.addSpacing(5)
    if app.motion.available:
        header.addWidget(MotionButton(app))
    header.addWidget(button(L("使用说明", "Guide"), lambda: guide(app), "link", "help"))
    header.addWidget(button(L("EN", "中文"), app.toggle_language, "link"))
    outer.addWidget(bar)
    middle = row(0)
    middle.setContentsMargins(30, 18, 30, 19)
    app.stack = QStackedWidget()
    app.stack.setMaximumWidth(1150)
    app.stack.addWidget(input_page(app))
    app.stack.addWidget(compare_page(app))
    app.stack.addWidget(reply_page(app))
    middle.addStretch(1)
    middle.addWidget(app.stack, 100)
    middle.addStretch(1)
    outer.addLayout(middle, 1)
    app.setCentralWidget(base)
