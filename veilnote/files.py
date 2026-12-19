"""本地文档转纯文本。只读取需要的正文部分，不执行嵌入对象或外部链接。"""

import codecs
import csv
import io
import os
import posixpath
import re
import tempfile
from dataclasses import dataclass, field
from itertools import chain
from pathlib import Path
from zipfile import ZipFile

from defusedxml import ElementTree as XML

MAX_CHARS = 200_000
MAX_BYTES = 16 * 1024 * 1024
EXTENSIONS = (".txt", ".md", ".csv", ".tsv", ".pdf", ".docx", ".xlsx")


@dataclass
class Document:
    text: str
    warnings: list[str]
    _messages: tuple[tuple[str, str], ...] = field(default=(), repr=False, compare=False)

    def warning_texts(self, lang: str) -> list[str]:
        """导入时同时保留两种语言的提示，切换界面语言时不再读取文件。"""
        if not self._messages:
            return self.warnings.copy()
        return [en if lang == "en" else zh for zh, en in self._messages]


class _ReadError(ValueError):
    """只向界面传递固定消息，避免异常中包含文件内容。"""


def _local(path):
    # 在调用文件系统前拦截 UNC 路径，避免自动访问网络共享。
    return not str(path).startswith(("\\\\", "//"))


class _Content:
    def __init__(self, lang):
        self.lang = lang
        self.stream = io.StringIO()
        self.messages = []

    def warn(self, zh, en):
        self.messages.append((zh, en))

    def msg(self, zh, en):
        return en if self.lang == "en" else zh

    def fail(self, zh, en):
        raise _ReadError(self.msg(zh, en))

    def add(self, value, separator="\n"):
        if not value:
            return
        if self.stream.tell():
            self.stream.write(separator)
        if self.stream.tell() + len(value) > MAX_CHARS:
            self.fail(
                "文字超过 20 万字，请拆分后导入。", "Split the document into parts under 200,000 characters."
            )
        self.stream.write(value)

    def finish(self):
        text = self.stream.getvalue().replace("\r\n", "\n").replace("\r", "\n")
        if not text.strip():
            self.fail(
                "没有找到可读取的文字。请检查文件，或粘贴文字。",
                "No readable text found. Check the file or paste text.",
            )
        if re.search(r"[\x00-\x08\x0e-\x1f]", text):
            self.fail(
                "文件含有无法显示的内容，请先转为纯文本。",
                "The file contains non-text data. Convert it to plain text first.",
            )
        return Document(text, [self.msg(*pair) for pair in self.messages], tuple(self.messages))


_HEADERS = set(
    """
姓名 作者 作者姓名 联系人 负责人 患者姓名 机构 机构名称 所属单位 单位 公司 公司名称
电话 联系电话 手机 手机号 手机号码 邮箱 电子邮箱 身份证 身份证号 身份证号码 证件号
银行卡号 地址 家庭住址 基金编号 配方 温度 实验温度 密码
客户姓名 联系人姓名 姓名信息 所在单位 机构名 联系方式 电子邮件 详细地址 住址 密钥
项目名称 项目编号 样品编号 基金号 基金项目编号 项目批准号 电解液配方 配比 溶剂配比
name author contact organization company address email e-mail phone mobile password
temperature composition formula affiliation
""".split()
)
_HEADERS.update(("full name", "phone number", "home address", "project id", "grant number", "api key"))


def _field(label, value):
    if not label or not value:
        return value
    return label + (": " if label.isascii() else "：") + value


def _header(value):
    return value.strip().rstrip("：:").strip()


def _table(rows, out):
    """常见表头随每一行保留，使规则引擎能按字段定位数据。"""
    rows = (row for row in rows if any(cell.strip() for cell in row))
    first = next(rows, None)
    if first is None:
        return
    headers = [_header(c) for c in first]
    labels = [c.casefold() in _HEADERS for c in headers]
    second = next(rows, None)
    if second is None:
        if len(first) == 2 and labels[0] and not labels[1]:
            out.add(_field(headers[0], first[1]))
        else:
            out.add("\t".join(first))
        return
    # 同时兼容竖向的“姓名 | 张三”及横向的“姓名 | 电话”。
    vertical = len(first) == 2 and labels[0] and not labels[1] and _header(second[0]).casefold() in _HEADERS
    labelled = any(labels) and not vertical
    if not labelled:
        out.add(_field(headers[0], first[1]) if vertical else "\t".join(first))
    for record, row in enumerate(chain([second], rows)):
        if not labelled:
            out.add(_field(_header(row[0]), row[1]) if vertical and len(row) == 2 else "\t".join(row))
            continue
        first_value = True
        for i, value in enumerate(row):
            header = headers[i] if i < len(headers) else ""
            if value:
                separate = record > 0 and first_value and len(headers) > 1
                out.add(_field(header, value), "\n\n" if separate else "\n")
                first_value = False


