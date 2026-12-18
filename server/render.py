"""预览与三种导出共用同一份按首次出现顺序编号的正文。"""

import io
import re

from docx import Document
from docx.opc.oxml import serialize_part_xml
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor


from .publishing import source_text, source_link, config, add_block, word_reference
from .schemas import Layout
from .bibliography import format_ref


def compose(title, blocks, versions, design=None, publications=None):
    layout = design.layout if design else Layout().model_dump()

    def citation(vid):
        return format_ref(versions[vid], (publications or {}).get(vid, {}), layout)

    rows, numbers, refs = [], {}, []
    figure = 0
    for i, b in enumerate(blocks):
        meta = design.decorations[i] if design and i < len(design.decorations) else {}
        nums = []
        for vid in meta.get("refs", []):
            if vid not in numbers:
                numbers[vid] = len(refs) + 1
                refs.append(citation(vid))
            nums.append(numbers[vid])
        text, number = b.content, None
        if b.entry_version_id:
            v = versions[b.entry_version_id]
            if v.id not in numbers:
                numbers[v.id] = len(refs) + 1
                refs.append(citation(v.id))
            number, text = numbers[v.id], v.text
        if b.kind == "image" and meta.get("image"):
            figure += 1
            text = f"图 {figure}　{text}" + (
                "　来源：" + meta["source"] if meta.get("source") else ""
            )
        rows.append(
            dict(
                kind=b.kind,
                level=b.heading_level,
                text=text,
                number=number,
                numbers=nums,
                meta=meta,
            )
        )
    return dict(title=title, rows=rows, refs=refs, layout=layout)


def md(value):
    # 源语料可能含有 Markdown 标记、内嵌 HTML 和链接，按纯文本写入。
    return re.sub(r"([\\*_\x60~#<>&[\](){}|!+.\-$])", r"\\\1", value).replace(
        "\n", "  \n"
    )


def markdown(view):
    out = ["# " + md(view["title"])]
    for b in view["rows"]:
        line = source_text(b, md, "md")
        if b["kind"] == "heading":
            line = "#" * (b["level"] + 1) + " " + line
        elif b["kind"] == "quote":
            line = (
                "> " + line.replace("\n", "\n> ") + " " + source_link(b["number"], "md")
            )
        out.append(line)
    if view["refs"]:
        out.append("## 参考文献")
        out.extend(
            f'<a id="tw-ref-{i}"></a>[{i}] {md(r)}'
            for i, r in enumerate(view["refs"], 1)
        )
    # 文本文件保留 UTF-8 标记，避免桌面软件按本地代码页猜测中文编码。
    return ("\n\n".join(out) + "\n").encode("utf-8-sig")


ESCAPE = {
    **{c: "\\" + c for c in "#$%&_{}"},
    "\\": r"\textbackslash{}",
    "^": r"\textasciicircum{}",
    "~": r"\textasciitilde{}",
    "<": r"\textless{}",
    ">": r"\textgreater{}",
    "\n": r"\par{}" + "\n",
    "\r": "",
}


def tex(text):
    return "".join(ESCAPE.get(c, c) for c in text)


def latex(view):
    out = [
        r"\documentclass[UTF8,fontset=fandol]{ctexart}",
        r"\usepackage[a4paper,margin=25mm]{geometry}",
        r"\usepackage[hidelinks]{hyperref}",
        r"\setlength{\emergencystretch}{3em}",
        r"\begin{document}",
        r"\begin{center}\LARGE\bfseries " + tex(view["title"]) + r"\end{center}",
    ]
    if view.get("pictures"):
        out.insert(1, r"\usepackage{graphicx}")
    for b in view["rows"]:
        text = source_text(b, tex, "tex")
        if b["kind"] == "heading":
            cmd = ("section", "subsection", "subsubsection")[b["level"] - 1]
            text = "\\" + cmd + "*{" + tex(b["text"].replace("\n", " ")) + "}"
        elif b["kind"] == "quote":
            text = (
                r"\begin{quote}{}"
                + text
                + " "
                + source_link(b["number"], "tex")
                + r"\end{quote}"
            )
        out.append("{}" + text)
    if view["refs"]:
        out.append(r"\section*{参考文献}")
        out.extend(
            rf"\noindent{{}}\hypertarget{{tw-ref-{i}}}{{[{i}]}} {tex(r)}"
            for i, r in enumerate(view["refs"], 1)
        )
    return ("\n\n".join(out) + "\n\\end{document}\n").encode("utf-8-sig")


