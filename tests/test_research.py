"""资料导入、出处记录、笔记分离与新版兼容。所有测试都使用临时目录。"""
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
import sqlite3
import unittest

from docx import Document
from fastapi.testclient import TestClient

from server.main import create_app


class Research(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "资料.sqlite"
        client = TestClient(create_app(self.path, seed=False))
        self.api = client.__enter__()
        self.addCleanup(client.__exit__, None, None, None)
        self.api.post("/api/collections", json={"name": "阅读笔记"}).raise_for_status()

    def upload(self, filename, data):
        return self.api.post("/api/materials", params={"filename": filename}, content=data,
                             headers={"Content-Type": "application/octet-stream"})

    def state(self):
        return self.api.get("/api/state").json()

    def sample(self):
        self.upload("样本.txt", "📖 记录来自现场。".encode()).raise_for_status()
        return dict(title="观察", collection_id=1,
                    source=dict(text="来自现场", source_title="样本", locator="第 1 节",
                                author="李同学", source_ref="样本.txt"),
                    origin=dict(material_id=1, page=1, start=5, excerpt="来自现场"))

    def test_encoding_docx_and_long_sections(self):
        for i, enc in enumerate(["utf-8-sig", "utf-16", "gb18030"], 1):
            raw = ("中文测试\r\n" + "段落" * 2000).encode(enc)
            result = self.upload(f"试读{i}.md", raw).json()
            url = f"/api/materials/{result['id']}"
            sections = self.api.get(url + "/sections").json()
            self.assertEqual(2, len(sections))
            self.assertEqual("中文测试\n" + "段落" * 2000, "".join(sections))
            self.assertEqual(raw, self.api.get(url + "/file").content)
        doc = Document()
        doc.add_paragraph("文档正文")
        doc.add_table(1, 1).cell(0, 0).text = "表格文字"
        stream = BytesIO()
        doc.save(stream)
        self.upload("原件.docx", stream.getvalue()).raise_for_status()
        self.assertEqual(["文档正文\n表格文字"], self.api.get("/api/materials/4/sections").json())
        self.assertNotIn("original", self.state()["materials"][0])
        self.assertNotIn("sections", self.state()["materials"][0])

    def test_duplicate_edit_trash_restore(self):
        raw = "中文测试".encode()
        self.upload("样本.txt", raw).raise_for_status()
        self.assertEqual({"id": 1, "duplicate": True}, self.upload("副本.txt", raw).json())
        url = "/api/materials/1"
        self.api.put(url, json=dict(title="研究记录", author="陈同学", revision=1)).raise_for_status()
        self.assertEqual(409, self.api.delete(url + "?revision=1").status_code)
        self.api.delete(url + "?revision=2").raise_for_status()
        self.assertEqual(404, self.api.get(url + "/file").status_code)
        self.assertEqual(409, self.upload("副本.txt", raw).status_code)
        self.api.post(url + "/restore?revision=3").raise_for_status()
        self.assertEqual("陈同学", self.state()["materials"][0]["author"])
        self.assertEqual(raw, self.api.get(url + "/file").content)

    def test_reject_bad_files_and_bad_anchor(self):
        for name, data in [("a.exe", b"abc"), ("a.pdf", b"broken"),
                           ("a.docx", b"broken"), ("a.txt", b""), ("a.md", b"x\0")]:
            self.assertEqual(422, self.upload(name, data).status_code)
        payload = self.sample()
        for field in ({"page": 2}, {"start": 4}, {"excerpt": "改写"}):
            bad = dict(payload, origin={**payload["origin"], **field})
            self.assertEqual(422, self.api.post("/api/entries", json=bad).status_code)
        self.assertEqual([], self.state()["entries"])

    def test_notes_do_not_change_quotes_or_export(self):
        payload = self.sample()
        self.api.post("/api/entries", json=payload).raise_for_status()
        self.api.post("/api/documents", json=dict(title="现场记录", blocks=[
            dict(kind="quote", entry_version_id=1)])).raise_for_status()
        payload.pop("origin")
        payload["notes"] = dict(note="个人解读", favorite=True, tags=["实地", "实地"])
        self.api.put("/api/entries/1", json=dict(payload, revision=1)).raise_for_status()
        s = self.state()
        self.assertEqual(1, len(s["versions"]))
        self.assertEqual(["实地"], s["entries"][0]["notes"]["tags"])
        self.assertTrue(s["entries"][0]["notes"]["favorite"])
        payload["source"]["text"] = "改写后的语料"
        self.api.put("/api/entries/1", json=dict(payload, revision=2)).raise_for_status()
        self.api.put("/api/entries/1", json=dict(payload, revision=3, origin=None)).raise_for_status()
        latest, second, first = self.state()["versions"]
        self.assertIsNone(latest["origin"])
        self.assertEqual(second["origin"], first["origin"])
        self.assertEqual("来自现场", first["origin"]["excerpt"])
        self.api.delete("/api/materials/1?revision=1").raise_for_status()
        raw = self.api.get("/api/documents/1/export/docx").content
        text = "\n".join(p.text for p in Document(BytesIO(raw)).paragraphs)
        self.assertIn("来自现场", text)
        self.assertIn("样本.txt", text)
        self.assertNotIn("个人解读", text)
        self.assertNotIn("改写后的语料", text)

    def test_pdf_rectangles(self):
        # 接口测试仅验证页码和相对坐标。真正的 PDF 排版由浏览器渲染。
        self.upload("课程.pdf", b"%PDF-1.5\n%%EOF").raise_for_status()
        origin = dict(material_id=1, excerpt="课程", page=12, rects=[[.1, .2, .35, .05]])
        payload = dict(origin=origin, collection_id=1, title="课程摘录",
                       source=dict(text="课程", source_title="课程.pdf", locator="第 12 页"))
        self.api.post("/api/entries", json=payload).raise_for_status()
        self.assertEqual(dict(origin, start=0), self.state()["versions"][0]["origin"])
        origin["rects"][0][0] = -1
        self.assertEqual(422, self.api.post("/api/entries", json=payload).status_code)

    def test_old_database_upgrade(self):
        db = self.path.with_name("old.sqlite")
        with TestClient(create_app(db, seed=True)) as api:
            original = api.get("/api/state").json()
        # 在一次性的示例库内还原旧表结构，再检查新版启动后的结果。
        conn = sqlite3.connect(db)
        try:
            conn.executescript("DROP TABLE anchors; DROP TABLE annotations; DROP TABLE materials;")
        finally:
            conn.close()
        with TestClient(create_app(db, seed=True)) as api:
            self.assertEqual(original, api.get("/api/state").json())
