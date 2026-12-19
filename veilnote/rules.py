"""本机识别常见隐私字段和保护指令。所有位置均为原文的字符下标。"""

from __future__ import annotations

import re
from dataclasses import dataclass, field


@dataclass(frozen=True, slots=True)
class Hit:
    start: int
    end: int
    kind: str


@dataclass(slots=True)
class Result:
    hits: list[Hit]
    warnings: list[str]
    rules: list[str]


@dataclass
class _Plan:
    enabled: set[str]
    phrases: set[str]
    keep_phrases: set[str] = field(default_factory=set)
    manual: set[str] = field(default_factory=set)
    fields: set[str] = field(default_factory=set)
    keep_fields: set[str] = field(default_factory=set)
    reference_names: bool = False
    exclusive: bool = False
    warnings: list[str] = field(default_factory=list)
    rules: list[str] = field(default_factory=list)


# 每类的前两个名称用于中英文界面。其余为用户可能输入的同义词。
_WORDS = {
    "name": (
        "姓名",
        "names",
        "名字",
        "人名",
        "作者姓名",
        "作者信息",
        "作者",
        "联系人",
        "联系人姓名",
        "个人姓名",
        "真实姓名",
        "收件人",
        "姓名信息",
        "客户姓名",
        "姓名列",
        "name",
        "author",
        "author names",
        "authors",
        "contact names",
        "full names",
    ),
    "org": (
        "机构",
        "organizations",
        "单位",
        "单位名称",
        "所属单位",
        "所在单位",
        "公司",
        "公司名",
        "公司名称",
        "机构名称",
        "企业名称",
        "组织",
        "组织机构",
        "实验室",
        "学校",
        "学校名称",
        "院校",
        "所属机构",
        "机构名",
        "organization",
        "organisation",
        "organisations",
        "companies",
        "company",
        "company names",
        "affiliations",
        "institutions",
    ),
    "phone": (
        "电话",
        "phone numbers",
        "手机号",
        "电话号码",
        "手机",
        "手机号码",
        "联系电话",
        "座机",
        "联系方式",
        "电话号",
        "联系号码",
        "phone",
        "phones",
        "phone number",
        "mobile",
        "mobile numbers",
        "telephone",
    ),
    "email": (
        "邮箱",
        "emails",
        "电子邮件",
        "邮件地址",
        "邮件",
        "邮箱地址",
        "电子邮箱",
        "电子邮件地址",
        "email",
        "e-mail",
        "e-mails",
        "email addresses",
    ),
    "id": (
        "证件号",
        "ID numbers",
        "身份证号码",
        "身份证",
        "身份证号",
        "证件号码",
        "身份证件",
        "证件",
        "护照",
        "护照号",
        "护照号码",
        "id",
        "ids",
        "id number",
        "passport numbers",
        "passports",
    ),
    "card": (
        "银行卡号",
        "bank cards",
        "银行卡",
        "银行账户",
        "信用卡",
        "卡号",
        "银行账号",
        "信用卡号",
        "银行账户信息",
        "card numbers",
        "bank accounts",
        "credit cards",
    ),
    "address": (
        "地址",
        "addresses",
        "住址",
        "家庭住址",
        "家庭地址",
        "通讯地址",
        "通信地址",
        "详细地址",
        "联系地址",
        "收货地址",
        "邮寄地址",
        "address",
        "home addresses",
    ),
    "secret": (
        "密码与密钥",
        "passwords and keys",
        "密码",
        "口令",
        "密钥",
        "秘钥",
        "登录密码",
        "令牌",
        "api 密钥",
        "api密钥",
        "api key",
        "api keys",
        "key",
        "keys",
        "tokens",
        "password",
        "passwords",
        "secrets",
    ),
    "temperature": (
        "温度",
        "temperature",
        "实验温度",
        "反应温度",
        "测试温度",
        "合成温度",
        "工作温度",
        "温度数据",
        "temperatures",
        "experimental temperature",
        "reaction temperature",
    ),
    "formula": (
        "配方",
        "formulas",
        "电解液",
        "具体配方",
        "电解液配方",
        "电解液组成",
        "电解液的具体配方",
        "电解液具体配方",
        "电解液的配方",
        "化学配方",
        "溶剂配比",
        "配比",
        "配方信息",
        "formula",
        "composition",
        "formulations",
        "electrolyte formulation",
        "electrolyte composition",
    ),
}
_ALIASES = {word.lower(): kind for kind, words in _WORDS.items() for word in words}
_FIELD_GROUPS = (
    ("项目名称", "项目名", "项目", "课题名称", "课题名", "project name", "project"),
    (
        "基金编号",
        "基金号",
        "基金项目编号",
        "基金项目号",
        "项目批准号",
        "资助编号",
        "批准号",
        "grant number",
        "grant id",
        "grant no.",
        "grant numbers",
    ),
    ("项目编号", "项目号", "项目编码", "project id", "project number"),
    ("样品编号", "样品号", "sample id", "sample number"),
    ("电池性能数据", "电池性能", "性能数据", "battery performance", "battery performance data"),
    ("容量保持率", "capacity retention"),
    ("循环寿命", "cycle life"),
    ("比容量", "specific capacity"),
    ("电导率", "conductivity"),
)
_FIELD_ALIASES = {w: group for group in _FIELD_GROUPS for w in group}
_QUOTES = re.compile(
    r'“([^”\n]+)”|「([^」\n]+)」|‘([^’\n]+)’|"([^"\n]+)"|(?<![a-zA-Z])\x27([^\x27\n]+)\x27(?![a-zA-Z])|《([^》\n]+)》'
)
_KEEP = r"(?:不需要隐藏|不必隐藏|不(?:要|用|须|必)?(?:脱敏|保护|隐藏|遮盖|替换|处理)|无需(?:隐藏|保护|处理|脱敏)|保留|保持(?!率)|排除|不要改动|显示|keep\b|retain\b|preserve\b|leave\b|exclude\b|do not (?:hide|mask|redact)\b)"
_HIDE = (
    r"(?:(?:不要|不必|不用|不想|不得|不可|不能|不应|无需|禁止|别|勿|不) *(?:显示|展示|保留|公开|透露|暴露|泄露|泄漏)"
    r"|(?:do not|don['’]t|never) +(?:show|display|reveal|keep|share|disclose)\b"
    r"|(?:隐藏|保护|遮住|遮蔽|遮盖|屏蔽|替换|去掉|删除|抹去|脱敏|打码|掩盖|匿名化|隐去|移除|隐匿|盖住)(?:起来|掉)?"
    r"|mask\b|hide\b|protect\b|remove\b|redact\b|replace\b|anonymize\b)"
)
_ACTION = re.compile(rf"(?P<keep>{_KEEP})|(?P<hide>{_HIDE})", re.I)
_CLAUSES = re.compile(r"[,，；;。\n]+|但是|但|\bbut\b", re.I)
_JOIN = re.compile(r"[、/]+|以及|并且|和|与|及|\b(?:and|also)\b", re.I)
_REF = re.compile(
    r"参考文献(?:部分|列表|章节)?(?:中|里|里的|中的|内)?的?|(?:in|from) (?:the )?(?:references|bibliography)",
    re.I,
)


