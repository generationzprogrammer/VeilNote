"""保护范围、指令提醒及软件内的分步说明。"""

from PySide6.QtGui import QPainter
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QGridLayout,
    QPlainTextEdit,
    QScrollArea,
    QStyle,
    QStyleOptionButton,
    QWidget,
)

from .records import DEFAULTS, LABELS
from .style import button, card, column, icon, label, row


class Toggle(QCheckBox):
    """保留原生勾选框的键盘与读屏功能，在不同主题下始终显示勾号。"""

    def paintEvent(self, event):
        super().paintEvent(event)
        if self.isChecked():
            option = QStyleOptionButton()
            self.initStyleOption(option)
            rect = self.style().subElementRect(QStyle.SE_CheckBoxIndicator, option, self)
            painter = QPainter(self)
            icon("check", "#FFFFFF").paint(painter, rect.adjusted(1, 1, -1, -1))
            painter.end()


class Scope(QDialog):
    def __init__(self, owner):
        super().__init__(owner)
        L = owner.localize
        self.setWindowTitle(L("保护范围", "Protection settings"))
        self.resize(550, 520)
        v = column(14)
        v.setContentsMargins(20, 20, 20, 20)
        self.setLayout(v)
        top = row()
        top.addWidget(label(L("自动识别", "Automatic detection"), "section"))
        top.addStretch()
        top.addWidget(button(L("恢复默认", "Reset defaults"), self.defaults, "link", "undo"))
        v.addLayout(top)
        c, box = card(14, 10)
        grid = QGridLayout()
        self.options = {}
        for i, (key, names) in enumerate(LABELS.items()):
            if key == "custom":
                continue
            names = {
                "secret": ("密码与密钥", "Passwords and keys"),
                "card": ("银行卡号", "Bank card numbers"),
                "org": ("单位与机构", "Organizations"),
                "id": ("证件号码", "ID numbers"),
            }.get(key, names)
            w = Toggle(L(*names))
            w.setChecked(key in owner.enabled)
            self.options[key] = w
            grid.addWidget(w, i // 2, i % 2)
        box.addLayout(grid)
        v.addWidget(c)
        v.addWidget(label(L("还要保护哪些字词？", "Additional words to protect"), "section"))
        self.words = QPlainTextEdit()
        self.words.setTabChangesFocus(True)
        self.words.setPlainText("\n".join(owner.terms))
        self.words.setPlaceholderText(
            L(
                "每行一个，例如项目代号、客户简称或样品编号",
                "One per line, such as project codes, clients or sample IDs",
            )
        )
        self.words.setAccessibleName(L("自定义字词", "Custom words"))
        v.addWidget(self.words, 1)
        v.addWidget(
            label(
                L(
                    "自定义字词按原样匹配，优先于输入的保留要求。",
                    "Exact custom words take priority over instructions to keep text visible.",
                ),
                "muted",
                True,
            )
        )
        actions = row()
        actions.addStretch()
        actions.addWidget(button(L("取消", "Cancel"), self.reject))
        actions.addWidget(button(L("应用设置", "Apply settings"), self.accept, "primary"))
        v.addLayout(actions)

    def defaults(self):
        for key, w in self.options.items():
            w.setChecked(key in DEFAULTS)

    def values(self):
        words = [s.strip() for s in self.words.toPlainText().splitlines() if s.strip()]
        return {k for k, w in self.options.items() if w.isChecked()}, tuple(dict.fromkeys(words))


def guide(owner):
    L = owner.localize
    w = QDialog(owner)
    w.setWindowTitle(L("使用说明", "How to use VeilNote"))
    w.resize(660, min(684, owner.screen().availableGeometry().height() - 86))
    v = column(12)
    v.setContentsMargins(20, 18, 20, 18)
    w.setLayout(v)
    area = QScrollArea()
    area.setWidgetResizable(True)
    area.setFrameShape(QScrollArea.NoFrame)
    body = QWidget()
    v.addWidget(area, 1)
    area.setWidget(body)
    b = column(13)
    b.setContentsMargins(6, 4, 16, 8)
    body.setLayout(b)
    for title, detail in [
        (
            L("导入一份文件", "Start with a file"),
            L(
                "可拖入 Word、Excel、文字版 PDF、TXT、Markdown、CSV 或 TSV，也可直接粘贴。每次处理一份，最大 16 MB、20 万字。图片和扫描页请先转成文字。",
                "Drop a DOCX, XLSX, text PDF, TXT, Markdown, CSV or TSV file, or paste text. Process one file at a time, up to 16 MB and 200,000 characters. Convert scanned pages to text first.",
            ),
        ),
        (
            L("写下要保护的内容", "Describe what to protect"),
            L(
                "例如“隐藏姓名、单位和电话，保留邮箱”。本机规则可识别常见类别、带标签的字段和引号内的字词。保密的项目名、内部称呼可直接填入“保护范围”。",
                "Try “Hide names and phone numbers, keep emails”. Local rules support common categories, labelled fields and quoted words. Add exact project or client names in Protection settings.",
            ),
        ),
        (
            L("检查每处替换", "Check the replacements"),
            L(
                "左侧是原文，右侧是准备发给模型的文字。选中遗漏的词，点“保护所选词”可替换全文同一写法。选中高亮内容再点“保留此处”，只取消这一次替换。上下文和数字也可能暴露身份，请逐段确认。",
                "Compare the original with the text to share. Select a missed term and click Protect selection to replace matching terms throughout. Select a highlight and choose Keep here to leave just that occurrence visible. Check for identifying details in context.",
            ),
        ),
        (
            L("把脱敏文本交给模型", "Share the protected text"),
            L(
                "只复制或导出右侧文本。可请模型保留所有带【】的代号。使用编程助手时，请把副本放入独立目录，限制助手读取原件与对照表。",
                "Copy or export the protected text. Ask the model to preserve every token in 【】. For coding tools, use an isolated workspace and restrict access to the original and the key file.",
            ),
        ),
        (
            L("还原模型回复", "Restore a reply"),
            L(
                "保留本窗口，切到“还原回复”粘贴回答。若要稍后还原，先保存加密对照表，下次用这台电脑上的同一 Windows 账户打开。改写过的代号需要自行核对。",
                "Keep this window open and paste the answer into Restore. To resume later, save the encrypted key file and open it using the same Windows account and computer. Check any changed tokens.",
            ),
        ),
        (
            L("文件与隐私", "Files and privacy"),
            L(
                "本机处理，无需登录，程序不会自动保存原文或对照表。请保管好剪贴板及导出的文件。模型服务可能留存或使用你发出的内容，脱敏无法阻止这一点。",
                "The app works locally without signing in or autosaving your text and key. Protect your clipboard and exported files. A model provider may retain or reuse whatever you share.",
            ),
        ),
    ]:
        b.addWidget(label(title, "section"))
        b.addWidget(label(detail, "normal", True))
    b.addStretch()
    actions = row()
    actions.addStretch()
    actions.addWidget(button(L("关闭", "Close"), w.accept, "primary"))
    v.addLayout(actions)
    w.exec()
    w.deleteLater()
