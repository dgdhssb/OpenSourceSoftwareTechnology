"""本机图片、排版快照、DOCX 结构导入。"""

from io import BytesIO
import hashlib
from pathlib import Path
from zipfile import ZipFile, BadZipFile

from fastapi import HTTPException, Response, Depends
from sqlalchemy import select
from PIL import Image, ImageOps
from lxml import etree

from .materials import read_upload, W
from .models import Picture, Edition, Document, Template
from .schemas import TemplateInput, Layout, Font
from .service import require, set_template


def picture_data(blob):
    if len(blob) > 10 * 1024 * 1024:
        raise HTTPException(413, "图片不能超过 10 MB")
    try:
        with Image.open(BytesIO(blob), formats=["PNG", "JPEG", "WEBP"]) as image:
            if image.width * image.height > 25000000:
                raise HTTPException(413, "请将图片缩小到 2500 万像素以内")
            frame = ImageOps.exif_transpose(image)
            frame.thumbnail((2400, 2400))
            out = BytesIO()
            frame.convert(
                "RGBA" if "A" in frame.getbands() or "transparency" in frame.info else "RGB"
            ).save(out, "PNG")
            return out.getvalue()
    except (OSError, ValueError, Image.DecompressionBombError):
        raise HTTPException(422, "请上传可读取的 PNG、JPEG 或 WebP 图片")


def parse_template(data, filename):
    def xml(part):
        with z.open("word/" + part + ".xml") as f:
            raw = f.read(12 * 1024 * 1024 + 1)
        if len(raw) > 12 * 1024 * 1024:
            raise ValueError()
        node = etree.fromstring(
            raw, etree.XMLParser(resolve_entities=False, load_dtd=False, no_network=True)
        )
        if node.getroottree().docinfo.doctype:
            raise ValueError()
        return node

    def attr(node, name, key="val"):
        x = node.find(name)
        return x.get(W + key, "") if x is not None else ""

    try:
        with ZipFile(BytesIO(data)) as z:
            root = xml("document")
            styles = xml("styles") if "word/styles.xml" in z.namelist() else []
            if root.tag != W + "document":
                raise ValueError()
    except (BadZipFile, KeyError, RuntimeError, OSError, ValueError, etree.XMLSyntaxError):
        raise HTTPException(422, "无法读取 DOCX 模板，请使用未加密的 Word 文件")
    layout = Layout().model_dump()
    ids = {}
    for st in styles:
        if st.tag != W + "style":
            continue
        key = st.get(W + "styleId", "")
        name = attr(st, W + "name").lower().replace(" ", "")
        if name in ("heading1", "heading2", "heading3", "标题1", "标题2", "标题3"):
            ids[key] = int(name[-1])
        if name in ("normal", "正文") or ids.get(key) == 1:
            heading = ids.get(key) == 1
            size = attr(st, W + "rPr/" + W + "sz")
            font = attr(st, W + "rPr/" + W + "rFonts", "eastAsia")
            if font in Font.__args__:
                layout["heading" if heading else "font"] = font
            if size.isdigit() and 10 <= int(size) <= 192:
                layout["headingSize" if heading else "size"] = int(size) / 2
            line = attr(st, W + "pPr/" + W + "spacing", "line")
            if not heading and line.isdigit() and 240 <= int(line) <= 720:
                layout["line"] = round(int(line) / 240, 2)
    sections, levels = [], []
    for p in root.iter(W + "p"):
        style = attr(p, W + "pPr/" + W + "pStyle")
        level = attr(p, W + "pPr/" + W + "outlineLvl")
        title = "".join(e.text or "" for e in p.iter(W + "t")).strip()
        if title and (style in ids or level in ("0", "1", "2")):
            sections.append(title[:200])
            levels.append(ids[style] if style in ids else int(level) + 1)
            if len(sections) == 80:
                break
    return dict(name=Path(filename).stem[:200], layout=layout, sections=sections, levels=levels)


def attach_studio(app, read, write, save):
    @app.post("/api/pictures")
    def upload(data: bytes = Depends(read_upload), db=Depends(write)):
        image = picture_data(data)
        digest = hashlib.sha256(image).hexdigest()
        obj = db.scalar(select(Picture).where(Picture.digest == digest))
        if not obj:
            obj = Picture(digest=digest, data=image)
            db.add(obj)
            db.flush()
        return {"id": obj.id}

    @app.get("/api/pictures/{key}")
    def get(key: int, db=Depends(read)):
        obj = db.get(Picture, key)
        if not obj:
            raise HTTPException(404, "图片不存在")
        return Response(obj.data, media_type="image/png", headers={"X-Content-Type-Options": "nosniff"})

    @app.get("/api/documents/{key}/history")
    def history(key: int, db=Depends(read)):
        require(db, Document, key)
        return [
            dict(
                revision=x.revision,
                saved_at=x.saved_at,
                title=x.data["title"],
                count=len(x.data["blocks"]),
            )
            for x in db.scalars(
                select(Edition).where(Edition.document_id == key).order_by(Edition.revision.desc())
            )
        ]

    @app.get("/api/documents/{key}/history/{revision}")
    def edition(key: int, revision: int, db=Depends(read)):
        require(db, Document, key)
        row = db.get(Edition, (key, revision))
        if not row:
            raise HTTPException(404, "找不到该历史版本")
        return row.data

    @app.post("/api/templates/import")
    def parse(filename: str, data: bytes = Depends(read_upload)):
        return parse_template(data, filename)

    @app.post("/api/templates", status_code=201)
    def add(data: TemplateInput, db=Depends(write)):
        return save(db, Template, set_template, None, data)

    @app.put("/api/templates/{key}")
    def change(key: int, data: TemplateInput, db=Depends(write)):
        return save(db, Template, set_template, key, data)
