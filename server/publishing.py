"""将同一份富文本树转换为 WPS 文档和可移植的源文件。"""

import io
import re
from zipfile import ZipFile, ZIP_DEFLATED

from docx.shared import Mm, Pt, RGBColor
from docx.oxml import OxmlElement
from docx.oxml.ns import qn


def bundle(data, fmt, pictures):
    buf = io.BytesIO()
    with ZipFile(buf, "w", ZIP_DEFLATED) as z:
        z.writestr("document." + fmt, data)
        for key, raw in pictures.items():
            z.writestr(f"images/{key}.png", raw)
    return buf.getvalue()


def structure(row):
    nodes = row["meta"].get("rich", {}).get("content") or [
        {"type": "paragraph", "content": [{"type": "text", "text": row["text"]}]}
    ]
    if not row.get("numbers"):
        return nodes
    numbers = dict(zip(row["meta"]["refs"], row["numbers"]))
    if any(item["type"] == "citation" for p in nodes for item in p.get("content", [])):
        return [
            dict(
                p,
                content=[
                    {"type": "citation", "number": numbers[item["attrs"]["versionId"]]}
                    if item["type"] == "citation"
                    else item
                    for item in p.get("content", [])
                ],
            )
            for p in nodes
        ]
    # 旧段落只有来源列表，按原样保留在段尾，直到作者逐句核对。
    tail = list(nodes[-1].get("content", []))
    for n in row["numbers"]:
        tail.extend([{"type": "text", "text": " "}, {"type": "citation", "number": n}])
    return [*nodes[:-1], dict(nodes[-1], content=tail)]


def source_link(n, kind):
    if kind == "md":
        return f"[[{n}]](#tw-ref-{n})"
    return rf"\hyperlink{{tw-ref-{n}}}{{[{n}]}}"


def text(node, escape, kind):
    if node["type"] == "citation":
        return source_link(node["number"], kind)
    if node["type"] == "hardBreak":
        return "  \n" if kind == "md" else r"\newline{}"
    if node["type"] == "text":
        value = escape(node["text"])
        for m in node.get("marks", []):
            if kind == "md":
                op = {"bold": "**", "italic": "*", "strike": "~~"}.get(m["type"], "")
                value = op + value + op
            else:
                op = {"bold": "textbf", "italic": "textit", "underline": "underline"}.get(m["type"])
                if op:
                    value = "\\" + op + "{" + value + "}"
        return value
    return "".join(text(n, escape, kind) for n in node.get("content", []))


def source_text(row, escape, kind):
    meta = row["meta"]
    if row["kind"] == "image":
        path = "images/" + str(meta.get("image")) + ".png"
        if not meta.get("image"):
            return ""
        caption = escape(row["text"])
        width = meta.get("width", 80) / 100
        return (
            f"![{caption}]({path})"
            if kind == "md"
            else rf"\begin{{center}}\includegraphics[width={width}\linewidth]{{{path}}}\par {caption}\end{{center}}"
        ) + "".join(" " + source_link(n, kind) for n in row.get("numbers", []))
    if row["kind"] == "formula":
        value = row["text"]
        # 对不能确认安全的命令保留转义后的原文，绝不将它们作为 TeX 指令执行。
        allowed = set(
            "frac dfrac tfrac sqrt sum int lim log sin cos tan exp pi times cdot pm infty partial alpha beta gamma delta sigma omega theta mu leq geq neq approx left right vec bar hat mathrm mathbf text".split()
        )
        if (
            not re.search(r"[^A-Za-z0-9.,\s{}_^+*/()=<>|\[\]\\-]", value)
            and not re.search(r"\\(?![A-Za-z])|\^\^", value)
            and set(re.findall(r"\\([A-Za-z]+)", value)) <= allowed
            and value.count("{") == value.count("}")
        ):
            return "$$\n" + value + "\n$$" if kind == "md" else "\\[" + value + "\\]"
        return escape(value)
    contents = []
    for node in structure(row):
        if node["type"] == "table":
            rows = [
                [text(cell, escape, kind).replace("\n", " ") for cell in line["content"]]
                for line in node["content"]
            ]
            width = max(map(len, rows))
            if kind == "md":
                rows.insert(1, ["---"] * width)
                contents.append(
                    "\n".join(
                        "| " + " | ".join(cells + [""] * (width - len(cells))) + " |" for cells in rows
                    )
                )
            else:
                spec = "|".join(["p{" + str(round(0.8 / width, 4)) + r"\linewidth}"] * width)
                contents.append(
                    "\\begin{tabular}{|"
                    + spec
                    + "|}\\hline\n"
                    + "\n".join(" & ".join(cells) + r"\\\hline" for cells in rows)
                    + "\n\\end{tabular}"
                )
        else:
            contents.append(text(node, escape, kind))
    return "\n\n".join(contents)


def config(doc, page):
    s = doc.sections[0]
    w, h = {"A4": (210, 297), "Letter": (216, 279), "A5": (148, 210)}[page["paper"]]
    s.page_width, s.page_height = Mm(w), Mm(h)
    s.left_margin = s.right_margin = s.top_margin = s.bottom_margin = Mm(page["margin"])
    s.footer_distance = s.header_distance = Mm(min(12, page["margin"] / 2))
    if page["header"]:
        s.header.paragraphs[0].text = page["header"]
    if page["footer"] or page["pages"]:
        p = s.footer.paragraphs[0]
        p.alignment = 1
        p.add_run(page["footer"] + "  ")
        if page["pages"]:
            field = OxmlElement("w:fldSimple")
            field.set(qn("w:instr"), "PAGE")
            p._p.append(field)
    return w - 2 * page["margin"]


