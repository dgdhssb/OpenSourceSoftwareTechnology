"""单机工作区的持久化模型。软删除保留所有已被引用的历史记录。"""

from datetime import datetime, timezone

from sqlalchemy import JSON, ForeignKey, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def now():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


class Base(DeclarativeBase):
    pass


class Item(Base):
    __abstract__ = True
    id: Mapped[int] = mapped_column(primary_key=True)
    deleted_at: Mapped[str | None]
    revision: Mapped[int] = mapped_column(default=1)
    updated_at: Mapped[str] = mapped_column(default=now)


class Collection(Item):
    __tablename__ = "collections"
    name: Mapped[str]
    description: Mapped[str]


class Entry(Item):
    __tablename__ = "entries"
    collection_id: Mapped[int] = mapped_column(ForeignKey("collections.id"), index=True)
    title: Mapped[str]
    current_version_id: Mapped[int | None] = mapped_column(ForeignKey("entry_versions.id"))


class Version(Base):
    __tablename__ = "entry_versions"
    __table_args__ = (UniqueConstraint("entry_id", "version_no"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    entry_id: Mapped[int] = mapped_column(ForeignKey("entries.id"))
    version_no: Mapped[int]
    text: Mapped[str]
    source_title: Mapped[str]
    author: Mapped[str]
    source_ref: Mapped[str]
    locator: Mapped[str]
    created_at: Mapped[str] = mapped_column(default=now)


class Document(Item):
    __tablename__ = "documents"
    title: Mapped[str]


class Block(Base):
    __tablename__ = "document_blocks"
    __table_args__ = (UniqueConstraint("document_id", "position"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id"))
    position: Mapped[int]
    kind: Mapped[str]
    content: Mapped[str]
    heading_level: Mapped[int]
    entry_version_id: Mapped[int | None] = mapped_column(ForeignKey("entry_versions.id"), index=True)


# 扩展数据单独存放。升级已有工作区时无需替换旧表或改写历史正文。
class Material(Item):
    __tablename__ = "materials"
    filename: Mapped[str]
    title: Mapped[str]
    author: Mapped[str]
    kind: Mapped[str]
    size: Mapped[int]
    digest: Mapped[str] = mapped_column(unique=True)
    original: Mapped[bytes] = mapped_column(deferred=True)
    sections: Mapped[list] = mapped_column(JSON, deferred=True)


class PublicationInfo(Base):
    __tablename__ = "publication_info"
    version_id: Mapped[int] = mapped_column(ForeignKey("entry_versions.id"), primary_key=True)
    fields: Mapped[dict] = mapped_column(JSON)


class Annotation(Base):
    __tablename__ = "annotations"
    entry_id: Mapped[int] = mapped_column(ForeignKey("entries.id"), primary_key=True)
    tags: Mapped[list] = mapped_column(JSON)
    note: Mapped[str]
    favorite: Mapped[bool]


class Anchor(Base):
    __tablename__ = "anchors"
    version_id: Mapped[int] = mapped_column(ForeignKey("entry_versions.id"), primary_key=True)
    material_id: Mapped[int] = mapped_column(ForeignKey("materials.id"), index=True)
    page: Mapped[int]
    excerpt: Mapped[str]
    start: Mapped[int]
    rects: Mapped[list] = mapped_column(JSON)


class Edition(Base):
    """按文档和修订号保存排版、结构、引用，历史版本独立于当前文档块。"""

    __tablename__ = "editions"
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id"), primary_key=True)
    revision: Mapped[int] = mapped_column(primary_key=True)
    saved_at: Mapped[str] = mapped_column(default=now)
    data: Mapped[dict] = mapped_column(JSON, deferred=True)


class Picture(Base):
    __tablename__ = "pictures"
    id: Mapped[int] = mapped_column(primary_key=True)
    digest: Mapped[str] = mapped_column(unique=True)
    data: Mapped[bytes] = mapped_column(deferred=True)


class Template(Item):
    __tablename__ = "templates"
    name: Mapped[str]
    config: Mapped[dict] = mapped_column(JSON)


class Design(Base):
    __tablename__ = "designs"
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id"), primary_key=True)
    layout: Mapped[dict] = mapped_column(JSON)
    decorations: Mapped[list] = mapped_column(JSON)
