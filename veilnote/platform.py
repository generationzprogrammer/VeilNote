"""限制外部访问，并向 Windows 请求不把复制内容写入剪贴板历史或云同步。"""

import ctypes
import os
import sys
from pathlib import Path

from PySide6.QtCore import QByteArray, QMimeData
from PySide6.QtWidgets import QApplication


def offline_only():
    def audit(event, args):
        if event in {
            "socket.__new__",
            "socket.connect",
            "socket.getaddrinfo",
            "socket.gethostbyname",
            "socket.sendto",
            "socket.bind",
            "subprocess.Popen",
            "os.system",
            "os.startfile",
        }:
            raise PermissionError("External access disabled")

    sys.addaudithook(audit)


def local_path(path):
    path = Path(path).absolute()
    if os.name != "nt":
        return path
    if str(path).startswith("\\\\") or ":" in str(path)[2:]:
        raise ValueError("local")
    resolved = path.resolve()
    for item in (path, resolved):
        if ctypes.windll.kernel32.GetDriveTypeW(item.anchor) not in (2, 3, 6):
            raise ValueError("local")
    return path


def plain_data(text):
    data = QMimeData()
    data.setText(text)
    for tag in ("CanIncludeInClipboardHistory", "CanUploadToCloudClipboard"):
        data.setData(f'application/x-qt-windows-mime;value="{tag}"', QByteArray(bytes(4)))
    data.setData(
        'application/x-qt-windows-mime;value="ExcludeClipboardContentFromMonitorProcessing"', QByteArray(b"1")
    )
    return data


def copy_plain(text):
    QApplication.clipboard().setMimeData(plain_data(text))
