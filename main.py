"""隐笺桌面启动入口。程序没有模型依赖，也不接收命令行传入的文件内容。"""

import sys

from PySide6.QtCore import QEventLoop, Qt, QTimer
from PySide6.QtWidgets import QApplication, QMessageBox

from veilnote import __version__
from veilnote.motion import Welcome
from veilnote.platform import offline_only
from veilnote.window import Window


def self_check(window):
    """用内置虚构数据验证打包结果，不动系统剪贴板，也不读用户文档。"""
    from pathlib import Path
    from tempfile import TemporaryDirectory
    from zipfile import ZipFile

    from pypdf import PdfWriter

    from veilnote.files import read_document, save_text
    from veilnote.vault import load_map, save_map

    window.setAttribute(Qt.WA_DontShowOnScreen, True)
    window.show()
    window.example_btn.click()
    window.run_btn.click()
    if window.worker:
        loop = QEventLoop()
        window.worker.finished.connect(loop.quit)
        QTimer.singleShot(15000, loop.quit)
        loop.exec()
    if window.worker or not window.review:
        return 2
    r = window.review
    if len(r.marks) != 7 or "林小满" in r.text or "91.6%" not in r.text:
        return 3
    window.nav_reply.click()
    window.answer.edit.setPlainText(r.text)
    window.restore_reply()
    if window.revealed.edit.toPlainText() != r.source:
        return 4
    with TemporaryDirectory() as d:
        key = Path(d) / "check.vkey"
        save_map(key, r.mapping)
        if load_map(key) != r.mapping:
            return 5
        path = Path(d) / "check.txt"
        save_text(path, r.text)
        if read_document(path).text != r.text:
            return 6
        # 在独立程序中实际装载 PDF 及 Office 解析依赖。
        pdf = PdfWriter()
        pdf.add_blank_page(width=180, height=120)
        blank = Path(d) / "empty.pdf"
        pdf.write(blank)
        try:
            read_document(blank)
            return 7
        except ValueError as exc:
            if "扫描" not in str(exc):
                return 8
        doc = Path(d) / "check.docx"
        with ZipFile(doc, "w") as archive:
            archive.writestr(
                "word/document.xml",
                '<w:document xmlns:w="urn:word"><w:body><w:p><w:r><w:t>VeilNote</w:t></w:r></w:p></w:body></w:document>',
            )
        if read_document(doc).text != "VeilNote":
            return 9
    window.close()
    return 0


def main():
    check = "--self-check" in sys.argv
    offline_only()
    app = QApplication([sys.argv[0]])
    app.setStyle("Fusion")
    app.setApplicationName("VeilNote")
    app.setApplicationVersion(__version__)
    if check:
        return self_check(Window())

    def error_notice(*_):
        # 不把用户数据、文件路径和调用堆栈写入错误报告。
        QMessageBox.warning(
            None, "VeilNote", "操作未完成。请检查当前内容后重试。\nPlease check the text and try again."
        )

    sys.excepthook = error_notice
    welcome = Welcome()
    welcome.begin()
    window = Window()
    welcome.present(window)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
