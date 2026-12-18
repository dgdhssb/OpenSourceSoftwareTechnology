"""端到端接口测试。使用独立临时数据库，不修改本地工作区。"""
import codecs
import io
import re
import tempfile
import unittest
from pathlib import Path
from urllib.parse import unquote
from zipfile import ZipFile

from docx import Document
from docx.oxml.ns import qn
from fastapi.testclient import TestClient

from server.main import ROOT, create_app


class Flow(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "test.sqlite"
        self.client = TestClient(create_app(self.path, seed=False))
        self.client.__enter__()
        self.addCleanup(self.client.__exit__, None, None, None)
        self.add("collections", {"name": "实验"})
        self.data = dict(collection_id=1, title="标题", source=dict(
            text="样本一", source_title="材料", locator="第二页", source_ref="资料.pdf"))
        self.add("entries", self.data)
        self.add("entries", {**self.data, "title": "B", "source": {**self.data["source"], "text": "样本二"}})

    def add(self, path, data):
        r = self.client.post("/api/" + path, json=data)
        self.assertEqual(r.status_code, 201, r.text)
        return r.json()["id"]

    def state(self):
        return self.client.get("/api/state").json()

    @staticmethod
    def doc(*ids, **more):
        return dict(title="报告", blocks=[dict(kind="quote", entry_version_id=i) for i in ids], **more)

    def preview(self):
        return self.client.get("/api/documents/1/preview").json()

    def test_order_and_deduplication(self):
        self.add("documents", self.doc(1, 2, 1))
        self.assertEqual([r["number"] for r in self.preview()["rows"]], [1, 2, 1])
        self.client.put("/api/documents/1", json=self.doc(2, 1, 1, revision=1)).raise_for_status()
        self.assertEqual([r["number"] for r in self.preview()["rows"]], [1, 2, 2])
        self.assertEqual(len(self.preview()["refs"]), 2)
        self.assertIn("E002", self.preview()["refs"][0])

    def test_snapshot_and_update_one(self):
        self.add("documents", self.doc(1, 1))
        self.add("documents", self.doc(1))
        self.data["source"]["locator"] = "第九页"
        self.client.put("/api/entries/1", json={**self.data, "revision": 1}).raise_for_status()
        self.assertIn("第二页", self.preview()["refs"][0])
        self.client.put("/api/documents/1", json=self.doc(1, 3, revision=1)).raise_for_status()
        self.assertIn("第九页", self.preview()["refs"][1])
        self.assertIn("第二页", self.preview()["refs"][0])
        self.assertEqual(len(self.state()["versions"]), 3)
        self.assertEqual([r["number"] for r in self.preview()["rows"]], [1, 2])
        self.assertEqual(len(self.state()["documents"]), 2)

    def test_recycle_and_restore(self):
        self.add("documents", self.doc(1))
        res = self.client.delete("/api/collections/1?revision=1")
        self.assertEqual(res.status_code, 409)
        self.client.delete("/api/entries/1?revision=1").raise_for_status()
        self.assertEqual(self.preview()["rows"][0]["text"], "样本一")
        self.client.get("/api/documents/1/export/docx").raise_for_status()
        self.assertEqual(self.client.post("/api/documents", json=self.doc(1)).status_code, 409)
        self.client.post("/api/entries/1/restore?revision=2").raise_for_status()
        self.client.delete("/api/documents/1?revision=1").raise_for_status()
        self.assertEqual(self.client.get("/api/documents/1/preview").status_code, 404)
        self.client.post("/api/documents/1/restore?revision=2").raise_for_status()
        self.assertEqual(len(self.preview()["refs"]), 1)

    def test_invalid_and_stale_save_roll_back(self):
        self.add("documents", self.doc(1))
        for item in (self.doc(999, revision=1), self.doc(2, revision=6)):
            self.assertEqual(self.client.put("/api/documents/1", json=item).status_code, 409)
        self.assertEqual(self.preview()["rows"][0]["text"], "样本一")
        invalid = self.doc(1)
        invalid["blocks"][0]["content"] = "伪造"
        self.assertEqual(self.client.post("/api/documents", json=invalid).status_code, 422)
        self.assertEqual(self.state()["documents"][0]["revision"], 1)

    def test_exports(self):
        text = "中文 & % _ # $ { } \\\n下一段"
        self.data["source"]["text"] = text
        self.client.put("/api/entries/1", json={**self.data, "revision": 1}).raise_for_status()
        item = self.doc(3, 3)
        item["blocks"].insert(0, dict(kind="heading", content="小节"))
        self.add("documents", item)
        base = "/api/documents/1/export/"
        word = Document(io.BytesIO(self.client.get(base + "docx").content))
        strings = [p.text for p in word.paragraphs]
        self.assertEqual(strings.count(text + " [1]"), 2)
        self.assertEqual(strings[-1], "[1] " + self.preview()["refs"][0])
        tex = self.client.get(base + "tex").text
        self.assertIn(r"中文 \& \% \_ \# \$ \{ \} \textbackslash{}\par{}", tex)
        md = self.client.get(base + "md").text
        self.assertIn("## 小节", md)
        for output in [tex, md]:
            self.assertEqual(output.count("[1]"), 3)
            self.assertEqual(output.count("第 2 版"), 1)
            self.assertIn("参考文献", output)

    def test_wps_chinese_export(self):
        item = self.doc(1)
        item["title"] = "实验报告（版本 2）"
        item["blocks"][:0] = [
            dict(kind="heading", heading_level=i, content=f"中文小节 {i}") for i in range(1, 4)
        ] + [dict(kind="paragraph", content="中文、English 和数字 123，比例 95%。")]
        self.add("documents", item)
        base = "/api/documents/1/export/"
        response = self.client.get(base + "docx")
        self.assertIn(item["title"] + ".docx", unquote(response.headers["content-disposition"]))
        with ZipFile(io.BytesIO(response.content)) as archive:
            self.assertIsNone(archive.testzip())
            self.assertIn(item["title"], archive.read("word/document.xml").decode("utf-8"))
            for path in ("fontTable.xml", "styles.xml", "stylesWithEffects.xml", "theme/theme1.xml"):
                xml = archive.read("word/" + path).decode("utf-8")
                self.assertNotIn('"Courier"', xml)
                self.assertNotIn("ＭＳ 明朝", xml)
        doc = Document(io.BytesIO(response.content))
        self.assertEqual(doc.paragraphs[4].text, item["blocks"][3]["content"])
        self.assertEqual(doc.paragraphs[5].text, "样本一 [1]")
        self.assertIn("资料.pdf", doc.paragraphs[-1].text)
        for p in doc.paragraphs:
            fonts = p.style.element.rPr.rFonts
            expected = "黑体" if p.style.name.startswith(("Heading", "Title")) else "宋体"
            self.assertEqual(fonts.get(qn("w:eastAsia")), expected)
            self.assertIsNone(fonts.get(qn("w:eastAsiaTheme")))
            self.assertEqual(p.style.element.rPr.find(qn("w:lang")).get(qn("w:eastAsia")), "zh-CN")
            for run in p.runs:
                self.assertEqual(run._element.rPr.rFonts.get(qn("w:eastAsia")), expected)
        for fmt in ("md", "tex"):
            data = self.client.get(base + fmt).content
            self.assertTrue(data.startswith(codecs.BOM_UTF8))
            self.assertIn("实验报告（版本 2）", data.decode("utf-8-sig"))

    def test_seeding_and_restart(self):
        path = Path(self.tmp.name) / "seed.sqlite"
        for _ in range(2):
            with TestClient(create_app(path, seed=True)) as other:
                state = other.get("/api/state").json()
                self.assertEqual(len(state["documents"]), 5)
                self.assertEqual(len(state["versions"]), 16)
                if (ROOT / "web/dist/index.html").is_file():
                    page = other.get("/")
                    self.assertIn("溯文", page.text)
                    assets = re.findall(r'(?:src|href)="(/assets/[^"]+)"', page.text)
                    self.assertGreaterEqual(len(assets), 2)
                    for asset in assets:
                        other.get(asset).raise_for_status()