def _items(text):
    """同一组并列项目可以共享动词。逗号后的新分句不沿用前一项的保留要求。"""
    for clause in _CLAUSES.split(text):
        actions = list(_ACTION.finditer(clause))
        # “姓名和电话不要隐藏”中，最后的“不隐藏”也修饰前面的“姓名”。
        keep = len(actions) == 1 and bool(actions[0]["keep"]) and not clause[actions[0].end() :].strip(" .!")
        for part in _JOIN.split(clause):
            piece = part.strip(" \t\r:：.!！")
            if not piece:
                continue
            verbs = list(_ACTION.finditer(piece))
            if len(verbs) > 1:
                keep = False
                yield piece, None
                continue
            if verbs:
                keep = bool(verbs[0]["keep"])
            yield piece, keep


def _instruction(plan: _Plan, text: str, zh: bool) -> None:
    """只执行已识别的意图。未能解析的限定词不会自动放宽保护。"""
    quotes = []

    def quote(match):
        quotes.append(next(value for value in match.groups() if value is not None))
        return f"\x1e{len(quotes) - 1}\x1f"

    def original(piece):
        return re.sub(r"\x1e(\d+)\x1f", lambda m: "“" + quotes[int(m[1])] + "”", piece)

    def warn(piece):
        prefix = "请手动核对，未识别要求：" if zh else "Please review. Unrecognized instruction: "
        if len(plan.warnings) < 6:
            plan.warnings.append(prefix + original(piece)[:80])

    def describe(label, keep):
        verb = ("保留" if keep else "保护") if zh else ("Keep " if keep else "Protect ")
        plan.rules.append(verb + label)

    if not text.strip():
        return
    if len(text) > 4000:
        plan.warnings.append(
            "要求过长，请分成较短的指令" if zh else "The instruction is too long. Please shorten it."
        )
        return
    # 引号占位符仅由解析器生成，忽略粘贴文本中意外夹带的控制字符。
    text = text.replace("\x1e", " ").replace("\x1f", " ")
    only = re.match(
        rf"^\s*(?:请|请帮我|帮我|please +)?(?:只需|只|仅需|仅|仅仅|only +)(?={_HIDE})", text, re.I
    )
    if only:
        plan.exclusive = True
        text = text[only.end() :]
        plan.enabled.clear()
    # 引号内的标点和连接词属于原词，不能按指令分隔符拆开。
    for piece, keep in _items(_QUOTES.sub(quote, text)):
        if keep is None:
            warn(piece)
            continue
        label = _ACTION.sub("", piece).strip(" \t:：")
        label = re.sub(
            r"^(?:(?:请|麻烦|帮我|将|把|我的|这份|文件中|文本中|文档中|文中|文档里|所有|全部|以下|这些|其中|包括|对|的|也|同时|并|please\b|all\b|the\b|my\b) *)+",
            "",
            label,
            flags=re.I,
        )
        label = re.sub(r"(?:进行|不变|原样|即可|吧|都要|需要|要|都| unchanged)$", "", label).strip(" \t:：")
        if not label and _ACTION.search(piece):
            continue
        had_ref = bool(_REF.search(label))
        label = _REF.sub("", label).strip(" \t")
        kind = _ALIASES.get(label.lower())
        if had_ref:
            if kind == "name" and keep:
                plan.reference_names = True
                describe("参考文献作者" if zh else "authors in references", True)
            else:
                warn(piece)
            continue
        quoted = re.fullmatch(
            r"(?:字段|列|词语|关键词|词|field |column )?\x1e(\d+)\x1f(?:这(?:一)?列|字段|列|这个词)?",
            label,
            re.I,
        )
        if quoted:
            value = quotes[int(quoted[1])].strip()
            if not value:
                warn(piece)
                continue
            if "字段" in label or "列" in label or label.lower().startswith(("field ", "column ")):
                (plan.keep_fields if keep else plan.fields).add(value.lower())
            else:
                (plan.keep_phrases if keep else plan.phrases).add(value)
            describe("“" + value + "”", keep)
        elif kind:
            kinds = [kind, "email"] if label == "联系方式" else [kind]
            for item in kinds:
                if keep:
                    plan.enabled.discard(item)
                else:
                    plan.enabled.add(item)
                describe(_WORDS[item][0 if zh else 1], keep)
        elif label.lower() in _FIELD_ALIASES or re.fullmatch(
            r"[\u3400-\u9fffA-Za-z0-9 ]{1,18}(?:编号|名称|批号|代号|代码|编码|金额|日期|工号|学号|账号|单号)",
            label,
        ):
            (plan.keep_fields if keep else plan.fields).update(
                _FIELD_ALIASES.get(label.lower(), (label.lower(),))
            )
            describe(label, keep)
        else:
            warn(piece)
    if not plan.rules and not plan.warnings:
        warn(text)


