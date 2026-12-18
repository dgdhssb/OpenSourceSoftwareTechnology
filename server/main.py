import mimetypes
import os
import re
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal
from urllib.parse import quote

from fastapi import Depends, FastAPI, HTTPException, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session

from .assistant import status, generate
from .models import Design, Picture
from .studio import attach_studio
from .materials import file_response, import_file, read_upload
from .models import Base, Block, Collection, Document, Entry, Material, Version
from .render import FORMATS, compose
from .bibliography import metadata, format_ref
from .schemas import ReferenceList
from .schemas import DocInput, EntryInput, LibraryInput, MaterialInput
from .seed import populate
from .service import require, set_collection, set_document, set_entry, snapshot, toggle_trash, touch

# 兼容未注册 .mjs MIME 类型的 Windows，供浏览器加载本地 PDF 工作线程。
mimetypes.add_type("text/javascript", ".mjs")
ROOT = Path(__file__).resolve().parent.parent
Resource = Literal["collections", "entries", "documents", "materials", "templates"]


def create_app(path=None, seed=None):
    target = Path(path or os.getenv("TRACE_DB", ROOT / "data" / "tracewrite.db")).resolve()
    seed = os.getenv("TRACE_SEED", "1") == "1" if seed is None else seed
    engine = create_engine(f"sqlite:///{target.as_posix()}", connect_args={"check_same_thread": False})

    @event.listens_for(engine, "connect")
    def sqlite_setup(conn, _):
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute("PRAGMA busy_timeout=5000")

    def initialize():
        target.parent.mkdir(exist_ok=True, parents=True)
        fresh = not target.exists() or target.stat().st_size == 0
        mode = os.getenv("TRACE_COURSE_DEMO", "1" if path is None else "0")
        if fresh and seed and mode == "1":
            from .workspace import load_workspace
            load_workspace(engine)
        else:
            Base.metadata.create_all(engine)
        if fresh and seed and mode != "1":
            with Session(engine) as db, db.begin():
                populate(db)
                if mode == "lite":
                    from .course_demo import add_course_demo
                    add_course_demo(db)

    @asynccontextmanager
    async def lifespan(_):
        try:
            initialize()
            yield
        finally:
            engine.dispose()

    app = FastAPI(title="溯文 API", version="1.0", lifespan=lifespan)

    @app.exception_handler(RequestValidationError)
    async def validation(_, exc):
        error = exc.errors()[0]
        detail = error["msg"].removeprefix("Value error, ")
        if detail.isascii():
            detail = "请检查必填内容、关联记录和字段长度"
        return JSONResponse({"detail": detail}, status_code=422)

    def read():
        with Session(engine) as db:
            db.connection().exec_driver_sql("BEGIN")
            yield db

    def write():
        # 在读取旧版本之前获得写锁，避免两个窗口同时覆盖彼此的修改。
        with Session(engine) as db:
            db.connection().exec_driver_sql("BEGIN IMMEDIATE")
            yield db
            db.commit()

    @app.get("/api/state")
    def get_state(db=Depends(read)):
        return snapshot(db)

    @app.post("/api/materials")
    def upload(filename: str, data: bytes = Depends(read_upload), db=Depends(write)):
        return import_file(db, filename, data)

    @app.get("/api/materials/{key}/file")
    def download(key: int, db=Depends(read)):
        return file_response(require(db, Material, key))

    @app.get("/api/materials/{key}/sections")
    def read_sections(key: int, db=Depends(read)):
        return require(db, Material, key).sections

    @app.put("/api/materials/{key}")
    def edit_material(key: int, data: MaterialInput, db=Depends(write)):
        obj = require(db, Material, key)
        touch(obj, data.revision)
        obj.title, obj.author = data.title, data.author.strip()
        return {"id": key}

    def save(db, model, setter, key, data):
        obj = require(db, model, key) if key is not None else model()
        if key is not None:
            touch(obj, data.revision)
        setter(db, obj, data)
        return {"id": obj.id, "revision": obj.revision}

    attach_studio(app, read, write, save)
    app.get("/api/ai/status")(status)
    app.post("/api/ai/generate")(generate)

    @app.post("/api/references")
    def references(data: ReferenceList, db=Depends(read)):
        info = metadata(db, data.ids)
        layout = data.layout.model_dump()
        return {
            v.id: format_ref(v, info.get(v.id, {}), layout)
            for v in db.scalars(select(Version).where(Version.id.in_(data.ids)))
        }

    @app.post("/api/collections", status_code=201)
    def add_collection(data: LibraryInput, db=Depends(write)):
        return save(db, Collection, set_collection, None, data)

    @app.put("/api/collections/{key}")
    def edit_collection(key: int, data: LibraryInput, db=Depends(write)):
        return save(db, Collection, set_collection, key, data)

    @app.post("/api/entries", status_code=201)
    def add_entry(data: EntryInput, db=Depends(write)):
        return save(db, Entry, set_entry, None, data)

    @app.put("/api/entries/{key}")
    def edit_entry(key: int, data: EntryInput, db=Depends(write)):
        return save(db, Entry, set_entry, key, data)

    @app.post("/api/documents", status_code=201)
    def add_document(data: DocInput, db=Depends(write)):
        return save(db, Document, set_document, None, data)

    @app.put("/api/documents/{key}")
    def edit_document(key: int, data: DocInput, db=Depends(write)):
        return save(db, Document, set_document, key, data)

    @app.delete("/api/{resource}/{key}")
    def remove(resource: Resource, key: int, revision: int, db=Depends(write)):
        toggle_trash(db, resource, key, revision, False)
        return {"id": key}

    @app.post("/api/{resource}/{key}/restore")
    def restore(resource: Resource, key: int, revision: int, db=Depends(write)):
        toggle_trash(db, resource, key, revision, True)
        return {"id": key}

    def document_view(db, key, revision):
        doc = require(db, Document, key)
        if revision is not None and doc.revision != revision:
            raise HTTPException(409, "文档已被更改，请刷新后重试")
        blocks = list(
            db.scalars(select(Block).where(Block.document_id == key).order_by(Block.position))
        )
        ids = {b.entry_version_id for b in blocks if b.kind == "quote"}
        design = db.get(Design, key)
        if design:
            ids.update(ref for item in design.decorations for ref in item.get("refs", []))
        versions = {v.id: v for v in db.scalars(select(Version).where(Version.id.in_(ids)))}
        return compose(doc.title, blocks, versions, design, metadata(db, ids))

    @app.get("/api/documents/{key}/preview")
    def preview(key: int, revision: int | None = None, db=Depends(read)):
        return document_view(db, key, revision)

    @app.get("/api/documents/{key}/export/{fmt}")
    def export(
        key: int, fmt: Literal["md", "docx", "tex"], revision: int | None = None, db=Depends(read)
    ):
        render, mime = FORMATS[fmt]
        view = document_view(db, key, revision)
        filename = re.sub(r'[\\/:*?"<>|\r\n]', "_", view["title"])[:75] + "." + fmt
        images = {b["meta"].get("image") for b in view["rows"] if b["meta"].get("image")}
        view["pictures"] = {
            p.id: p.data for p in db.scalars(select(Picture).where(Picture.id.in_(images)))
        }
        data = render(view)
        if images and fmt != "docx":
            from .publishing import bundle

            data = bundle(data, fmt, view["pictures"])
            filename += ".zip"
            mime = "application/zip"
        return Response(
            data,
            media_type=mime,
            headers={"Content-Disposition": "attachment; filename*=UTF-8''" + quote(filename)},
        )

    dist = ROOT / "web" / "dist"
    if dist.is_dir():
        app.mount("/", StaticFiles(directory=dist, html=True), name="web")
    return app


app = create_app()