def color(code):
    if code.startswith("rgb"):
        return "".join(f"{min(255, int(v)):02X}" for v in re.findall(r"\d+", code))
    return code[1:].upper()


def word_link(p, n):
    link = OxmlElement("w:hyperlink")
    link.set(qn("w:anchor"), f"TraceRef{n}")
    link.set(qn("w:tooltip"), f"跳转到参考文献 [{n}]")
    run = p.add_run(f"[{n}]")
    run.font.name = "Times New Roman"
    run._r.get_or_add_rPr().get_or_add_rFonts().set(qn("w:eastAsia"), "宋体")
    run.font.color.rgb = RGBColor.from_string("2656A3")
    run.font.superscript = True
    link.append(run._r)
    p._p.append(link)


def word_reference(doc, n, description):
    p = doc.add_paragraph()
    start, end = OxmlElement("w:bookmarkStart"), OxmlElement("w:bookmarkEnd")
    start.set(qn("w:name"), f"TraceRef{n}")
    for mark in (start, end):
        mark.set(qn("w:id"), str(n))
    p._p.append(start)
    p.add_run(f"[{n}]")
    p._p.append(end)
    p.add_run(" " + description)


def inline(p, items, page, level):
    for item in items:
        if item["type"] == "citation":
            word_link(p, item["number"])
            continue
        if item["type"] == "hardBreak":
            p.add_run().add_break()
            continue
        run = p.add_run(item.get("text", ""))
        marks = {m["type"]: m.get("attrs", {}) for m in item.get("marks", [])}
        style = marks.get("textStyle", {})
        for prop in ("bold", "italic", "underline", "strike"):
            if prop in marks:
                setattr(run.font, prop, True)
        if style.get("color"):
            run.font.color.rgb = RGBColor.from_string(color(style["color"]))
        if style.get("backgroundColor"):
            shade = OxmlElement("w:shd")
            shade.set(qn("w:fill"), color(style["backgroundColor"]))
            run._r.get_or_add_rPr().append(shade)
        font = style.get("fontFamily") or page["heading" if level else "font"]
        size = max(5, page["headingSize"] - level + 1) if level else page["size"]
        run.font.size = Pt(float(style["fontSize"][:-2]) if style.get("fontSize") else size)
        run.font.name = font if font.isascii() else "Times New Roman"
        run._r.get_or_add_rPr().get_or_add_rFonts().set(
            qn("w:eastAsia"), font if not font.isascii() else "宋体"
        )


def table(doc, node, page):
    taken = set()
    cells = []
    for y, row in enumerate(node["content"]):
        x = 0
        for cell in row["content"]:
            while (y, x) in taken:
                x += 1
            attr = cell.get("attrs", {})
            w, h = attr.get("colspan", 1), attr.get("rowspan", 1)
            if x + w > 40 or y + h > len(node["content"]):
                from fastapi import HTTPException

                raise HTTPException(422, "表格合并范围无效，请检查表格")
            taken.update((j, i) for i in range(x, x + w) for j in range(y, y + h))
            cells.append((y, x, h, w, cell))
            x += w
    t = doc.add_table(rows=len(node["content"]), cols=max(x + w for y, x, h, w, c in cells))
    t.style = "Table Grid"
    for y, x, h, w, cell in cells:
        dst = t.cell(y, x)
        if w > 1 or h > 1:
            dst = dst.merge(t.cell(y + h - 1, x + w - 1))
        for i, para in enumerate(cell["content"]):
            p = dst.add_paragraph() if i else dst.paragraphs[0]
            inline(p, para.get("content", []), page, 0)
            if cell["type"] == "tableHeader":
                for run in p.runs:
                    run.bold = True


def add_block(doc, b, page, pictures, width):
    meta = b["meta"]
    if b["kind"] == "image":
        if not meta.get("image"):
            return
        p = doc.add_paragraph()
        p.alignment = 1
        p.paragraph_format.keep_with_next = True
        shape = p.add_run().add_picture(
            io.BytesIO(pictures[meta["image"]]), width=Mm(width * meta.get("width", 80) / 100)
        )
        if shape.height > Mm(150):
            shape.width = int(shape.width * Mm(150) / shape.height)
            shape.height = Mm(150)
        caption = doc.add_paragraph(b["text"])
        caption.alignment = 1
        for n in b["numbers"]:
            word_link(caption, n)
        return
    if b["kind"] == "quote":
        p = doc.add_paragraph(b["text"], "Quote")
        p.add_run(" ")
        word_link(p, b["number"])
        return
    level = b["level"] if b["kind"] == "heading" else 0
    p = None
    for node in structure(b):
        if node["type"] == "table":
            table(doc, node, page)
            continue
        p = doc.add_heading("", level) if level else doc.add_paragraph()
        fmt = p.paragraph_format
        p.alignment = {"left": 0, "center": 1, "right": 2, "justify": 3}[
            meta.get("align") or ("center" if b["kind"] == "formula" else "left")
        ]
        fmt.line_spacing = meta.get("line") or page["line"]
        fmt.first_line_indent = Pt(
            meta.get("indent", page["indent"] if b["kind"] == "paragraph" else 0) * page["size"]
        )
        if "before" in meta:
            fmt.space_before = Pt(meta["before"])
        if "after" in meta:
            fmt.space_after = Pt(meta["after"])
        inline(p, node.get("content", []), page, level)
