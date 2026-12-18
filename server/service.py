from collections import Counter, defaultdict

from fastapi import HTTPException
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from .models import Anchor, Annotation, Block, Collection, Document, Entry, Material, Version, now
from .bibliography import describe
from .models import Design, Edition, Template, Picture, PublicationInfo
from .schemas import Layout
from .schemas import DocInput, EntryInput, LibraryInput

RESOURCES = {
    "templates": Template,
    "collections": Collection,
    "entries": Entry,
    "documents": Document,
    "materials": Material,
}


def require(db, model, key, *, deleted=False):
    obj = db.get(model, key)
    if not obj or bool(obj.deleted_at) != deleted:
        raise HTTPException(404, "该记录已被移除或不存在，请刷新页面")
    return obj


def touch(item, revision):
    if revision != item.revision:
        raise HTTPException(409, "内容已在其他窗口修改，请保留本次编辑后刷新页面")
    item.revision += 1
    item.updated_at = now()


def set_collection(db: Session, obj: Collection, data: LibraryInput):
    same = db.scalar(
        select(Collection).where(
            Collection.name == data.name, Collection.deleted_at.is_(None), Collection.id != obj.id
        )
    )
    if same:
        raise HTTPException(409, "已存在同名语料库")
    obj.name, obj.description = data.name, data.description.strip()
    db.add(obj)
    db.flush()


def set_entry(db: Session, obj: Entry, data: EntryInput):
    require(db, Collection, data.collection_id)
    obj.title, obj.collection_id = data.title, data.collection_id
    db.add(obj)
    db.flush()
    old = db.get(Version, obj.current_version_id) if obj.current_version_id else None
    if data.notes is not None:
        db.merge(Annotation(entry_id=obj.id, **data.notes.model_dump()))
    previous = db.get(Anchor, old.id) if old else None
    origin = None
    if previous and ("origin" not in data.model_fields_set or data.origin is not None):
        origin = {k: v for k, v in record(previous).items() if k != "version_id"}
        if data.origin and data.origin.model_dump(mode="json") != origin:
            raise HTTPException(409, "无法更换初始摘录位置，请从原文重新摘录")
    elif data.origin is not None:
        if old:
            raise HTTPException(409, "请从阅读器创建新摘录")
        clip = data.origin
        material = require(db, Material, clip.material_id)
        if material.kind != "pdf":
            if clip.page > len(material.sections):
                raise HTTPException(422, "资料中没有该节")
            # 浏览器按 UTF-16 代码单元记录选区，在含表情符号的段落中也要准确还原。
            section = material.sections[clip.page - 1].encode("utf-16-le")
            if not section[clip.start * 2 :].startswith(clip.excerpt.encode("utf-16-le")):
                raise HTTPException(422, "所选原文与资料不符，请重新选择")
        origin = clip.model_dump(mode="json")
    fields = data.source.model_dump(exclude={"publication"})
    previous_info = db.get(PublicationInfo, old.id) if old else None
    old_fields = previous_info.fields if previous_info else {}
    info = old_fields
    if "publication" in data.source.model_fields_set:
        info = (
            data.source.publication.model_dump(exclude_defaults=True) if data.source.publication else {}
        )
    if (
        old
        and info == old_fields
        and bool(previous) == bool(origin)
        and all(getattr(old, k) == val for k, val in fields.items())
    ):
        return
    version = Version(entry_id=obj.id, version_no=old.version_no + 1 if old else 1, **fields)
    db.add(version)
    db.flush()
    obj.current_version_id = version.id
    if info:
        db.add(PublicationInfo(version_id=version.id, fields=info))
    if origin:
        db.add(Anchor(version_id=version.id, **origin))
    db.flush()


def set_template(db, obj, data):
    obj.name = data.name
    obj.config = data.model_dump(exclude={"name", "revision"})
    db.add(obj)
    db.flush()


def view_blocks(blocks, design):
    result = []
    for i, b in enumerate(blocks):
        item = {k: getattr(b, k) for k in ("kind", "content", "heading_level", "entry_version_id")}
        item["meta"] = design.decorations[i] if design and i < len(design.decorations) else {}
        result.append(item)
    return result