def _plain(raw, suffix, out):
    if raw.startswith((codecs.BOM_UTF32_LE, codecs.BOM_UTF32_BE)):
        text = raw.decode("utf-32")
    elif raw.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        text = raw.decode("utf-16")
    else:
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeError:
            text = raw.decode("gb18030")
    if len(text) > MAX_CHARS:
        out.fail(
            "文字超过 20 万字，请拆分后导入。", "Split the document into parts under 200,000 characters."
        )
    if suffix in (".csv", ".tsv"):
        delimiter = "\t" if suffix == ".tsv" else ","
        rows = csv.reader(io.StringIO(text, newline=""), delimiter=delimiter, strict=True)
        _table(rows, out)
    else:
        out.add(text)


def _pdf(raw, out):
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(raw))
    if reader.is_encrypted:
        out.fail("请先解除 PDF 密码保护。", "Remove the PDF password before importing.")
    if len(reader.pages) > 300:
        out.fail("PDF 超过 300 页，请拆分后导入。", "Split the PDF into files of at most 300 pages.")
    blank = 0
    for page in reader.pages:
        text = (page.extract_text() or "").strip()
        if not text:
            blank += 1
        else:
            out.add(text, "\n\n")
    if not out.stream.tell():
        out.fail(
            "这份 PDF 没有可提取的文字。请先识别扫描件，再导入。",
            "This PDF has no extractable text. Run OCR before importing.",
        )
    out.warn(
        "仅读取 PDF 文字层。被遮盖的文字仍可能被读出，请核对。",
        "Only PDF text was read. Review the result for text hidden by overlays.",
    )
    if blank:
        out.warn(
            f"有 {blank} 页未读到文字。", f"No text found on {blank} {'page' if blank == 1 else 'pages'}."
        )


def _xml(archive, name):
    return XML.fromstring(archive.read(name), forbid_dtd=True)


def _tag(element):
    return element.tag.rsplit("}", 1)[-1]


def _word_text(node):
    name = _tag(node)
    if name in ("del", "moveFrom", "drawing", "object", "pict", "instrText"):
        return ""
    if name == "r" and node.find("{*}rPr/{*}vanish") is not None:
        return ""
    if name == "t":
        return node.text or ""
    if name in ("br", "cr"):
        return "\n"
    if name == "tab":
        return "\t"
    return "".join(_word_text(child) for child in node)


def _word(archive, out):
    body = _xml(archive, "word/document.xml").find("{*}body")
    if body is None:
        out.fail("找不到 Word 正文。", "The Word document has no body.")
    for node in body:
        if _tag(node) == "p":
            out.add(_word_text(node))
        elif _tag(node) == "tbl":
            rows = (
                ["\n".join(_word_text(p) for p in cell.findall("{*}p")) for cell in row.findall("{*}tc")]
                for row in node.findall("{*}tr")
            )
            _table(rows, out)
        elif _tag(node) == "sdt":
            out.add(_word_text(node))
    out.warn(
        "仅读取 Word 正文和普通表格，跳过图片、批注与页眉页脚。",
        "Only body text and simple tables were read. Images, comments, headers and footers were skipped.",
    )


def _rich_text(node):
    if node is None:
        return ""
    return "".join(t.text or "" for t in node.iter() if _tag(t) == "t")


def _sheet_rows(sheet, shared, out):
    hidden = set()
    for col in sheet.findall("{*}cols/{*}col"):
        if col.get("hidden") in ("1", "true"):
            lo, hi = int(col.get("min")), int(col.get("max"))
            if not 1 <= lo <= hi <= 16384:
                out.fail("表格的列范围不正确。", "Invalid spreadsheet column range.")
            hidden.update(range(lo, hi + 1))
    for row in sheet.findall("{*}sheetData/{*}row"):
        if row.get("hidden") in ("1", "true"):
            continue
        values = []
        for cell in row.findall("{*}c"):
            # 公式及其缓存可能包含隐藏工作表的内容，二者同时跳过。
            if cell.find("{*}f") is not None:
                continue
            ref = re.match(r"([A-Z]{1,3})[0-9]+$", cell.get("r", ""))
            column = len(values) + 1
            if ref:
                column = 0
                for char in ref[1]:
                    column = column * 26 + ord(char) - 64
            if column in hidden:
                continue
            kind = cell.get("t", "n")
            value = cell.findtext("{*}v", "")
            if kind == "inlineStr":
                value = _rich_text(cell.find("{*}is"))
            elif kind == "s":
                index = int(value)
                if not 0 <= index < len(shared):
                    out.fail("表格的文本索引不正确。", "Invalid spreadsheet text index.")
                value = shared[index]
            if not value:
                continue
            if column > 1024 or column <= len(values):
                out.fail(
                    "表格列过多或顺序异常，请先导出为 CSV。",
                    "The sheet is too wide or out of order. Export it to CSV first.",
                )
            values.extend([""] * (column - len(values) - 1))
            values.append(value)
        yield values