# 仅在匹配字段或明确模式时取值，避免把所有数字都当作证件、温度或电话。
_PATTERNS = {
    "id": r"(?<!\d)(?:[1-9]\d{5}(?:18|19|20)\d{2}(?:0[1-9]|1[012])(?:[012]\d|3[01])\d{3}[\dX]|[1-9]\d{5}\d{2}(?:0[1-9]|1[012])(?:[012]\d|3[01])\d{3}|[EGPS]\d{8})(?!\d)",
    "card": r"(?<!\d)\d(?:[ \-]?\d){15,18}(?!\d)",
    "phone": r"(?<!\d)(?:(?:\+?86[ \-]?)?1[3-9]\d[ \-]?\d{4}[ \-]?\d{4}|(?:\+?86[ \-]?)?(?:\(0\d{2,3}\)|0\d{2,3})[ \-]?\d{7,8}(?:[转\-]\d{1,6})?|(?:\+?1[-. ]?)?\(\d{3}\)[ -.]*\d{3}[ -.]\d{4}|(?:\+?1[ -.])?\d{3}[ -.]\d{3}[ -.]\d{4}|\+\d{1,3}[ -]?(?:\d[ -]?){6,12}\d)(?!\d)",
    "email": r"(?<![a-z0-9._%+\-])[a-z0-9._%+\-]{1,100}@[a-z0-9\-]+(?:\.[a-z0-9\-]+)*\.[a-z]{2,63}(?![a-z0-9\-])",
    "secret": r"(?:sk-(?:proj-)?[A-Za-z0-9_\-]{8,}|gh[pousr]_[A-Za-z0-9]{10,}|github_pat_[A-Za-z0-9_]{10,}|AKIA[A-Z0-9]{16}|-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z ]*PRIVATE KEY-----)",
    "temperature": r"(?<![\d.])[+\-−]?\d+(?:\.\d+)?(?:[ \t]*(?:~|～|至|–|—|-)\s*[+\-−]?\d+(?:\.\d+)?)?[ \t]*(?:°\s*[CF]|℃|℉|摄氏度|华氏度|开尔文|K(?![a-z]))",
    "address": r"(?:[\u4e00-\u9fa5]{2,5}省)?(?:北京|上海|重庆|天津|[\u4e00-\u9fa5]{2,4})市[\u4e00-\u9fa5\dA-Z\-]{2,42}?(?:路|街|弄|巷|道)\d+号(?:[A-Z0-9一二三四五六七八九十东南西北甲乙丙\-]+(?:楼|栋|幢|层|单元|室))*",
    "formula": r"(?:\d{1,6}(?:\.\d{1,8})?[ \t]*(?:M|mol/L)[ \t]*)?Li(?:PF6|BF4|FSI|TFSI|ClO4|BOB)(?![A-Z0-9])(?:[ \t]*(?:in|于|[+/,，])?[ \t]*(?:EC|DMC|EMC|DEC|PC|FEC|VC)(?![A-Z])(?:[:/+ \t]*(?:EC|DMC|EMC|DEC|PC|FEC|VC)(?![A-Z]))*(?:[ \t]*[=(（]?[ \t]*\d+(?::\d+)+[）)]?)?)?",
}
_MATCHERS = {k: re.compile(v, re.I) for k, v in _PATTERNS.items()}
_FIELDS = {
    "name": "联系人姓名|收件人姓名|姓名|作者|通讯作者|项目负责人|负责人|签字人|联系人|收件人|申请人|委托人|经办人|患者|客户|学生|导师|员工|签名|author names|full name|authors?|name|contact person|contact|recipient|applicant|employee",
    "org": "单位名称|机构名称|公司名称|公司|单位|学校|所属单位|工作单位|任职单位|申请单位|所在单位|所在机构|机构|实验室|合作单位|organization|organisation|company|institution|affiliation|employer|university",
    "phone": "手机号码|手机号|手机|电话号码|电话|联系电话|座机|phone(?: number)?|mobile|tel",
    "email": "电子邮箱|电子邮件|邮箱|邮件|e-?mail",
    "address": "家庭住址|收货地址|详细地址|家庭地址|通讯地址|联系地址|通信地址|住址|地址|address|location",
    "id": "身份证号码|身份证号|身份证|证件号码|证件号|护照号|护照|ID number|passport(?: number)?",
    "card": "银行卡号|卡号|信用卡号|银行账号|银行账户|开户账号|credit card|bank account|card number",
    "secret": "登录密码|密码|口令|秘钥|密钥|令牌|api[ _-]?key|access[ _-]?token|password|passwd|secret|token|authorization",
    "temperature": "温度|实验温度|反应温度|测试温度|temperature",
    "formula": "配方|电解液配方|电解液|溶剂配比|电解液组成|溶剂组成|配比|electrolyte(?: formula)?|composition|formula",
}
_FIELD_NAMES = {k: re.compile(rf"(?:{v})", re.I) for k, v in _FIELDS.items()}
_LABEL = re.compile(
    r"(?<![a-z])(?:" + "|".join(_FIELDS.values()) + r")(?=(?:[\x22']?[ \t]*[：:=为是]|[ \t]+))", re.I
)
_STOP = re.compile(
    r"[。；;\n\r\t|！!？?]|[，, ](?=[ \t]*(?:[\u3400-\u9fffA-Za-z0-9 _-]{1,14}[：:=]|(?:容量|电压|温度|电流|电池|性能|循环|电导率|库仑效率|反应|测试|实验|时间|结果|配方|效率|电话|邮箱|地址|姓名|单位|项目|编号|溶液|加入|浓度|以及|在|于|室温|将|其)))"
)
_DIVIDER = re.compile(r"[\x22']?[ \t]*[：:=为是][ \t]*|[ \t]+")
_QUOTED_VALUE = re.compile(r""""(?:\\[^\r\n]|[^"\\\r\n])*"|'(?:\\[^\r\n]|[^'\\\r\n])*' """, re.X)
_REF_HEAD = re.compile(
    r"(?im)^[ \t#*【\[（(\d.、]*(?:参考文献|参考资料|references|bibliography)[】\]）) *\t]*(?:[：:]|\r?$)"
)
_REF_END = re.compile(
    r"(?im)^[ \t#*【\[（(\d.、]*(?:致谢|附录|附件|作者简介|补充材料|acknowledgments?|appendix|supplementary)\b"
)


