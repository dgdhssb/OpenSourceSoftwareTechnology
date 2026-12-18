import re
from typing import Annotated, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    PositiveInt,
    StringConstraints,
    field_validator,
    model_validator,
)

Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")

    @field_validator("*", mode="before")
    @classmethod
    def printable(cls, v):
        if isinstance(v, str) and re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]", v):
            raise ValueError("内容中含有不能写入文档的控制字符")
        return v


class Editable(Input):
    revision: PositiveInt | None = None


class LibraryInput(Editable):
    name: Title
    description: str = Field("", max_length=1000)


class Publication(Input):
    kind: Literal["auto", "journal", "book", "report", "web", "thesis", "conference"] = "auto"
    year: str = Field("", pattern=r"^(\d{4})?$")
    journal: str = Field("", max_length=300)
    volume: str = Field("", max_length=50)
    issue: str = Field("", max_length=50)
    pages: str = Field("", max_length=80)
    publisher: str = Field("", max_length=300)
    place: str = Field("", max_length=100)
    doi: str = Field("", max_length=250)
    accessed: str = Field("", pattern=r"^(\d{4}-\d{2}-\d{2})?$")


class Source(Input):
    publication: Publication | None = None
    text: str = Field(min_length=1, max_length=100000)
    source_title: Title
    author: str = Field("", max_length=200)
    source_ref: str = Field("", max_length=2000)
    locator: Title

    @field_validator("text")
    @classmethod
    def has_text(cls, v):
        if not v.strip():
            raise ValueError("原文不能为空")
        return v


class MaterialInput(Editable):
    title: Title
    author: str = Field("", max_length=200)


class Notes(Input):
    tags: list[
        Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=32)]
    ] = Field(default_factory=list, max_length=16)
    note: str = Field("", max_length=5000)
    favorite: bool = False

    @field_validator("tags")
    @classmethod
    def unique_tags(cls, values):
        return list(dict.fromkeys(values))


Ratio = Annotated[float, Field(ge=0, le=1, allow_inf_nan=False)]


class Origin(Input):
    material_id: PositiveInt
    page: int = Field(ge=1, le=100000)
    excerpt: str = Field(min_length=1, max_length=100000)
    start: int = Field(0, ge=0, le=2000000)
    rects: list[tuple[Ratio, Ratio, Ratio, Ratio]] = Field(default_factory=list, max_length=500)


class EntryInput(Editable):
    collection_id: PositiveInt
    title: Title
    source: Source
    notes: Notes | None = None
    origin: Origin | None = None


Font = Literal[
    "宋体", "黑体", "仿宋", "楷体", "微软雅黑", "等线", "Times New Roman", "Arial", "Calibri"
]


class Layout(Input):
    refStyle: Literal["trace", "gb", "apa", "ieee", "custom"] = "trace"
    refPattern: str = Field("{作者}. {标题}. {年份}. {位置}. {链接}", max_length=400)
    font: Font = "宋体"
    size: float = Field(12, ge=5, le=96)
    heading: Font = "黑体"
    headingSize: float = Field(16, ge=5, le=96)
    line: float = Field(1.5, ge=1, le=3)
    indent: int = Field(0, ge=0, le=8)
    margin: int = Field(25, ge=10, le=45)
    paper: Literal["A4", "Letter", "A5"] = "A4"
    header: str = Field("", max_length=120)
    footer: str = Field("", max_length=120)
    pages: bool = False


class ReferenceList(Input):
    ids: list[PositiveInt] = Field(max_length=10000)
    layout: Layout


class TemplateInput(Editable):
    name: Title
    desc: str = Field("", max_length=500)
    layout: Layout = Field(default_factory=Layout)
    sections: list[Title] = Field(max_length=80)
    insert: int = Field(0, ge=0)
    levels: list[Annotated[int, Field(ge=1, le=3)]] = Field(default_factory=list, max_length=80)
    hints: list[Annotated[str, Field(max_length=500)]] = Field(default_factory=list, max_length=80)
    images: list[Annotated[int, Field(ge=0, le=10)]] = Field(default_factory=list, max_length=80)

    @model_validator(mode="after")
    def section_index(self):
        if self.insert >= max(1, len(self.sections)):
            raise ValueError("请选择有效的引用章节")
        return self