def _normalize_template_fonts(doc):
    """WPS 也检查模板中的备用样式和字体表。仅处理模板资源，保留用户原文。"""
    replacements = {
        "Courier": "Courier New",
        "ＭＳ 明朝": "宋体",
        "ＭＳ ゴシック": "黑体",
    }
    resources = {
        "/word/fontTable.xml",
        "/word/stylesWithEffects.xml",
        "/word/theme/theme1.xml",
    }

    def update(root):
        # 先收集节点，删除旧字体的子节点时不会中断遍历。
        for node in list(root.iter(qn("w:rFonts"), qn("w:font"), qn("a:font"))):
            if node.tag == qn("w:rFonts"):
                attributes = [
                    qn("w:" + key) for key in ("ascii", "hAnsi", "eastAsia", "cs")
                ]
            elif node.tag == qn("w:font"):
                attributes = [qn("w:name")]
            elif node.tag == qn("a:font"):
                attributes = ["typeface"]
            else:
                continue
            for key in attributes:
                name = node.get(key)
                if name in replacements:
                    if node.tag == qn("w:font"):
                        # 不沿用原字体的字符集、签名和字形分类。
                        node.clear()
                    node.set(key, replacements[name])

    update(doc.styles.element)
    for part in doc.part.package.parts:
        if str(part.partname) in resources:
            root = parse_xml(part.blob)
            update(root)
            # python-docx 对这些通用 Part 仅提供只读 blob 属性。
            part._blob = serialize_part_xml(root)


def _word_styles(doc):
    """显式指定各级样式的中文字体，避免主题字体覆盖东亚字体。"""
    for name, size in (
        ("Normal", 12),
        ("Quote", 12),
        ("Title", 18),
        ("Heading 1", 15),
        ("Heading 2", 14),
        ("Heading 3", 13),
    ):
        style = doc.styles[name]
        heading = name not in ("Normal", "Quote")
        style.font.name = "Times New Roman"
        style.font.size = Pt(size)
        style.font.bold = heading
        style.font.italic = False
        style.font.color.rgb = RGBColor(0, 0, 0)
        props = style.element.get_or_add_rPr()
        fonts = props.rFonts
        for attribute in ("asciiTheme", "hAnsiTheme", "eastAsiaTheme", "cstheme"):
            fonts.attrib.pop(qn("w:" + attribute), None)
        fonts.set(qn("w:eastAsia"), "黑体" if heading else "宋体")
        lang = props.find(qn("w:lang"))
        if lang is None:
            lang = OxmlElement("w:lang")
            props.append(lang)
        lang.set(qn("w:eastAsia"), "zh-CN")
        fmt = style.paragraph_format
        fmt.line_spacing = 1.15
        fmt.space_before = Pt(10 if name.startswith("Heading") else 0)
        fmt.space_after = Pt(6)
        for borders in style.element.xpath("./w:pPr/w:pBdr"):
            borders.getparent().remove(borders)


def word(view):
    doc = Document()
    doc.core_properties.title = view["title"]
    doc.core_properties.author = "溯文"
    doc.core_properties.language = "zh-CN"
    doc.sections[0].left_margin = doc.sections[0].right_margin = Inches(1)
    _normalize_template_fonts(doc)
    _word_styles(doc)
    width = config(doc, view["layout"])
    doc.add_heading(view["title"], 0)
    for b in view["rows"]:
        add_block(doc, b, view["layout"], view.get("pictures", {}), width)
    if view["refs"]:
        doc.add_heading("参考文献", 1)
        for i, r in enumerate(view["refs"], 1):
            word_reference(doc, i, r)
    # 引用编号使用独立的 run。所有文字都写明 eastAsia，以兼容不同样式继承方式。
    for paragraph in doc.paragraphs:
        east_asia = paragraph.style.element.rPr.rFonts.get(qn("w:eastAsia"))
        for run in paragraph.runs:
            fonts = run._element.get_or_add_rPr().get_or_add_rFonts()
            if not fonts.get(qn("w:eastAsia")):
                fonts.set(qn("w:eastAsia"), east_asia)
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


FORMATS = {
    "md": (markdown, "text/markdown"),
    "tex": (latex, "application/x-tex; charset=utf-8"),
    "docx": (
        word,
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ),
}