def _field_ranges(text, plan):
    """返回字段的值区间。冒号形式支持一行多字段，表格按列名处理。"""
    labels = []
    for m in _LABEL.finditer(text):
        kind = next(k for k, v in _FIELD_NAMES.items() if v.fullmatch(m.group()))
        labels.append((m.start(), m.end(), kind))
    custom = plan.fields | plan.keep_fields
    if custom:
        choices = "|".join(re.escape(x) for x in sorted(custom, key=len, reverse=True))
        for m in re.finditer(rf"(?:{choices})(?=[\x22']?[ \t]*[：:=为是]|[ \t]+)", text, re.I):
            kind = "custom" if m.group().lower() in plan.fields else "keep"
            labels.append((m.start(), m.end(), kind))
    labels.sort()
    for i, (start, end, kind) in enumerate(labels):
        delim = _DIVIDER.match(text, end)
        if not delim or "\t" in delim.group():
            continue
        left = delim.end()
        stop = labels[i + 1][0] if i + 1 < len(labels) else len(text)
        # 保留结构化文本的引号和括号，值中的空格和标点仍随原值一起保护。
        quoted = _QUOTED_VALUE.match(text, left)
        if quoted and delim.group().startswith(('"', "'")):
            yield left + 1, quoted.end() - 1, kind, text[start:end].lower()
            continue
        # 分隔符后的字段名可能跨过下一条标签的起点。
        match = _STOP.search(text, left, stop + 32) if kind != "secret" else None
        stop = min(stop, match.start()) if match else stop
        if kind in ("id", "card", "phone"):
            value = re.match(r"[+A-Z0-9()（）、\- ]{4,32}", text[left:stop], re.I)
            if not value:
                continue
            stop = left + value.end()
        elif kind == "temperature":
            value = re.match(
                r"[+\-−]?\d+(?:\.\d+)?(?:\s*(?:°\s*[CF]|℃|℉|摄氏度|华氏度|度|K))?", text[left:stop], re.I
            )
            if not value:
                continue
            stop = left + value.end()
        elif kind in ("name", "email", "org"):
            separator = r"[^，,、；;\t\n和及]+" if kind == "name" else r"[^，,、；;\t\n]+"
            for word in re.finditer(separator, text[left:stop]):
                a, b = left + word.start(), left + word.end()
                value = text[a:b].strip()
                if kind == "name":
                    if word.start() > 0 and re.search(r"[\u3400-\u9fff]", value) and len(value) > 4:
                        break
                    if len(value) > 45:
                        break
                    if re.fullmatch(r"[\u3400-\u9fff]{2,4}(?: +[\u3400-\u9fff]{2,4})+", value):
                        for person in re.finditer(r"[\u3400-\u9fff]{2,4}", text[a:b]):
                            yield a + person.start(), a + person.end(), kind, None
                        continue
                if kind == "email" and "@" not in value:
                    break
                yield a, b, kind, None
            continue
        elif kind == "secret":
            value = re.match(
                r"[\x22][^\x22\n]+[\x22]|'[^'\n]+'|(?:Bearer[ \t]+)?[^\s，。；]+", text[left:stop], re.I
            )
            if not value:
                continue
            stop = left + value.end()
        yield left, stop, kind, text[start:end].lower()
    if not any(c in text for c in ("\t", "|", ",")):
        return
    active = {}
    for row in re.finditer(r"[^\n\r]+", text):
        line = row.group()
        sep = next((s for s in ("\t", "|", ",") if s in line), None)
        if not sep:
            active = {}
            continue
        cells = line.split(sep)
        columns = {}
        for j, cell in enumerate(cells):
            label = cell.strip(' "').lower()
            if not label or len(label) > 60:
                continue
            if label in plan.fields:
                columns[j] = ("custom", label)
            elif label in plan.keep_fields:
                columns[j] = ("keep", label)
            else:
                for k, v in _FIELD_NAMES.items():
                    if v.fullmatch(label):
                        columns[j] = (k, label)
                        break
        if columns:
            active = columns
            header = (sep, len(cells))
        elif active and (sep, len(cells)) == header:
            offset = row.start()
            for j, cell in enumerate(cells):
                if j in active and cell.strip(" :-"):
                    yield offset, offset + len(cell), *active[j]
                offset += len(cell) + 1
        else:
            active = {}


