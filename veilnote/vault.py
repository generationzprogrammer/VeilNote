"""可选的本机对照表。使用 Windows 用户凭据保护内容，仅在用户要求时写入。"""

import ctypes
import json
import os
import tempfile
from ctypes import wintypes
from pathlib import Path

from .records import TOKEN

HEADER = b"VeilNote\x00\x01"
MAX_FILE = 8 * 1024 * 1024


class _Blob(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("data", ctypes.c_void_p)]


def _protect(payload, decrypt=False):
    crypt = ctypes.WinDLL("crypt32", use_last_error=True)
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    operation = crypt.CryptUnprotectData if decrypt else crypt.CryptProtectData
    operation.argtypes = [
        ctypes.POINTER(_Blob),
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_void_p,
        wintypes.DWORD,
        ctypes.POINTER(_Blob),
    ]
    operation.restype = wintypes.BOOL
    blob = ctypes.create_string_buffer(payload)
    source = _Blob(len(payload), ctypes.addressof(blob))
    target = _Blob()
    # 使用当前用户范围，禁用系统交互提示。
    success = operation(ctypes.byref(source), None, None, None, None, 1, ctypes.byref(target))
    ctypes.memset(blob, 0, len(payload))
    if not success:
        raise ValueError("Windows DPAPI")
    try:
        return ctypes.string_at(target.data, target.size)
    finally:
        ctypes.memset(target.data, 0, target.size)
        kernel.LocalFree.argtypes = [ctypes.c_void_p]
        kernel.LocalFree.restype = ctypes.c_void_p
        kernel.LocalFree(target.data)


def save_map(path: Path, mapping):
    if not mapping:
        raise ValueError("empty")
    payload = json.dumps(mapping, ensure_ascii=False).encode("utf8")
    data = HEADER + _protect(payload)
    if len(data) > MAX_FILE:
        raise ValueError("size")
    with tempfile.NamedTemporaryFile(delete=False, dir=path.parent) as temp:
        pending = Path(temp.name)
        try:
            temp.write(data)
            temp.flush()
            os.fsync(temp.fileno())
            temp.close()
            os.replace(pending, path)
        finally:
            temp.close()
            pending.unlink(missing_ok=True)


def load_map(path: Path):
    with path.open("rb") as file:
        data = file.read(MAX_FILE + 1)
    if len(data) > MAX_FILE or not data.startswith(HEADER):
        raise ValueError("format")
    result = json.loads(_protect(data[len(HEADER) :], decrypt=True))
    if not isinstance(result, dict) or not result or len(result) > 10000:
        raise ValueError("mapping")
    for key, value in result.items():
        if not TOKEN.fullmatch(key) or not isinstance(value, str) or not value:
            raise ValueError("entry")
    return result
