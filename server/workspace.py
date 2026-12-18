"""从课程工作区的可审阅数据文件初始化 SQLite，已有工作区不重复填充。"""
from hashlib import sha256
import json
from pathlib import Path

from .models import Base

SOURCE = Path(__file__).resolve().parents[1] / "examples" / "workspace"


def _attachment(row, folder, picture=False):
    ext = "png" if picture else row["kind"]
    if ext not in ("pdf", "txt", "png"):
        raise ValueError("工作区原件类型不正确")
    prefix = "picture" if picture else "material"
    path = folder / "files" / f"{prefix}-{row['id']:02d}.{ext}"
    content = path.read_bytes()
    if len(content) != row.get("size", len(content)) or sha256(content).hexdigest() != row["digest"]:
        raise ValueError(f"工作区文件校验失败：{path.name}")
    return content


def load_workspace(engine, folder=None):
    folder = SOURCE if folder is None else Path(folder)
    try:
        with engine.begin() as conn:
            # SQLite 默认不会为建表自动开启事务。显式加写锁后再次检查，避免两个进程重复导入。
            conn.exec_driver_sql("BEGIN IMMEDIATE")
            if conn.exec_driver_sql("SELECT 1 FROM sqlite_master WHERE type='table' LIMIT 1").first():
                return
            source = json.loads((folder / "records.json").read_text("utf-8"))
            tables = source["tables"]
            if source["format"] != 1 or set(tables) != set(Base.metadata.tables):
                raise ValueError("工作区格式和程序版本不匹配")
            Base.metadata.create_all(conn)
            # 条目指向当前版本，版本也指向条目，整个快照写完后统一检查外键。
            conn.exec_driver_sql("PRAGMA defer_foreign_keys=ON")
            for name, table in Base.metadata.tables.items():
                records = tables[name]
                if name in ("materials", "pictures"):
                    for row in records:
                        picture = name == "pictures"
                        blob = _attachment(row, folder, picture)
                        column = "data" if picture else "original"
                        conn.execute(table.insert(), {**row, column: blob})
                elif records:
                    conn.execute(table.insert(), records)
            if conn.exec_driver_sql("PRAGMA foreign_key_check").first():
                raise ValueError("工作区的引用关系不完整")
    except (OSError, ValueError, TypeError, KeyError) as exc:
        raise RuntimeError("课堂数据初始化失败，请完整解压 examples/workspace 后重试。") from exc