# 纯规则只做有上下文支持的人名候选，不尝试穷举所有汉字组合。
_SURNAMES = (
    "赵钱孙李周吴郑王冯陈褚卫蒋沈韩杨朱秦尤许何吕施张孔曹严华金魏陶姜"
    "戚谢邹喻柏水窦章云苏潘葛奚范彭郎鲁韦昌马苗凤花方俞任袁柳鲍史唐费"
    "廉岑薛雷贺倪汤滕殷罗毕郝邬安常乐于时傅皮卞齐康伍余元顾孟平黄和穆"
    "萧尹姚邵湛汪祁毛禹狄米贝明臧计伏成戴谈宋茅庞熊纪舒屈项祝董梁杜阮"
    "蓝闵季贾路娄江颜郭梅林钟徐邱骆高夏蔡田樊胡凌霍虞万支柯管卢裴陆荣"
    "翁荀羊甄曲封储靳松段富侯叶龙黎白蒲鄂索赖卓吉谭温庄翟闫石崔程肖刘"
    "曾邓冉向廖庹尉邢付龚包樊关邝莫覃满文易阙隋涂丁彭康游岳辛沙池兰贲"
)
_NAME = re.compile(
    r"(?:^|[\s，。、；;：:（(【\[和与及由向将为请叫同是给]|来自|联系人|负责人|作者|申请人|学生|教授|老师|患者|医生)"
    rf"(?P<person>(?:欧阳|司马|上官|诸葛|慕容|[{_SURNAMES}])[\u3400-\u9fff]{{1,2}}?)"
    r"(?=$|[\s，。、；;：:（(）)【】\[\],.!！?？和与及]|来自|就职|任职|入职|就读|正在|都|共同|受邀|在|负责|参加|将|计划|提交|参与|拟|供职|于|先生|女士|教授|老师|博士|同学|院士|主任|工程师|经理|的|是|已|电话|联系|邮箱|住在|去了|签署|完成|收到|发来|提供|向|前往|所属|出生|编写|工作|研究员|担任|表示|同意|做了|提出|发布|发送)",
    re.M,
)
_NOT_PERSON = frozenset(
    "姓名 说明 详细 单位 时间 条件 联系 公司 会议 内容 实验 使用 结果 日期 数据 方案 备注 温度 性能 方向 常温 项目 高温 请问 目的 分析 成果 研究 文献 作者 时间段 不确定 结果为 周一 周二 周三 周四 周五 周六 周日 季度 金额 提交 进行 过去 当前 地址 联系人 近期 信息 完成 先生 论文 参考文献 通知 说明书 标题 统计 同时 代号 主要 其中 首次 信息 质量 联系方式 研究院".split()
)
_ORG = re.compile(
    r"[\u3400-\u9fffA-Za-z0-9·（）()\-]{1,48}?"
    r"(?:有限责任公司|股份有限公司|有限公司|集团公司|公司|集团|大学|学院|研究院|研究所|实验室|人民医院|医院|银行|学校|小学|中学|事务所|科学院|基金会)"
)
_ORG_PREFIX = re.compile(
    r"(?:来自|就职于|任职于|入职|隶属于|毕业于|任教于|就读于|供职于|前往|参加|正在|现居|所属单位为|所属单位是|单位为|单位是|所在的|联合|受雇于|创办了|加入了|由|在|与|及|是|向|赴|从|至|给|为|于|的|签约|所属|委托|合作方|联系)"
)
_EN_ORG = re.compile(
    r"\b(?:[A-Z][A-Za-z&.\-]+[ ]+){1,6}(?:University|Institute|College|Hospital|Labs|Corporation|Limited|Ltd\.?|LLC|Inc\.?|Corp\.?)\b"
)
_EN_NAME = re.compile(
    r"\b(?:Mr\.?|Ms\.?|Mrs\.?|Dr\.?|Prof\.?|Professor|by|Author:) +([A-Z][a-zA-Z\-']{1,24}(?: +[A-Z][a-zA-Z\-']{1,24}){1,2})\b"
)
_TRIM = " \t\r\n，,。；;：:、|\x22'“”‘’"


