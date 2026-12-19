"""可选的本地界面动效。播放器只接触动作名和计数，不接收文档、代号或回复。"""

from io import BytesIO
from pathlib import Path
from queue import Empty, Full, Queue
from threading import Event
from zipfile import ZIP_DEFLATED, BadZipFile, ZipFile
from zlib import error as CompressionError

from PySide6.QtCore import (
    QElapsedTimer,
    QEvent,
    QPointF,
    QRectF,
    QSettings,
    QSize,
    Qt,
    QThreadPool,
    QTimer,
)
from PySide6.QtGui import QColor, QFont, QImage, QLinearGradient, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QAbstractButton, QApplication, QLabel, QWidget

from .style import GREEN, icon

ART = Path(__file__).resolve().parent / "art"
COUNT = 90
FRAME_WIDTH, FRAME_HEIGHT = 720, 440
FRAME_BYTES = FRAME_WIDTH * FRAME_HEIGHT * 4
STEP_MS = 20
CREDIT = "a product by 袁誉杭"


def picture(name: str, width: int, height: int):
    """按二倍尺寸缩放原图，保留高分屏细节。没有插画时交给调用者选用通用控件。"""
    path = ART / f"{name}.png"
    if not path.is_file():
        return None
    pix = QPixmap(str(path))
    if pix.isNull():
        return None
    pix = pix.scaled(width * 2, height * 2, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    pix.setDevicePixelRatio(2)
    label = QLabel()
    label.setAlignment(Qt.AlignCenter)
    label.setFixedSize(width, height)
    label.setPixmap(pix)
    return label


def _available(action):
    return (ART / (action + ".vframes")).is_file() or (ART / action / "000.webp").is_file()


def has_motion():
    return any(map(_available, ("protect", "restore")))


def _font(size, bold=False, family="Microsoft YaHei"):
    font = QFont(family)
    font.setPixelSize(size)
    font.setBold(bold)
    return font


def _panel(p, rect, radius, fill, tint):
    """使用轻微的边缘阴影，保持浮层与正文的视觉区分。"""
    p.setRenderHint(QPainter.Antialiasing)
    for spread, opacity in ((9, 5), (6, 7), (4, 9), (2, 11)):
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(20, 66, 57, opacity))
        p.drawRoundedRect(
            rect.adjusted(-spread, 3 - spread, spread, 3 + spread), radius + spread, radius + spread
        )
    p.setPen(QPen(QColor(tint), 1))
    p.setBrush(fill)
    p.drawRoundedRect(rect, radius, radius)


