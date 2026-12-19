"""只在临时目录生成合成示例，检查文件提取范围与安全写入。"""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zipfile import ZipFile

from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from veilnote.files import MAX_CHARS, Document, read_document, save_text


class FileIOTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def write(self, name, content):
        path = self.root / name
        path.write_bytes(content)
        return path

    def test_text_encodings_and_limits(self):
        expected = "姓名：王小明\n项目完成"
        for enc in ("utf-8", "utf-8-sig", "utf-16", "utf-32", "gb18030"):
            with self.subTest(encoding=enc):
                path = self.write("测试.MD", expected.replace("\n", "\r\n").encode(enc))
                self.assertEqual(read_document(path).text, expected)
        with self.assertRaisesRegex(ValueError, "20 万字"):
            read_document(self.write("long.txt", b"x" * (MAX_CHARS + 1)))
        for name, value in [
            ("x.doc", b"binary"),
            ("x.docx", b"invalid"),
            ("x.xlsx", b"invalid"),
            ("x.txt", b"\0\0"),
            ("x.txt", b"   "),
        ]:
            with self.assertRaises(ValueError):
                read_document(self.write(name, value), "en")
        with self.assertRaisesRegex(ValueError, "device"):
            read_document(Path("//example.invalid/share/private.txt"), "en")

    def test_csv_headers_and_unicode(self):
        path = self.write(
            "人名.csv", '姓名,电话,备注\n张三,13800001111,"含,逗号"\n李四,13900001111,无'.encode()
        )
        self.assertEqual(
            read_document(path).text,
            "姓名：张三\n电话：13800001111\n备注：含,逗号\n\n姓名：李四\n电话：13900001111\n备注：无",
        )
        vertical = "姓名\t张三\n电话\t13800001111"
        self.assertEqual(
            read_document(self.write("vertical.tsv", vertical.encode())).text, "姓名：张三\n电话：13800001111"
        )
        single = self.write("single.csv", "姓名\n张三\n李四".encode())
        self.assertEqual(read_document(single).text, "姓名：张三\n姓名：李四")
        plain = self.write("plain.csv", b"x,y\n3,7")
        self.assertEqual(read_document(plain).text, "x\ty\n3\t7")
        self.assertEqual(read_document(plain).warning_texts("en"), [])

    def test_warning_switch_without_file_access(self):
        path = self.root / "切换.docx"
        with ZipFile(path, "w") as z:
            z.writestr("word/document.xml", "<document><body><p><t>正文</t></p></body></document>")
        doc = read_document(path, "en")
        path.unlink()
        self.assertIn("Word", doc.warning_texts("zh")[0])
        self.assertIn("页眉", doc.warning_texts("zh")[0])
        self.assertIn("body text", doc.warning_texts("en")[0])
        self.assertEqual(doc.warning_texts("en"), doc.warnings)
        self.assertEqual(Document("内容", ["原提示"]).warning_texts("zh"), ["原提示"])

    def test_docx_body_without_hidden_or_metadata(self):
        body = """<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
            <w:body><w:p><w:r><w:t>王</w:t></w:r><w:r><w:t>小明</w:t></w:r>
            <w:r><w:rPr><w:vanish/></w:rPr><w:t>隐藏</w:t></w:r>
            <w:del><w:r><w:delText>修订删除</w:delText></w:r></w:del>
            <w:hyperlink><w:r><w:t>可见</w:t></w:r></w:hyperlink></w:p>
            <w:tbl><w:tr>
              <w:tc><w:p><w:r><w:t>姓名</w:t></w:r></w:p></w:tc>
              <w:tc><w:p><w:r><w:t>李某</w:t></w:r></w:p></w:tc>
            </w:tr></w:tbl></w:body></w:document>"""
        path = self.root / "sample.docx"
        with ZipFile(path, "w") as z:
            z.writestr("word/document.xml", body)
            z.writestr("word/header1.xml", "页眉信息")
            z.writestr("docProps/core.xml", "作者信息")
        result = read_document(path)
        self.assertEqual(result.text, "王小明可见\n姓名：李某")
        self.assertTrue(result.warnings)
        with ZipFile(path, "w") as z:
            z.writestr("word/document.xml", '<!DOCTYPE x [<!ENTITY test "Do not read">]><x>&test;</x>')
        with self.assertRaisesRegex(ValueError, "Could not read"):
            read_document(path, "en")

    def test_xlsx_skip_hidden_values_and_formulas(self):
        path = self.root / "sheet.xlsx"
        with ZipFile(path, "w") as z:
            z.writestr(
                "xl/workbook.xml",
                """<workbook xmlns:r="rel"><sheets>
                <sheet r:id="r1"/><sheet r:id="r2" state="hidden"/>
                <sheet r:id="r3"/></sheets></workbook>""",
            )
            z.writestr(
                "xl/_rels/workbook.xml.rels",
                """<Relationships>
                <Relationship Id="r1" Type="office/worksheet" Target="/xl/worksheets/a.xml"/>
                <Relationship Id="r2" Type="office/worksheet" Target="worksheets/b.xml"/>
                <Relationship Id="r3" Type="office/worksheet" TargetMode="External" Target="https://example.invalid/external"/>
                </Relationships>""",
            )
            z.writestr("xl/sharedStrings.xml", "<sst><si><t>姓名</t></si><si><t>王小明</t></si></sst>")
            z.writestr(
                "xl/worksheets/a.xml",
                """<worksheet><cols>
                <col hidden="1" min="2" max="2"/></cols><sheetData>
                <row><c r="A1" t="s"><v>0</v></c><c r="C1" t="inlineStr"><is><t>电话</t></is></c></row>
                <row hidden="1"><c r="A2"><v>不可见</v></c></row>
                <row><c r="A3" t="s"><v>1</v></c><c r="B3"><v>隐藏</v></c>
                <c r="C3"><v>13800001111</v></c><c r="D3"><f>TEST()</f><v>缓存</v></c></row>
                </sheetData></worksheet>""",
            )
            z.writestr("xl/worksheets/b.xml", "不应读取")
        with patch("socket.create_connection", side_effect=AssertionError):
            doc = read_document(path)
            self.assertEqual(doc.text, "姓名：王小明\n电话：13800001111")
            self.assertIn("Formulas", doc.warning_texts("en")[0])
            self.assertEqual(doc.warnings, doc.warning_texts("zh"))

    def test_pdf_text_scan_password(self):
        path = self.root / "example.pdf"
        pdf = PdfWriter()
        first = pdf.add_blank_page(width=300, height=200)
        pdf.write(path)
        with self.assertRaisesRegex(ValueError, "扫描"):
            read_document(path)
        # 使用内置字体构建可选择文本，测试后端无须安装 Office。
        font = DictionaryObject(
            {
                NameObject("/Type"): NameObject("/Font"),
                NameObject("/Subtype"): NameObject("/Type1"),
                NameObject("/BaseFont"): NameObject("/Helvetica"),
            }
        )
        first[NameObject("/Resources")] = DictionaryObject(
            {NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})}
        )
        stream = DecodedStreamObject()
        stream.set_data(b"BT /F1 12 Tf 10 10 Td (Sample Text) Tj ET")
        first[NameObject("/Contents")] = pdf._add_object(stream)
        pdf.add_blank_page(width=300, height=200)
        pdf.write(path)
        result = read_document(path)
        self.assertEqual(result.text, "Sample Text")
        self.assertTrue(any("1 页" in w for w in result.warnings))
        self.assertEqual(len(result.warning_texts("en")), 2)
        self.assertIn("1 page.", result.warning_texts("en")[1])
        self.assertEqual(result.warning_texts("zh"), result.warnings)
        pdf.encrypt("example")
        pdf.write(path)
        with self.assertRaisesRegex(ValueError, "password"):
            read_document(path, "en")

    def test_atomic_utf8_output(self):
        path = self.root / "导出.txt"
        save_text(path, "测试\n文字")
        self.assertEqual(path.read_bytes(), "测试\n文字".encode())
        with patch("veilnote.files.os.replace", side_effect=PermissionError):
            with self.assertRaises(PermissionError):
                save_text(path, "另一个版本")
        self.assertEqual(list(self.root.iterdir()), [path])
        self.assertEqual(path.read_text("utf8"), "测试\n文字")
        with self.assertRaises(ValueError):
            save_text(path.with_suffix(".html"), "测试")