def _people_and_orgs(text, enabled):
    if "name" in enabled:
        for match in _NAME.finditer(text):
            if match["person"] not in _NOT_PERSON:
                yield Hit(*match.span("person"), "name")
        for match in _EN_NAME.finditer(text):
            yield Hit(*match.span(1), "name")
    if "org" in enabled:
        for match in _ORG.finditer(text):
            start, end = match.span()
            for prefix in _ORG_PREFIX.finditer(text, start, end):
                # 组织名本身也可能含“和、于”等字；不在只有后缀时截断。
                if end - prefix.end() >= 4:
                    start = prefix.end()
            yield Hit(start, end, "org")
        for match in _EN_ORG.finditer(text):
            yield Hit(*match.span(), "org")


def _literal_hits(text, known):
    """前缀树索引，避免相同前缀的批量样品号逐一比对。每处取最长匹配。"""
    if not known:
        return
    root = {}
    for value, kind in known.items():
        if not value:
            continue
        node = root
        for char in value:
            node = node.setdefault(char, {})
        node[None] = kind
    for index, char in enumerate(text):
        node = root.get(char)
        if not node:
            continue
        stop = index + 1
        match = None
        while node:
            if None in node:
                match = Hit(index, stop, node[None])
            if stop == len(text):
                break
            node = node.get(text[stop])
            stop += 1
        if match:
            yield match