class Welcome(QWidget):
    """仅在启动期间显示署名，完成后销毁整个窗口。"""

    def __init__(self):
        super().__init__(None, Qt.SplashScreen | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setWindowTitle("隐笺 VeilNote")
        self.setWindowIcon(icon("logo"))
        self.setFixedSize(504, 372)
        self.move(self.screen().availableGeometry().center() - self.rect().center())
        art = picture("home", 340, 130)
        if art:
            art.setParent(self)
            art.move(82, 48)
        else:
            mark = QLabel(self)
            mark.setPixmap(icon("logo").pixmap(QSize(86, 86)))
            mark.setGeometry(209, 68, 86, 86)
        self.credit = QLabel(CREDIT, self)
        self.credit.setAlignment(Qt.AlignCenter)
        self.credit.setStyleSheet(
            'background:transparent; color:#617671; font-family:Arial,"Microsoft YaHei"; font-size:12px;'
        )
        self.credit.setGeometry(20, 302, 464, 26)

    def paintEvent(self, event):
        p = QPainter(self)
        bg = QLinearGradient(0, 0, 470, 330)
        bg.setColorAt(0, QColor("#E4F6EE"))
        bg.setColorAt(0.55, QColor("#FFFFFF"))
        bg.setColorAt(1, QColor("#FFFAEF"))
        _panel(p, QRectF(12, 10, 480, 346), 25, bg, "#CFE3DA")
        p.setFont(_font(28, True))
        p.setPen(QColor("#163933"))
        p.drawText(QRectF(0, 189, self.width(), 44), Qt.AlignCenter, "隐笺  VeilNote")
        p.setFont(_font(15))
        p.setPen(QColor("#49645D"))
        p.drawText(QRectF(0, 237, self.width(), 30), Qt.AlignCenter, "文档脱敏与回复还原")
        p.end()

    def present(self, window):
        """从首次绘制计时，让应用初始化与启动画面重叠，不额外阻塞事件循环。"""

        def finish():
            window.show()
            self.close()
            self.deleteLater()

        QTimer.singleShot(max(0, 1400 - self.started.elapsed()), finish)

    def begin(self):
        self.show()
        QApplication.processEvents()
        self.started = QElapsedTimer()
        self.started.start()


class MotionButton(QAbstractButton):
    """保留按钮的键盘、悬浮提示和读屏行为。"""

    def __init__(self, owner):
        super().__init__()
        self.setCheckable(True)
        self.setChecked(owner.motion.enabled)
        self.setText(owner.localize("动效", "Motion"))
        hint = owner.localize("播放脱敏和还原动画", "Play protection and restore animations")
        self.setAccessibleName(hint)
        self.setToolTip(hint)
        self.setFixedSize(78 if owner.lang == "zh" else 90, 34)
        self.setCursor(Qt.PointingHandCursor)
        self.toggled.connect(owner.motion.enable)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        if self.hasFocus() or self.underMouse():
            p.setBrush(QColor("#EFF8F4"))
            p.setPen(QColor("#96CDBB") if self.hasFocus() else Qt.NoPen)
            p.drawRoundedRect(QRectF(1, 1, self.width() - 2, 32), 8, 8)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(GREEN if self.isChecked() else "#869B94"))
        p.drawRoundedRect(QRectF(6, 9, 29, 16), 8, 8)
        p.setBrush(Qt.white)
        p.drawEllipse(QPointF(27 if self.isChecked() else 14, 17), 6, 6)
        p.setPen(QColor("#31594E"))
        p.drawText(QRectF(41, 0, self.width() - 42, 34), Qt.AlignLeft | Qt.AlignVCenter, self.text())
        p.end()


class _Stream:
    """后台解码并按需缓冲少量帧，避免一次性载入整个序列。"""

    def __init__(self, action):
        self.folder = ART / action
        self.package = ART / (action + ".vframes")
        self.frames = Queue(maxsize=16)
        self.cancelled = Event()

    def decode(self):
        try:
            for image in self._sources():
                if self.cancelled.is_set():
                    return
                if image.isNull() or image.width() > 1440 or image.height() > 880:
                    self.cancelled.set()
                    return
                self.frames.put(image, timeout=0.6)
        except (OSError, KeyError, BadZipFile, CompressionError, ValueError, RuntimeError, Full):
            self.cancelled.set()

    def _sources(self):
        """在后台一次读入压缩帧。跳过不完整的包，不将其内容解压到磁盘。"""
        if self.package.is_file():
            if self.package.stat().st_size > 128 * 1024 * 1024:
                raise ValueError("资源过大")
            with ZipFile(BytesIO(self.package.read_bytes())) as archive:
                if len(archive.infolist()) != COUNT:
                    raise ValueError("帧数异常")
                for index in range(COUNT):
                    entry = archive.getinfo(f"{index:03d}.argb")
                    if entry.compress_type != ZIP_DEFLATED or entry.file_size != FRAME_BYTES:
                        raise ValueError("帧格式异常")
                    pixels = archive.read(entry)
                    if len(pixels) != FRAME_BYTES:
                        raise ValueError("帧长度异常")
                    yield QImage(
                        pixels, FRAME_WIDTH, FRAME_HEIGHT, FRAME_WIDTH * 4, QImage.Format_ARGB32_Premultiplied
                    ).copy()
            return
        for index in range(COUNT):
            frame = QImage(str(self.folder / f"{index:03d}.webp"))
            yield frame.convertToFormat(QImage.Format_ARGB32_Premultiplied)