def validate_rich(node, parent=""):
    # 只接受编辑器所需的节点、样式和表格属性。禁止持久化 HTML、链接与任意 CSS。
    allowed = {
        "": ["doc"],
        "doc": ["paragraph", "table"],
        "table": ["tableRow"],
        "tableRow": ["tableCell", "tableHeader"],
        "tableCell": ["paragraph"],
        "tableHeader": ["paragraph"],
        "paragraph": ["text", "hardBreak", "citation"],
    }
    kind = node.get("type") if isinstance(node, dict) else None
    if kind not in allowed.get(parent, []):
        raise ValueError("不支持的富文本结构")
    if kind != "text":
        node.pop("marks", None)
        node.pop("text", None)
    parts = node.get("content", [])
    if not isinstance(parts, list) or (
        not parts and kind in ("table", "tableRow", "doc", "tableCell", "tableHeader")
    ):
        raise ValueError("文档结构不完整")
    if kind == "table" and len(parts) > 200:
        raise ValueError("表格最多 200 行")
    if kind == "tableRow" and len(parts) > 40:
        raise ValueError("表格最多 40 列")
    attrs = node.get("attrs") or {}
    if not isinstance(attrs, dict):
        raise ValueError("不支持的属性")
    if kind == "citation":
        vid = attrs.get("versionId")
        if type(vid) is not int or not 0 < vid < 2**63 or parts or set(attrs) != {"versionId"}:
            raise ValueError("句内引用只允许使用有效的语料版本")
        node.clear()
        node.update(type="citation", attrs={"versionId": vid})
        return
    if kind in ("tableCell", "tableHeader"):
        for key in ("rowspan", "colspan"):
            value = attrs.get(key, 1)
            if not isinstance(value, int) or not 1 <= value <= 200:
                raise ValueError("不支持的单元格跨度")
        node["attrs"] = {k: attrs.get(k, 1) for k in ("rowspan", "colspan")}
    else:
        node.pop("attrs", None)
    if kind == "text":
        value = node.get("text")
        if not isinstance(value, str) or not value:
            raise ValueError("文本为空")
        Input.printable(value)
        marks = node.get("marks", [])
        if not isinstance(marks, list):
            raise ValueError("无效样式")
        for mark in marks:
            if not isinstance(mark, dict) or mark.get("type") not in (
                "textStyle",
                "bold",
                "italic",
                "underline",
                "strike",
            ):
                raise ValueError("不支持的字体样式")
            a = mark.get("attrs") or {}
            if not isinstance(a, dict):
                raise ValueError("无效样式")
            if mark["type"] == "textStyle":
                mark["attrs"] = a
            else:
                mark.pop("attrs", None)
            for k, v in a.items():
                if v is None:
                    continue
                if k == "fontFamily" and v in Font.__args__:
                    continue
                if (
                    k == "fontSize"
                    and re.fullmatch(r"[0-9]{1,2}(\.\d+)?pt", str(v))
                    and 5 <= float(v[:-2]) <= 96
                ):
                    continue
                if k in ("color", "backgroundColor") and re.fullmatch(
                    r"#[0-9a-fA-F]{6}|rgb\(\d{1,3}, ?\d{1,3}, ?\d{1,3}\)", str(v)
                ):
                    continue
                raise ValueError("请使用工具栏内的颜色和字体")
    for child in parts:
        validate_rich(child, kind)
    if kind == "table":
        # 在保存前核对合并单元格的矩形范围，避免导出时丢失内容。
        used = set()
        for y, row in enumerate(parts):
            x = 0
            for cell in row["content"]:
                while (y, x) in used:
                    x += 1
                width, height = cell["attrs"]["colspan"], cell["attrs"]["rowspan"]
                if x + width > 40 or y + height > len(parts):
                    raise ValueError("合并单元格超出表格范围")
                span = {(i, j) for i in range(y, y + height) for j in range(x, x + width)}
                if used.intersection(span):
                    raise ValueError("合并单元格存在重叠")
                used.update(span)
                x += width


class Decoration(Input):
    rich: dict | None = None
    refs: list[PositiveInt] = Field(default_factory=list, max_length=80)
    align: Literal["left", "right", "center", "justify"] | None = None
    indent: int | None = Field(None, ge=0, le=8)
    line: float | None = Field(None, ge=1, le=3)
    before: int | None = Field(None, ge=0, le=72)
    after: int | None = Field(None, ge=0, le=72)
    image: PositiveInt | None = None
    width: int = Field(80, ge=10, le=100)
    source: str = Field("", max_length=500)
    hint: str = Field("", max_length=500)
    generated: bool = False

    @field_validator("rich")
    @classmethod
    def rich_nodes(cls, v):
        if v is not None:
            validate_rich(v)
        return v


class BlockInput(Input):
    meta: Decoration = Field(default_factory=Decoration)
    kind: Literal["heading", "paragraph", "quote", "image", "table", "formula"]
    content: str = Field("", max_length=100000)
    heading_level: int = Field(1, ge=1, le=3)
    entry_version_id: PositiveInt | None = None

    @model_validator(mode="after")
    def check_quote(self):
        quote = self.kind == "quote"
        if quote != (self.entry_version_id is not None) or (quote and self.content):
            raise ValueError("仅引用块关联版本，引用原文必须从版本读取")
        if self.meta.rich:
            # 以句内节点的出现顺序生成段落索引，复用原有的版本、回收站和历史校验。
            def citations(node):
                if node["type"] == "citation":
                    yield node["attrs"]["versionId"]
                for child in node.get("content", []):
                    yield from citations(child)

            ids = list(dict.fromkeys(citations(self.meta.rich)))
            if ids:
                if self.kind != "paragraph" or len(ids) > 80:
                    raise ValueError("只有正文段落可以插入句内引用，每段最多 80 个来源")
                if self.meta.refs and self.meta.refs != ids:
                    raise ValueError("段落来源与句内引用不一致，请重新核对")
                self.meta.refs = ids
        if self.meta.refs and (
            not (self.kind == "paragraph" or (self.kind == "image" and self.meta.image))
            or len(set(self.meta.refs)) != len(self.meta.refs)
        ):
            raise ValueError("段落或图表才能关联多个不同来源")
        if self.meta.rich and self.kind not in ("paragraph", "heading", "table"):
            raise ValueError("引用和图片不允许附带可编辑原文")
        if self.meta.image is not None and self.kind != "image":
            raise ValueError("请使用图片块插入图片")
        if (
            self.meta.rich
            and self.kind != "table"
            and any(node["type"] == "table" for node in self.meta.rich["content"])
        ):
            raise ValueError("请使用表格块插入表格")
        if self.kind == "table" and not self.meta.rich:
            raise ValueError("表格缺少内容")
        if self.kind == "formula" and len(self.content) > 2000:
            raise ValueError("公式最多 2000 个字符")
        return self


class DocInput(Editable):
    layout: Layout = Field(default_factory=Layout)
    title: Title
    blocks: list[BlockInput] = Field(default_factory=list, max_length=2000)