def _resolve(found, kept):
    """保护所有命中字符，重叠时取并集。相邻但独立的两项仍保留两个代号。"""
    priority = (
        "custom",
        "formula",
        "secret",
        "email",
        "id",
        "card",
        "phone",
        "address",
        "temperature",
        "org",
        "name",
    )
    result = []
    # 仅放过完整相等的项，防止“保留某字段”误放过同一行未标注的电话或邮箱。
    kept = set(kept)
    for hit in sorted(found, key=lambda h: (h.start, -h.end)):
        if (hit.start, hit.end) in kept:
            continue
        if result and hit.start < result[-1].end:
            previous = result[-1]
            kind = min(previous.kind, hit.kind, key=priority.index)
            result[-1] = Hit(previous.start, max(previous.end, hit.end), kind)
        else:
            result.append(hit)
    return result


def _collect(text: str, plan: _Plan, zh: bool) -> list[Hit]:
    found = set()
    known = {}
    kept = []
    missing = plan.fields.copy()
    for start, end, kind, label in _field_ranges(text, plan):
        while start < end and text[start] in _TRIM:
            start += 1
        while start < end and text[end - 1] in _TRIM:
            end -= 1
        if start >= end:
            continue
        if kind == "keep":
            kept.append((start, end))
        elif kind in plan.enabled or kind == "custom":
            if kind == "custom":
                missing.difference_update(_FIELD_ALIASES.get(label, (label,)))
            found.add(Hit(start, end, kind))
            if kind in ("name", "org", "custom") and 2 <= end - start <= 72:
                known[text[start:end]] = kind
    for kind, pattern in _MATCHERS.items():
        if kind in plan.enabled:
            found.update(Hit(*m.span(), kind) for m in pattern.finditer(text))
    for hit in _people_and_orgs(text, plan.enabled):
        found.add(hit)
        if hit.kind == "name":
            known.setdefault(text[hit.start : hit.end], hit.kind)
    if plan.reference_names:
        heading = _REF_HEAD.search(text)
        if not heading:
            plan.warnings.append(
                "没找到参考文献标题，请核对作者姓名"
                if zh
                else "References heading not found. Check author names."
            )
        else:
            next_section = _REF_END.search(text, heading.end())
            limit = next_section.start() if next_section else len(text)
            found = {hit for hit in found if hit.kind != "name" or not heading.end() <= hit.start < limit}
    known.update({term: "custom" for term in plan.phrases})
    keep_terms = {term: "keep" for term in plan.keep_phrases}
    kept.extend((h.start, h.end) for h in _literal_hits(text, keep_terms))
    for h in _literal_hits(text, known):
        if plan.reference_names and heading and h.kind == "name" and heading.end() <= h.start < limit:
            continue
        found.add(h)
    if missing:
        plan.warnings.append(
            "有指定字段未找到，请核对原文" if zh else "Some fields were not found. Check the original."
        )
    # 复核时手动选择或在设置中逐个指定的词，优先于指令中的保留要求。
    if plan.manual:
        kept = [(a, b) for a, b in kept if text[a:b] not in plan.manual]
    return _resolve(found, kept)