def set_document(db: Session, obj: Document, data: DocInput):
    past = []
    if obj.id:
        style = db.get(Design, obj.id)
        old = list(
            db.scalars(select(Block).where(Block.document_id == obj.id).order_by(Block.position))
        )
        past = view_blocks(old, style)
        db.add(
            Edition(
                document_id=obj.id,
                revision=obj.revision - 1,
                data={
                    "title": obj.title,
                    "blocks": past,
                    "layout": style.layout if style else Layout().model_dump(),
                },
            )
        )
        db.flush()
        obsolete = (
            select(Edition.revision)
            .where(Edition.document_id == obj.id)
            .order_by(Edition.revision.desc())
            .offset(30)
        )
        db.execute(delete(Edition).where(Edition.document_id == obj.id, Edition.revision.in_(obsolete)))
        for b in old:
            db.expunge(b)
    obj.title = data.title
    db.add(obj)
    db.flush()
    # 仅允许保留原来已引用的已删除语料，不能借助手工构造的请求新增引用。
    old_counts = Counter(
        v
        for b in past
        for v in ([b["entry_version_id"]] if b["entry_version_id"] else b["meta"].get("refs", []))
    )
    refs = Counter(
        v for b in data.blocks for v in ([b.entry_version_id] if b.entry_version_id else b.meta.refs)
    )
    images = {b.meta.image for b in data.blocks if b.meta.image}
    if images and images != set(db.scalars(select(Picture.id).where(Picture.id.in_(images)))):
        raise HTTPException(422, "插图不存在")
    if refs:
        targets = dict(
            db.execute(
                select(Version.id, Entry.deleted_at)
                .join(Entry, Entry.id == Version.entry_id)
                .where(Version.id.in_(refs))
            ).all()
        )
        for key, count in refs.items():
            if key not in targets or (targets[key] and count > old_counts[key]):
                raise HTTPException(409, "无法新增对已删除或不存在语料的引用")
    db.execute(delete(Block).where(Block.document_id == obj.id))
    db.add_all(
        Block(document_id=obj.id, position=i, **b.model_dump(exclude={"meta"}))
        for i, b in enumerate(data.blocks)
    )
    db.merge(
        Design(
            document_id=obj.id,
            layout=data.layout.model_dump(),
            decorations=[
                b.meta.model_dump(exclude_none=True, exclude_defaults=True) for b in data.blocks
            ],
        )
    )
    db.flush()


def toggle_trash(db, resource, key, revision, restore):
    model = RESOURCES[resource]
    obj = require(db, model, key, deleted=restore)
    touch(obj, revision)
    if model is Collection:
        if restore:
            set_collection(db, obj, LibraryInput(name=obj.name, description=obj.description))
        elif db.scalar(select(Entry.id).where(Entry.collection_id == key, Entry.deleted_at.is_(None))):
            raise HTTPException(409, "请先移走或删除该库中的所有语料")
    if restore and model is Entry and db.get(Collection, obj.collection_id).deleted_at:
        raise HTTPException(409, "请先恢复这条语料所属的语料库")
    obj.deleted_at = None if restore else now()


def record(obj):
    return {col.name: getattr(obj, col.name) for col in obj.__table__.columns}


def snapshot(db):
    """一次返回小型本地工作区，各页面使用同一个版本和引用关系快照。"""
    groups = defaultdict(list)
    for b in db.scalars(select(Block).order_by(Block.document_id, Block.position)):
        groups[b.document_id].append(b)
    designs = {s.document_id: s for s in db.scalars(select(Design))}
    publications = {p.version_id: p.fields for p in db.scalars(select(PublicationInfo))}
    notes = {
        n.entry_id: dict(tags=n.tags, favorite=n.favorite, note=n.note)
        for n in db.scalars(select(Annotation))
    }
    anchors = {
        a.version_id: {k: v for k, v in record(a).items() if k != "version_id"}
        for a in db.scalars(select(Anchor))
    }
    return {
        "materials": [
            {
                k: getattr(m, k)
                for k in (
                    "id",
                    "title",
                    "author",
                    "kind",
                    "filename",
                    "size",
                    "revision",
                    "updated_at",
                    "deleted_at",
                )
            }
            for m in db.scalars(select(Material).order_by(Material.updated_at.desc()))
        ],
        "collections": [record(c) for c in db.scalars(select(Collection).order_by(Collection.id))],
        "entries": [
            dict(record(e), notes=notes.get(e.id, dict(tags=[], favorite=False, note="")))
            for e in db.scalars(select(Entry).order_by(Entry.updated_at.desc()))
        ],
        "versions": [
            dict(
                record(v),
                citation=describe(v),
                origin=anchors.get(v.id),
                publication=publications.get(v.id, {}),
            )
            for v in db.scalars(select(Version).order_by(Version.id.desc()))
        ],
        "templates": [dict(record(t)) for t in db.scalars(select(Template).order_by(Template.id))],
        "documents": [
            dict(
                record(d),
                blocks=view_blocks(groups[d.id], designs.get(d.id)),
                layout=designs[d.id].layout if d.id in designs else Layout().model_dump(),
            )
            for d in db.scalars(select(Document).order_by(Document.updated_at.desc()))
        ],
    }
