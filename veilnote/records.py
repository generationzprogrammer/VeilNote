"""管理一次文档处理中的代号分配、人工校对和回复还原。"""

import re
import secrets
from dataclasses import dataclass

from .rules import scan

LABELS = {
    "name": ("姓名", "Name"),
    "org": ("机构", "Org"),
    "phone": ("电话", "Phone"),
    "email": ("邮箱", "Email"),
    "id": ("证件", "ID"),
    "card": ("银行卡", "Card"),
    "address": ("地址", "Address"),
    "secret": ("密钥", "Secret"),
    "temperature": ("温度", "Temp"),
    "formula": ("配方", "Formula"),
    "custom": ("词条", "Term"),
}
DEFAULTS = frozenset(list(LABELS)[:8])
TOKEN = re.compile(r"【([A-Za-z\u4e00-\u9fff]{1,12})\d{2,6}_[A-F0-9]{6}】")
LOOKALIKE = re.compile(
    r"(?:【|\[)[A-Za-z\u4e00-\u9fff]{1,12}[ \t]*\d{1,6}(?:[ _-][A-Za-z0-9]{1,10})?(?:】|\])"
)


def semantic_label(text, start, kind, lang):
    """在明确的字段后使用便于理解的代号，避免把用户的原词写入代号。"""
    if kind == "custom":
        context = text[max(start - 24, 0) : start].rstrip(" :：=为是\t\"'“")
        for suffixes, zh, en in (
            (("项目", "项目名", "项目名称", "课题名称", "project", "project name"), "项目", "Project"),
            (("金额", "价格", "amount", "price"), "金额", "Amount"),
            (("编号", "编码", "代号", "sample id", "grant id"), "编号", "Code"),
        ):
            if context.lower().endswith(suffixes):
                return en if lang == "en" else zh
    return LABELS.get(kind, LABELS["custom"])[int(lang == "en")]


@dataclass(frozen=True)
class Mark:
    start: int
    end: int
    out_start: int
    out_end: int
    kind: str
    token: str


@dataclass
class Review:
    source: str
    text: str
    marks: list[Mark]
    mapping: dict[str, str]
    warnings: list[str]
    rules: list[str]


class Session:
    """代号只在当前文件内复用。调整范围时已发出的代号仍然可还原。"""

    def __init__(self):
        self.mapping = {}
        self.by_value = {}
        self.serials = {}
        self.tag = secrets.token_hex(3).upper()

    def _assign(self, original, label, source):
        known = self.by_value.get(original)
        if known and known not in source:
            return known
        while True:
            serial = self.serials.get(label, 0) + 1
            self.serials[label] = serial
            token = f"【{label}{serial:02d}_{self.tag}】"
            if token not in source and token not in self.mapping:
                break
        self.by_value[original] = token
        self.mapping[token] = original
        return token

    def build(self, text, enabled, instruction="", terms=(), skipped=(), lang="zh"):
        result = scan(text, set(enabled), instruction, tuple(terms), lang=lang)
        spans = [h for h in result.hits if (h.start, h.end) not in skipped]
        if len(spans) > 10000:
            raise ValueError(
                "匹配超过一万处，请分段处理"
                if lang == "zh"
                else "Over 10,000 matches. Split the text into sections."
            )
        source_check = {m.group() for m in TOKEN.finditer(text)}
        marks, parts, used = [], [], {}
        last = pos = 0
        for hit in spans:
            if not last <= hit.start < hit.end <= len(text):
                raise ValueError(
                    "检测范围异常，请重新检查"
                    if lang == "zh"
                    else "Invalid match range. Please review again."
                )
            original = text[hit.start : hit.end]
            label = semantic_label(text, hit.start, hit.kind, lang)
            token = self._assign(original, label, source_check)
            used[token] = original
            parts.append(text[last : hit.start])
            pos += hit.start - last
            parts.append(token)
            marks.append(Mark(hit.start, hit.end, pos, pos + len(token), hit.kind, token))
            pos += len(token)
            last = hit.end
        parts.append(text[last:])
        return Review(text, "".join(parts), marks, used, result.warnings, result.rules)


def restore(text, mapping, *, highlight=False):
    """仅替换完全一致的代号，避免跨文件误还原和递归替换。"""
    output, ranges = [], []
    start = cursor = 0
    missing = []
    for match in LOOKALIKE.finditer(text):
        token = match.group()
        if token not in mapping:
            left = cursor + match.start() - start
            missing.append((left, left + len(token)))
            continue
        original = mapping[token]
        output.append(text[start : match.start()])
        cursor += match.start() - start
        if cursor + len(original) > 500_000 or len(ranges) >= 15_000:
            raise ValueError("size")
        ranges.append((cursor, cursor + len(original)))
        output.append(original)
        cursor += len(original)
        start = match.end()
    output.append(text[start:])
    return "".join(output), ranges, missing if highlight else len(missing)