def scan(
    text: str, enabled: set[str], instruction: str = "", terms: tuple[str, ...] = (), *, lang="zh"
) -> Result:
    """按原文定位保护项。用户取消和确认由预览层完成，识别过程不读写文件。"""
    zh = lang == "zh"
    plan = _Plan(set(enabled), set())
    _instruction(plan, instruction, zh)
    # 即使其他指定词已命中，仍需提醒用户核对每个未找到的词。
    missing = sorted(word for word in plan.phrases if word not in text)
    if missing:
        first = missing[0][:24]
        if len(missing) == 1:
            message = (
                f"未找到“{first}”，请核对原文" if zh else f"Could not find “{first}”. Check the original."
            )
        else:
            message = (
                f"未找到“{first}”等 {len(missing)} 个指定词，请核对原文"
                if zh
                else f"{len(missing)} terms were not found, including “{first}”. Check the original."
            )
        plan.warnings.append(message)
    plan.manual = {term.strip() for term in terms if term.strip()}
    plan.phrases.update(plan.manual)
    hits = _collect(text, plan, zh)
    # 含糊或未命中的要求不能悄悄放宽勾选范围，也不能放过相邻的保护项。
    retained = any(rule.startswith(("保留", "Keep ")) for rule in plan.rules)
    if (plan.exclusive and not hits) or (plan.warnings and (plan.exclusive or retained)):
        plan.warnings.append(
            "无法确认保护范围，已保留勾选项"
            if zh
            else "Scope unclear. The checked categories remain protected."
        )
        plan.rules = [rule for rule in plan.rules if not rule.startswith(("保留", "Keep "))]
        plan.enabled.update(enabled)
        plan.keep_fields.clear()
        plan.keep_phrases.clear()
        plan.reference_names = False
        hits = _collect(text, plan, zh)
    elif plan.exclusive:
        plan.rules.insert(0, "仅保护指定项" if zh else "Only the specified items")
    return Result(hits, list(dict.fromkeys(plan.warnings)), list(dict.fromkeys(plan.rules)))
