"""仅用临时生成的纯色小图，验证启动、播放和没有附加美术时的行为。"""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from zipfile import ZIP_DEFLATED, ZipFile

from PySide6.QtCore import QEventLoop, Qt, QTimer
from PySide6.QtGui import QColor, QImage
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel

from veilnote import motion
from veilnote.window import Window


class MotionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setStyle("Fusion")

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.art = Path(folder.name)
        assets = patch.object(motion, "ART", self.art)
        assets.start()
        self.addCleanup(assets.stop)
        preferences = patch.object(motion, "QSettings")
        self.settings = preferences.start().return_value
        self.settings.value.return_value = True
        self.addCleanup(preferences.stop)

    def window(self):
        w = Window()
        w.setAttribute(Qt.WA_DontShowOnScreen, True)
        self.addCleanup(w.deleteLater)
        self.addCleanup(w.close)
        w.show()
        self.app.processEvents()
        return w

    def wait_for(self, condition):
        if condition():
            return
        # 使用与桌面程序相同的事件循环，避免连续调用 qWait 挤占后台解码线程。
        loop = QEventLoop()
        poll = QTimer(loop)
        poll.timeout.connect(lambda: loop.quit() if condition() else None)
        poll.start(10)
        deadline = QTimer(loop)
        deadline.setSingleShot(True)
        deadline.timeout.connect(loop.quit)
        deadline.start(5000)
        loop.exec()
        poll.stop()
        deadline.stop()
        self.assertTrue(condition())

    def fixture(self, action="protect", size=90):
        folder = self.art / action
        folder.mkdir()
        image = QImage(48, 28, QImage.Format_ARGB32)
        image.fill(QColor("#097B73"))
        if not image.save(str(folder / "000.webp"), "WEBP"):
            self.skipTest("本机缺少 WebP 编码器")
        data = (folder / "000.webp").read_bytes()
        for i in range(1, size):
            (folder / f"{i:03d}.webp").write_bytes(data)

    def test_credit_only_on_splash(self):
        splash = motion.Welcome()
        splash.setAttribute(Qt.WA_DontShowOnScreen, True)
        splash.begin()
        self.assertEqual(splash.credit.text(), "a product by 袁誉杭")
        w = self.window()
        splash.present(w)
        self.assertFalse(any(motion.CREDIT in x.text() for x in w.findChildren(QLabel)))
        self.wait_for(lambda: not any(isinstance(x, motion.Welcome) for x in self.app.topLevelWidgets()))
        self.assertTrue(w.isVisible())

    def test_without_art(self):
        w = self.window()
        self.assertFalse(w.motion.available)
        self.assertFalse(w.findChildren(motion.MotionButton))
        w.example_btn.click()
        w.run_btn.click()
        self.wait_for(lambda: w.worker is None)
        self.assertFalse(w.motion.isVisible())
        self.assertIsNone(w.motion._stream)
        self.assertEqual(len(w.review.marks), 7)
        self.settings.setValue.assert_not_called()

    def test_triggers_do_not_repeat_on_edits(self):
        w = self.window()
        with patch.object(w.motion, "play") as play:
            w.example_btn.click()
            w.run_btn.click()
            self.wait_for(lambda: w.worker is None)
            play.assert_called_once_with("protect", 7)
            w.following.click()
            w.keep_btn.click()
            self.wait_for(lambda: w.worker is None)
            self.assertEqual(play.call_count, 1)
            w.nav_reply.click()
            w.answer.edit.setPlainText(w.review.text)
            w.restore_reply()
            play.assert_called_with("restore", 6)
            w.answer.edit.insertPlainText("修改")
            w.restore_reply()
            w.toggle_language()
            w.nav_main.click()
            self.assertEqual(w.stack.currentIndex(), 1)
            w.nav_reply.click()
            self.assertEqual(play.call_count, 2)
            w.answer.edit.clear()
            w.answer.edit.setPlainText(w.review.text)
            w.restore_reply()
            self.assertEqual(play.call_count, 3)

    def test_click_to_skip_and_disable(self):
        self.fixture()
        w = self.window()
        w.motion.play("protect", 3)
        self.wait_for(w.motion.isVisible)
        QTest.mouseClick(w.motion, Qt.LeftButton)
        self.assertFalse(w.motion.isVisible())
        self.assertIsNone(w.motion._stream)
        w.findChild(motion.MotionButton).click()
        self.settings.setValue.assert_called_once_with("motion/enabled", False)
        w.motion.play("protect", 1)
        self.assertIsNone(w.motion._stream)

    def test_normal_playback_and_cleanup(self):
        self.fixture("restore")
        w = self.window()
        w.motion.play("restore", 4)
        self.wait_for(lambda: w.motion._index > 2 and w.motion.isVisible())
        self.assertEqual(w.motion.accessibleName(), "已还原 4 处")
        self.wait_for(lambda: w.motion._stream is None)
        self.assertFalse(w.motion.isVisible())
        self.assertIsNone(w.motion._image)

    def test_missing_frames_do_not_block(self):
        self.fixture(size=2)
        w = self.window()
        w.motion.play("protect", 2)
        self.wait_for(lambda: w.motion._stream is None)
        self.assertTrue(w.centralWidget().isEnabled())
        self.assertFalse(w.motion.isVisible())

    def test_packed_stream_and_corrupt_file(self):
        frame = bytes([12, 12, 12, 255]) * (motion.FRAME_WIDTH * motion.FRAME_HEIGHT)
        package = self.art / "restore.vframes"
        with ZipFile(package, "w", compression=ZIP_DEFLATED, compresslevel=1) as archive:
            for index in range(motion.COUNT):
                archive.writestr(f"{index:03d}.argb", frame)
        w = self.window()
        w.motion.play("restore", 4)
        self.wait_for(lambda: w.motion._index >= 4)
        self.assertTrue(w.motion.isVisible())
        w.motion.stop()
        package.write_bytes(b"broken")
        w.motion.play("restore", 4)
        self.wait_for(lambda: w.motion._stream is None)
        self.assertFalse(w.motion.isVisible())
        self.assertTrue(w.centralWidget().isEnabled())
