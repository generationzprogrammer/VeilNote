"""原生窗口的尺寸、颜色、图标和基础组件。"""

from functools import lru_cache

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

GREEN = "#096C5D"
MUTED = "#536667"
INK = "#192F32"
WHITE = "#FFFFFF"
ICONS = {
    "shield": [
        [(12, 2), (20, 5), (20, 12), (18, 17), (12, 22), (6, 17), (4, 12), (4, 5), (12, 2)],
        [(8.5, 11.5), (11, 14), (15.8, 9)],
    ],
    "file": [
        [(6, 2), (14, 2), (19, 7), (19, 22), (5, 22), (5, 2), (6, 2)],
        [(14, 2), (14, 7), (19, 7)],
        [(8, 12), (16, 12)],
        [(8, 16), (13, 16)],
    ],
    "copy": [[(5, 15), (3, 15), (3, 3), (15, 3), (15, 5)], [(8, 8), (21, 8), (21, 21), (8, 21), (8, 8)]],
    "paste": [
        [(8, 5), (5, 5), (5, 21), (19, 21), (19, 5), (16, 5)],
        [(9, 3), (15, 3), (15, 7), (9, 7), (9, 3)],
        [(9, 12), (15, 12)],
        [(9, 16), (14, 16)],
    ],
    "upload": [[(12, 16), (12, 3)], [(6, 9), (12, 3), (18, 9)], [(3, 15), (3, 21), (21, 21), (21, 15)]],
    "save": [[(12, 3), (12, 16)], [(6, 10), (12, 16), (18, 10)], [(3, 16), (3, 21), (21, 21), (21, 16)]],
    "arrow": [[(4, 12), (20, 12)], [(13, 5), (20, 12), (13, 19)]],
    "back": [[(20, 12), (4, 12)], [(11, 5), (4, 12), (11, 19)]],
    "refresh": [
        [(4, 4), (4, 10), (10, 10)],
        [(4, 10), (8, 5), (13, 4), (18, 6), (21, 11), (20, 16), (16, 20), (10, 20), (6, 17)],
    ],
    "folder": [[(3, 19), (3, 5), (10, 5), (12, 8), (21, 8), (21, 19), (3, 19)]],
    "check": [[(4, 12), (10, 18), (20, 6)]],
    "clear": [
        [(3, 6), (21, 6)],
        [(9, 6), (9, 3), (15, 3), (15, 6)],
        [(5, 6), (6, 21), (18, 21), (19, 6)],
        [(10, 10), (10, 17)],
        [(14, 10), (14, 17)],
    ],
    "settings": [[(3, 7), (7, 7)], [(13, 7), (21, 7)], [(3, 17), (12, 17)], [(18, 17), (21, 17)]],
    "help": [[(12, 16), (12, 16.6)]],
    "undo": [[(4, 11), (9, 6)], [(4, 11), (9, 16)], [(4, 11), (15, 11), (19, 13), (20, 17)]],
    "plus": [[(12, 4), (12, 20)], [(4, 12), (20, 12)]],
    "next": [[(9, 6), (15, 12), (9, 18)]],
    "prev": [[(15, 6), (9, 12), (15, 18)]],
    "example": [
        [(8, 3), (16, 3)],
        [(10, 3), (10, 9), (4, 19), (5, 21), (19, 21), (20, 19), (14, 9), (14, 3)],
        [(8, 14), (16, 14)],
    ],
}


