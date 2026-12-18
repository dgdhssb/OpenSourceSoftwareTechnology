"""本机资料库。按需读取文件，快照只传元数据。"""
import hashlib
import io
import re
from pathlib import Path
from urllib.parse import quote
from zipfile import BadZipFile, ZipFile

from fastapi import HTTPException, Request, Response
from lxml import etree
from sqlalchemy import select

from .models import Material

LIMIT = 30 * 1024 * 1024
TEXT_LIMIT = 2_000_000
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


async def read_upload(request: Request) -> bytes:
    if request.headers.get("content-type", "").split(";")[0] != "application/octet-stream":
        raise HTTPException(415, "请选择本地文件")
    body = bytearray()
    async for part in request.stream():
        if len(body) + len(part) > LIMIT:
            raise HTTPException(413, "单份资料不能超过 30 MB")
        body.extend(part)
    if not body:
        raise HTTPException(422, "文件为空")
    return bytes(body)


def word_text(blob):
    # 只读取正文 XML。忽略外部关系、嵌入内容和宏，避免展开整个压缩包。
    try:
        with ZipFile(io.BytesIO(blob)) as archive:
            with archive.open("word/document.xml") as f:
                data = f.read(12 * 1024 * 1024 + 1)
        if len(data) > 12 * 1024 * 1024:
            raise HTTPException(413, "Word 正文过大，请拆分文件后导入")
        parser = etree.XMLParser(resolve_entities=False, load_dtd=False, no_network=True)
        root = etree.fromstring(data, parser)
        if root.getroottree().docinfo.doctype or root.tag != W + "document":
            raise ValueError()
        return "\n".join("".join(t.text or "" for t in p.iter(W + "t"))
                         for p in root.iter(W + "p"))
    except (BadZipFile, KeyError, OSError, RuntimeError, ValueError, etree.XMLSyntaxError):
        raise HTTPException(422, "无法读取 Word 文档，请另存为未加密的 DOCX 后重试")


def text_sections(kind, blob):
    if kind == "pdf":
        if b"%PDF-" not in blob[:1024] or b"%%EOF" not in blob[-4096:]:
            raise HTTPException(422, "文件不是有效的 PDF，或内容不完整")
        return []
    if kind == "docx":
        text = word_text(blob)
    else:
        if len(blob) > TEXT_LIMIT * 4:
            raise HTTPException(413, "文本过大，请拆分后导入")
        encodings = ("utf-16",) if blob.startswith((b"\xff\xfe", b"\xfe\xff")) else ("utf-8-sig", "gb18030")
        for encoding in encodings:
            try:
                text = blob.decode(encoding)
                break
            except UnicodeError:
                pass
        else:
            raise HTTPException(422, "无法识别文本编码，请转为 UTF-8")
    if len(text) > TEXT_LIMIT:
        raise HTTPException(413, "单份资料最多支持 200 万字符")
    if not text.strip() or re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", text):
        raise HTTPException(422, "没有可读正文，请使用含文字的文件")
    text = text.replace("\r\n", "\n").replace("\r", "\n").strip()
    # 按段落边界分节，避免把 Word 的文本流误标为原始页码。
    sections = []
    start = 0
    while len(text) - start > 3200:
        end = text.rfind("\n", start + 1600, start + 3200) + 1
        end = end or start + 3200
        sections.append(text[start:end])
        start = end
    return sections + [text[start:]]


def import_file(db, filename, data):
    filename = filename.replace("\\", "/").rsplit("/", 1)[-1].strip()
    kind = Path(filename).suffix.lower().lstrip(".")
    if kind not in ("pdf", "docx", "md", "txt") or not 1 <= len(filename) <= 200 or re.search(r"[\x00-\x1f]", filename):
        raise HTTPException(422, "支持 PDF、DOCX、TXT 和 MD，文件名最多 200 个字符")
    digest = hashlib.sha256(data).hexdigest()
    existing = db.scalar(select(Material).where(Material.digest == digest))
    if existing:
        if existing.deleted_at:
            raise HTTPException(409, "同一文件已在回收站，请先恢复")
        return {"id": existing.id, "duplicate": True}
    item = Material(filename=filename, title=Path(filename).stem, author="", digest=digest,
                    kind=kind, size=len(data), original=data, sections=text_sections(kind, data))
    db.add(item)
    db.flush()
    return {"id": item.id, "duplicate": False}


def file_response(material):
    return Response(material.original, media_type="application/octet-stream", headers={
        "Content-Disposition": "attachment; filename*=UTF-8''" + quote(material.filename),
        "X-Content-Type-Options": "nosniff",
    })
