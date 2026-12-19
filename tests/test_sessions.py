"""回归测试使用虚构数据。检查代号、加密存取和本机边界。"""

import os
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from veilnote.platform import local_path, plain_data
from veilnote.records import DEFAULTS, Session, restore
from veilnote.vault import load_map, save_map


class LocalSession(unittest.TestCase):
    def test_consistent_and_unique(self):
        doc = "姓名：江以南\n江以南已提交材料。\n电子邮箱：river@example.org"
        state = Session()
        r = state.build(doc, DEFAULTS)
        repeated = [m.token for m in r.marks if m.kind == "name"]
        self.assertEqual(len(repeated), 2)
        self.assertEqual(repeated[0], repeated[1])
        self.assertNotIn("江以南", r.text)
        self.assertEqual(restore(r.text, r.mapping)[0], doc)
        self.assertEqual(state.build(doc, DEFAULTS, lang="en").text, r.text)
        other = Session().build(doc, DEFAULTS)
        self.assertFalse(set(r.mapping) & set(other.mapping))
        self.assertEqual(restore(r.text, other.mapping)[0], r.text)

    def test_token_collision_and_exact_match(self):
        session = Session()
        original = f"【姓名01_{session.tag}】\n姓名：陈知序"
        r = session.build(original, DEFAULTS)
        self.assertNotIn(next(iter(r.mapping)), original)
        self.assertEqual(restore(r.text, r.mapping)[0], original)
        tag = next(iter(r.mapping))
        changed = tag.replace("【", "[").replace("】", "]")
        text, ranges, missing = restore(f"{tag} {changed} {tag}", r.mapping, highlight=True)
        self.assertEqual(len(ranges), 2)
        self.assertEqual(len(missing), 1)
        self.assertEqual(text[slice(*missing[0])], changed)
        self.assertIn(changed, text)

    def test_restore_does_not_expand_twice(self):
        a, b = "【姓名01_FFFFFF】", "【姓名02_FFFFFF】"
        self.assertEqual(restore(a, {a: b, b: "例子"})[0], b)
        with self.assertRaises(ValueError):
            restore(a * 10, {a: "甲" * 100000})

    def test_keep_single(self):
        s = Session()
        r = s.build("雪鹭 鹭 雪鹭", set(), terms=("雪鹭",), skipped={(0, 2)})
        self.assertTrue(r.text.startswith("雪鹭 鹭 "))
        self.assertEqual(len(r.marks), 1)
        self.assertEqual(r.mapping[r.marks[0].token], "雪鹭")

    @unittest.skipUnless(os.name == "nt", "使用 Windows 用户凭据")
    def test_protected_map(self):
        with TemporaryDirectory() as root:
            path = Path(root) / "测试.vkey"
            data = {"【姓名01_AA88BF】": "王晓如"}
            save_map(path, data)
            self.assertEqual(load_map(path), data)
            raw = path.read_bytes()
            self.assertNotIn("王晓如".encode("utf8"), raw)
            self.assertNotIn(b"AA88BF", raw)
            path.write_bytes(raw[:-12])
            with self.assertRaises(ValueError):
                load_map(path)

    @unittest.skipUnless(os.name == "nt", "Windows 路径")
    def test_path_restrictions(self):
        for path in (r"\\no-host.invalid\share\file.txt", r"C:\a.txt:stream", r"\\?\C:\a.txt"):
            with self.assertRaises(ValueError):
                local_path(path)

    def test_offline_guard(self):
        # 子进程内只尝试创建空套接字，不连接任何外部目标。
        program = (
            "from veilnote.platform import offline_only\n"
            "import socket\n"
            "offline_only()\n"
            "try: socket.socket()\n"
            "except PermissionError: raise SystemExit(0)\n"
            "raise SystemExit(1)"
        )
        subprocess.run(
            [sys.executable, "-c", program], check=True, cwd=Path(__file__).resolve().parents[1], timeout=30
        )

    def test_clipboard_hints(self):
        data = plain_data("测试")
        self.assertEqual(data.text(), "测试")
        self.assertFalse(data.hasHtml())
        self.assertTrue(any("CanIncludeInClipboardHistory" in x for x in data.formats()))
        self.assertTrue(any("CanUploadToCloudClipboard" in x for x in data.formats()))