@lru_cache(maxsize=90)
def icon(name, color=GREEN):
    pix = QPixmap(96, 96)
    pix.fill(Qt.transparent)
    painter = QPainter(pix)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.scale(4, 4)
    painter.setPen(QPen(QColor(color), 1.8, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    for path in ICONS.get(name, []):
        painter.drawPolyline([QPointF(*point) for point in path])
    if name == "settings":
        for point in [(10, 7), (15, 17)]:
            painter.drawEllipse(QPointF(*point), 3, 3)
    if name == "help":
        painter.drawEllipse(QPointF(12, 12), 9.5, 9.5)
        path = QPainterPath(QPointF(9.5, 9))
        path.cubicTo(10, 5.5, 16.4, 6.8, 14.6, 10.5)
        path.cubicTo(14.1, 11.4, 12, 11.6, 12, 13.4)
        painter.drawPath(path)
    if name == "logo":
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(GREEN))
        painter.drawRoundedRect(QRectF(0, 0, 24, 24), 6, 6)
        painter.setBrush(QColor("#CCF0E2"))
        painter.drawRoundedRect(QRectF(5, 4, 12.5, 14.5), 1.7, 1.7)
        painter.setBrush(QColor("#FFFFFF"))
        painter.drawRoundedRect(QRectF(7.5, 6.5, 11.5, 13.7), 1.8, 1.8)
        painter.setPen(QPen(QColor(GREEN), 1.85, Qt.SolidLine, Qt.RoundCap))
        painter.drawLine(QPointF(10.5, 10.5), QPointF(16, 10.5))
        painter.drawLine(QPointF(10.5, 14), QPointF(14.5, 14))
    painter.end()
    return QIcon(pix)


class Paper(QWidget):
    """用矢量绘制纸页和隐私锁，在高分屏上保持清晰。"""

    def __init__(self):
        super().__init__()
        self.setFixedSize(130, 98)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#E8F4F0"))
        p.drawEllipse(QRectF(15, 5, 99, 88))
        p.save()
        p.translate(56, 46)
        p.rotate(-13)
        p.setBrush(QColor("#B3DCD3"))
        p.drawRoundedRect(QRectF(-25, -31, 49, 64), 6, 6)
        p.restore()
        p.setPen(QPen(QColor("#529B8D"), 1.6))
        p.setBrush(QColor(WHITE))
        p.drawRoundedRect(QRectF(42, 9, 53, 68), 6, 6)
        for i, width in enumerate((24, 32, 22, 30)):
            p.setPen(QPen(QColor("#73B3A4" if i == 0 else "#C1DAD5"), 4, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(53, 23 + 10 * i, 53 + width, 23 + 10 * i)
        p.setPen(QPen(QColor(GREEN), 4))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(QRectF(78, 50, 17, 22), 8, 8)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(GREEN))
        p.drawRoundedRect(QRectF(70, 59, 33, 26), 6, 6)
        p.setBrush(QColor(WHITE))
        p.drawEllipse(QPointF(86.5, 70), 3, 3)
        p.drawRoundedRect(QRectF(85, 70, 3, 7), 1, 1)
        p.end()


def row(spacing=10):
    layout = QHBoxLayout()
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(spacing)
    return layout


def column(spacing=10):
    layout = QVBoxLayout()
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(spacing)
    return layout


def label(text, kind="normal", wrap=False):
    item = QLabel()
    item.setTextFormat(Qt.PlainText)
    item.setText(text)
    item.setObjectName(kind)
    item.setWordWrap(wrap)
    return item


def button(text, action, style="plain", glyph="", key=""):
    b = QPushButton(text)
    b.setObjectName(style)
    b.setCursor(Qt.PointingHandCursor)
    b.setAutoDefault(False)
    if glyph:
        b.setIcon(icon(glyph, WHITE if style == "primary" else GREEN))
        b.setIconSize(QSize(17, 17))
    if key:
        b.setShortcut(key)
        b.setToolTip(f"{text}  {key}")
    b.clicked.connect(action)
    return b


def card(pad=18, spacing=12):
    frame = QFrame()
    frame.setObjectName("card")
    layout = column(spacing)
    layout.setContentsMargins(pad, pad, pad, pad)
    frame.setLayout(layout)
    return frame, layout


def theme(lang):
    family = '"Microsoft YaHei", "Microsoft YaHei UI", Arial' if lang == "zh" else 'Arial, "Microsoft YaHei"'
    return """
    QWidget { color:#192F32; font-family: FONT; font-size:14px; }
    QMainWindow, QDialog, QWidget#base { background:#F3F6F5; }
    QFrame#bar { background:#FFFFFF; border-bottom:1px solid #DBE4E1; }
    QFrame#card { background:white; border:1px solid #D9E3E0; border-radius:14px; }
    QFrame#notice { background:#FFF5E3; border:1px solid #EBD5A2; border-radius:9px; }
    QLabel, QCheckBox { background:transparent; }
    QLabel#brand {font-size:19px; font-weight:700; letter-spacing:1px;}
    QLabel#name {font-family:Arial; font-size:18px; font-weight:700; color:#153E39;}
    QLabel#heading {font-size:23px;font-weight:700;}
    QLabel#section {font-size:16px;font-weight:600;}
    QLabel#empty {font-size:18px;font-weight:600;}
    QLabel#muted {font-size:13px;color:#60716E;}
    QLabel#green {font-size:13px;color:#146451;}
    QLabel#warn {font-size:13px;color:#825213;}
    QLabel#small {font-size:12px;color:#5B6D6A;}
    QPushButton {border:1px solid #C9D9D5;background:#FFFFFF;color:#22463F;border-radius:8px;padding:7px 14px;min-height:22px;}
    QPushButton:hover {background:#F0F8F5;border-color:#74AF9F;}
    QPushButton:pressed {background:#DCEFE8;}
    QPushButton:focus {border:1px solid #238D78;}
    QPushButton:disabled {color:#91A09B;background:#F3F6F5;border-color:#E3E9E7;}
    QPushButton#primary {background:#096C5D;border:1px solid #096C5D;color:white;font-weight:600;padding:9px 21px;}
    QPushButton#primary:hover {background:#05594C;}
    QPushButton#primary:pressed {background:#064C42;}
    QPushButton#primary:disabled {background:#BDD4CE;border-color:#BDD4CE;color:#FAFFFD;}
    QPushButton#link,QPushButton#nav {border:1px solid transparent;background:transparent;color:#17665A;padding:5px 10px;}
    QPushButton#nav {font-size:15px;font-weight:600;color:#536461;padding:7px 16px;}
    QPushButton#nav:checked {background:#E2F2EC;color:#075E4D;}
    QPushButton#link:hover,QPushButton#nav:hover {background:#EDF6F2;}
    QPushButton#link:disabled {color:#91A09B;}
    QPushButton#link:focus,QPushButton#nav:focus {border:1px solid #8CBCAE;}
    QLineEdit,QPlainTextEdit,QTextEdit {background:#FFF;selection-background-color:#9AD5C8;selection-color:#152F2C;
        border:1px solid #CEDBD8;border-radius:8px;font-size:15px;padding:8px;}
    QLineEdit:focus,QPlainTextEdit:focus,QTextEdit:focus {border:1px solid #18816A;}
    QPlainTextEdit#paper {border:0;padding:4px;}
    QCheckBox {spacing:8px;padding:4px 0;}
    QCheckBox::indicator {height:17px;width:17px;border:1px solid #85AAA2;border-radius:4px;background:white;}
    QCheckBox::indicator:checked {border-color:#096C5D;background:#096C5D;}
    QCheckBox::indicator:hover {border-color:#17483A;}
    QToolTip {background:white;color:#193F39;padding:6px;border:1px solid #D4E4DD;}
    QScrollBar:vertical {background:#F4F7F6;width:11px;border-radius:5px;}
    QScrollBar::handle:vertical {background:#C5D4D0;min-height:40px;border-radius:5px;}
    QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {height:0px;}
    QStatusBar {background:#EDF5F1;color:#204D43;}
    """.replace("FONT", family)