def _excel(archive, out):
    parts = _xml(archive, "xl/_rels/workbook.xml.rels")
    sheets = {
        r.get("Id"): r.get("Target")
        for r in parts
        if r.get("TargetMode") != "External" and r.get("Type", "").endswith("/worksheet")
    }
    shared = []
    if "xl/sharedStrings.xml" in archive.namelist():
        shared = [_rich_text(v) for v in _xml(archive, "xl/sharedStrings.xml").findall("{*}si")]
    for sheet in _xml(archive, "xl/workbook.xml").findall("{*}sheets/{*}sheet"):
        if sheet.get("state", "visible") != "visible":
            continue
        rid = next((v for k, v in sheet.attrib.items() if k.endswith("}id")), None)
        target = sheets.get(rid)
        if not target:
            continue
        name = posixpath.normpath(posixpath.join("xl", target)).lstrip("/")
        if name.startswith("xl/worksheets/"):
            _table(_sheet_rows(_xml(archive, name), shared, out), out)
    out.warn(
        "按原始值读取可见单元格，跳过公式、隐藏行列和图片。日期及编号请核对。",
        "Visible cells use stored values. Formulas, hidden cells and images were skipped. Check dates and IDs.",
    )


def _office(raw, suffix, out):
    if raw.startswith(b"\xd0\xcf\x11\xe0"):
        out.fail(
            "请先解除文件密码保护，并另存为新版 Office 文件。",
            "Remove password protection and save the file in a modern Office format.",
        )
    with ZipFile(io.BytesIO(raw)) as archive:
        members = archive.infolist()
        if len(members) > 3000 or sum(m.file_size for m in members) > 64 * 1024 * 1024:
            out.fail(
                "文档解压后过大，请拆分后导入。",
                "The expanded document is too large. Split it before importing.",
            )
        if any(m.flag_bits & 1 for m in members):
            out.fail("请先解除文件密码保护。", "Remove password protection before importing.")
        if suffix == ".docx":
            _word(archive, out)
        else:
            _excel(archive, out)


def read_document(path: Path, lang="zh") -> Document:
    path = Path(path)
    suffix = path.suffix.lower()
    out = _Content(lang)
    if suffix not in EXTENSIONS:
        out.fail(
            "请选择 TXT、MD、CSV、TSV、DOCX、XLSX 或 PDF 文件。",
            "Choose a TXT, MD, CSV, TSV, DOCX, XLSX or PDF file.",
        )
    try:
        if not _local(path) or not _local(path.resolve()) or not path.is_file():
            out.fail("请选择本机上的文件。", "Choose a file on this device.")
        with path.open("rb") as stream:
            raw = stream.read(MAX_BYTES + 1)
        if len(raw) > MAX_BYTES:
            out.fail("文件超过 16 MB，请拆分后导入。", "Split files larger than 16 MB before importing.")
        if suffix == ".pdf":
            _pdf(raw, out)
        elif suffix in (".docx", ".xlsx"):
            _office(raw, suffix, out)
        else:
            _plain(raw, suffix, out)
        return out.finish()
    except _ReadError:
        raise
    except Exception:
        out.fail(
            "无法读取文件。请检查格式或密码保护，也可以直接粘贴文字。",
            "Could not read this file. Check the format or password protection, or paste the text.",
        )


def save_text(path: Path, text: str) -> None:
    """先在目标目录写好新文件，再一次性替换，写入失败时保留原文件。"""
    path = Path(path)
    if path.suffix.lower() != ".txt" or not _local(path) or not _local(path.parent.resolve()):
        raise ValueError("请选择本机 TXT 文件 / Choose a local TXT file")
    temp = tempfile.NamedTemporaryFile(dir=path.parent, delete=False)
    pending = Path(temp.name)
    try:
        with temp:
            temp.write(text.encode("utf-8"))
            temp.flush()
            os.fsync(temp.fileno())
        os.replace(pending, path)
    finally:
        pending.unlink(missing_ok=True)