class Motion(QWidget):
    """非模态播放器。根据实际经过的时间挑选画面，慢帧不会延长动画。"""

    def __init__(self, owner):
        super().__init__(owner)
        self.hide()
        self.setFixedSize(404, 302)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.NoFocus)
        self.available = has_motion()
        self.enabled = (
            bool(QSettings("VeilNote", "VeilNote").value("motion/enabled", True, type=bool))
            if self.available
            else False
        )
        self._timer = QTimer(self)
        self._timer.setTimerType(Qt.PreciseTimer)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._step)
        self._clock = QElapsedTimer()
        self._stream = None
        self._image = None
        self._index = -1
        self._caption = ""

    def enable(self, enabled):
        self.enabled = enabled
        # 仅保存用户明确切换的布尔偏好，不存储文档路径、内容或历史。
        QSettings("VeilNote", "VeilNote").setValue("motion/enabled", enabled)
        if not enabled:
            self.stop()

    def play(self, action, count):
        self.stop()
        if not self.enabled or not self.available or not count or action not in ("protect", "restore"):
            return
        if not _available(action):
            return
        L = self.parentWidget().localize
        self._caption = (
            L(f"已替换 {count} 处", f"{count} replacements")
            if action == "protect"
            else L(f"已还原 {count} 处", f"{count} restored")
        )
        self._skip = L("点击跳过", "Click to skip")
        self.setAccessibleName(self._caption)
        self._stream = _Stream(action)
        self._index = -1
        self._clock.start()
        QApplication.instance().installEventFilter(self)
        QThreadPool.globalInstance().start(self._stream.decode)
        self._timer.start(8)

    def stop(self):
        if self._stream is None:
            return
        self._timer.stop()
        self._stream.cancelled.set()
        self._stream = None
        self._image = None
        self.hide()
        QApplication.instance().removeEventFilter(self)

    def _step(self):
        if not self._stream:
            return
        elapsed = self._clock.elapsed()
        if self._stream.cancelled.is_set() or elapsed >= COUNT * STEP_MS:
            self.stop()
            return
        frames = self._stream.frames
        # 预读几帧后再显示，首次解码延迟不计入播放时长。
        if self._index < 0:
            if frames.qsize() < 10:
                if elapsed > 600:
                    self.stop()
                else:
                    self._timer.start(8)
                return
            self._clock.restart()
            elapsed = 0
        target = elapsed // STEP_MS
        while self._index < target:
            try:
                self._image = frames.get_nowait()
                self._index += 1
            except Empty:
                break
        if not self.isVisible():
            self._place()
            self.show()
            self.raise_()
        self.update()
        self._timer.start(max(1, (target + 1) * STEP_MS - self._clock.elapsed()))

    def _place(self):
        parent = self.parentWidget()
        self.move((parent.width() - self.width()) // 2, max(72, (parent.height() - self.height()) // 2))

    def eventFilter(self, watched, event):
        kind = event.type()
        owner = self.parentWidget()
        if watched is owner:
            if kind == QEvent.Resize:
                self._place()
            elif kind in (QEvent.Hide, QEvent.WindowDeactivate):
                self.stop()
        if kind in (QEvent.MouseButtonPress, QEvent.KeyPress, QEvent.Wheel):
            if isinstance(watched, QWidget) and (watched is owner or owner.isAncestorOf(watched)):
                self.stop()
                return watched is self or (kind == QEvent.KeyPress and event.key() == Qt.Key_Escape)
        return False

    def paintEvent(self, event):
        if self._image is None:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        age = self._clock.elapsed()
        fade = min(1, age / 90, (COUNT * STEP_MS - age) / 140)
        p.setOpacity(max(0, fade))
        _panel(p, QRectF(12, 10, 380, 274), 21, QColor("#FFFFFC"), "#C8DDD6")
        p.drawImage(QRectF(22, 14, 360, 220), self._image)
        p.setPen(QColor("#D5E7DD"))
        p.drawLine(35, 235, 369, 235)
        p.setFont(_font(15, True, "Arial" if self.parentWidget().lang == "en" else "Microsoft YaHei"))
        p.setPen(QColor(GREEN))
        p.drawText(QRectF(34, 236, 220, 46), Qt.AlignLeft | Qt.AlignVCenter, self._caption)
        p.setFont(_font(12, False, "Arial" if self.parentWidget().lang == "en" else "Microsoft YaHei"))
        p.setPen(QColor("#5F7771"))
        p.drawText(QRectF(260, 236, 110, 46), Qt.AlignRight | Qt.AlignVCenter, self._skip)
        p.end()
