from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zipfile import ZipFile
import json
import os
import unittest

import httpx
from docx import Document
from docx.oxml.ns import qn
from fastapi.testclient import TestClient
from fastapi import HTTPException
from PIL import Image

from server.main import create_app
from server.assistant import checked, Chapter


class Studio(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.client = TestClient(create_app(Path(temp.name) / "studio.db", seed=True))
        self.api = self.client.__enter__()
        self.addCleanup(self.client.__exit__, None, None, None)

    def state(self):
        return self.api.get("/api/state").json()

    def upload(self, path, raw):
        return self.api.post(
            "/api/" + path,
            content=raw,
            headers={"Content-Type": "application/octet-stream"},
        )

    def test_templates_roundtrip_import_delete(self):
        data = dict(
            name="论文模板",
            sections=["背景", "研究现状"],
            layout=dict(font="楷体", size=14),
            insert=1,
            images=[0, 1],
            hints=["提示", ""],
        )
        self.api.post("/api/templates", json=data).raise_for_status()
        self.api.put(
            "/api/templates/1", json=dict(data, revision=1, name="新版")
        ).raise_for_status()
        self.assertEqual(
            409,
            self.api.put("/api/templates/1", json=dict(data, revision=1)).status_code,
        )
        self.api.delete("/api/templates/1?revision=2").raise_for_status()
        self.assertTrue(self.state()["templates"][0]["deleted_at"])
        self.api.post("/api/templates/1/restore?revision=3").raise_for_status()
        self.assertEqual("新版", self.state()["templates"][0]["name"])
        raw = self.api.get("/api/documents/1/export/docx").content
        r = self.upload("templates/import?filename=test.docx", raw).json()
        self.assertIn("社区协作机制", r["sections"])
        self.assertEqual("宋体", r["layout"]["font"])
        self.assertNotIn("单元测试", str(r))

    def test_image_rich_text_table_and_formats(self):
        buf = BytesIO()
        Image.new("RGB", (40, 30), "royalblue").save(buf, "PNG")
        img = self.upload("pictures", buf.getvalue()).json()["id"]
        self.assertEqual(422, self.upload("pictures", b"broken").status_code)
        self.assertEqual(img, self.upload("pictures", buf.getvalue()).json()["id"])
        rich = {
            "type": "doc",
            "content": [
                {
                    "type": "paragraph",
                    "content": [
                        {
                            "type": "text",
                            "text": "研究",
                            "marks": [
                                {"type": "bold"},
                                {
                                    "type": "textStyle",
                                    "attrs": {
                                        "fontFamily": "楷体",
                                        "fontSize": "16pt",
                                        "color": "#cc0000",
                                        "backgroundColor": "#fff07a",
                                    },
                                },
                            ],
                        },
                        {"type": "text", "text": "内容"},
                    ],
                }
            ],
        }
        table = {
            "type": "doc",
            "content": [
                {
                    "type": "table",
                    "content": [
                        {
                            "type": "tableRow",
                            "content": [
                                {
                                    "type": "tableHeader",
                                    "attrs": {"colspan": 2, "rowspan": 1},
                                    "content": [
                                        {
                                            "type": "paragraph",
                                            "content": [
                                                {"type": "text", "text": "测试数据"}
                                            ],
                                        }
                                    ],
                                }
                            ],
                        }
                    ],
                }
            ],
        }
        payload = dict(
            title="格式验证",
            layout=dict(header="报告", pages=True),
            blocks=[
                dict(
                    kind="paragraph",
                    content="研究内容",
                    meta=dict(rich=rich, refs=[2, 1], generated=True),
                ),
                dict(
                    kind="image",
                    content="样图",
                    meta=dict(image=img, width=55, source="自绘"),
                ),
                dict(kind="table", content="测试数据", meta=dict(rich=table)),
                dict(kind="formula", content="E=mc^2"),
                dict(kind="quote", entry_version_id=2),
            ],
        )
        saved = self.api.post("/api/documents", json=payload)
        saved.raise_for_status()
        url = "/api/documents/" + str(saved.json()["id"])
        view = self.api.get(url + "/preview").json()
        self.assertEqual([1, 2], view["rows"][0]["numbers"])
        self.assertEqual(1, view["rows"][-1]["number"])
        word = Document(BytesIO(self.api.get(url + "/export/docx").content))
        self.assertEqual(1, len(word.inline_shapes))
        self.assertIn("测试数据", word.tables[0].cell(0, 0).text)
        run = word.paragraphs[1].runs[0]
        self.assertTrue(run.bold)
        self.assertEqual("楷体", run._element.rPr.rFonts.get(qn("w:eastAsia")))
        self.assertEqual(16, run.font.size.pt)
        self.assertEqual("CC0000", str(run.font.color.rgb))
        self.assertIn("[1] [2]", word.paragraphs[1].text)
        for ext in ["md", "tex"]:
            with ZipFile(BytesIO(self.api.get(url + "/export/" + ext).content)) as z:
                self.assertIn("images/1.png", z.namelist())
                source = z.read("document." + ext).decode("utf-8-sig")
                self.assertIn("images/1.png", source)
                self.assertIn("研究", source)
                self.assertIn("测试数据", source)

    def test_history_and_transaction_integrity(self):
        doc = self.state()["documents"][0]
        url = "/api/documents/" + str(doc["id"])
        payload = dict(
            revision=doc["revision"],
            title="新版",
            blocks=[dict(kind="paragraph", content="归纳", meta=dict(refs=[1, 2]))],
        )
        self.api.put(url, json=payload).raise_for_status()
        old = self.api.get(url + "/history/1").json()
        self.assertEqual(old["blocks"], doc["blocks"])
        self.assertEqual(old["title"], doc["title"])
        payload["blocks"][0]["meta"]["refs"] = [999]
        self.assertEqual(
            409, self.api.put(url, json=dict(payload, revision=2)).status_code
        )
        self.assertEqual(1, len(self.api.get(url + "/history").json()))
        self.api.put(url, json=dict(old, revision=2)).raise_for_status()
        self.assertEqual(doc["title"], self.api.get(url + "/preview").json()["title"])

    def test_rich_validation(self):
        for meta in [dict(rich={"type": "script"}), dict(image=333), dict(refs=[1, 1])]:
            payload = dict(
                title="验证", blocks=[dict(kind="paragraph", content="测试", meta=meta)]
            )
            self.assertIn(
                self.api.post("/api/documents", json=payload).status_code, (409, 422)
            )

    def test_ai_boundaries_and_sanitized_errors(self):
        payload = dict(action="draft", instruction="正文", sources=["测试材料"])
        self.assertEqual(
            400, self.api.post("/api/ai/generate", json=payload).status_code
        )
        payload["approved"] = True
        with (
            patch.dict(os.environ, TRACE_AI_KEY="dummy"),
            patch("httpx.HTTPTransport.handle_request", autospec=True) as mocked,
        ):

            def respond(d):
                mocked.return_value = httpx.Response(
                    200,
                    json={
                        "choices": [
                            dict(
                                finish_reason="stop", message={"content": json.dumps(d)}
                            )
                        ],
                        "usage": {"total_tokens": 39},
                    },
                )
                return self.api.post("/api/ai/generate", json=payload)

            self.assertEqual(
                502,
                respond({"paragraphs": [{"text": "虚构", "refs": [2]}]}).status_code,
            )
            self.assertEqual(
                502,
                respond(
                    {"paragraphs": [{"text": "虚构 [8]", "refs": [1]}]}
                ).status_code,
            )
            r = respond({"paragraphs": [{"text": "示例", "refs": [1]}]})
            self.assertEqual(39, r.json()["tokens"])
            self.assertNotIn("dummy", r.text)
            payload["action"] = "read"
            r = respond(
                {"text": "摘要", "tags": ["标题"], "excerpts": ["虚构", "测试"]}
            )
            self.assertEqual(["测试"], r.json()["result"]["excerpts"])
            mocked.return_value = httpx.Response(
                400, json={"error": {"code": "Arrearage", "message": "dummy"}}
            )
            r = self.api.post("/api/ai/generate", json=payload)
            self.assertEqual(502, r.status_code)
            self.assertNotIn("dummy", r.text)
            self.assertIn("Arrearage", r.text)

    def test_chapter_assignment_checked_before_preview(self):
        payload = dict(
            action="manuscript",
            approved=True,
            sources=["周一", "12人"],
            chapters=[dict(title="时间", refs=[1]), dict(title="人数", refs=[2])],
        )
        with (
            patch.dict(os.environ, TRACE_AI_KEY="dummy"),
            patch("httpx.HTTPTransport.handle_request", autospec=True) as transport,
        ):

            def run(sections):
                transport.return_value = httpx.Response(
                    200,
                    json={
                        "choices": [
                            dict(
                                finish_reason="stop",
                                message={
                                    "content": json.dumps(dict(sections=sections))
                                },
                            )
                        ]
                    },
                )
                return self.api.post("/api/ai/generate", json=payload)

            p = dict(paragraphs=[dict(text="周一举行", refs=[1])])
            q = dict(paragraphs=[dict(text="共12人", refs=[2])])
            self.assertEqual(502, run([p]).status_code)
            self.assertEqual(502, run([q, p]).status_code)
            self.assertEqual([p, q], run([p, q]).json()["result"]["sections"])
            self.assertEqual(200, run([p, dict(paragraphs=[])]).status_code)
            payload["chapters"][0]["refs"] = [3]
            transport.reset_mock()
            self.assertEqual(422, run([p, q]).status_code)
            transport.assert_not_called()

    def test_merged_cell_outside_grid_is_rejected(self):
        cell = dict(
            type="tableCell", attrs=dict(rowspan=2), content=[dict(type="paragraph")]
        )
        rich = dict(
            type="doc",
            content=[
                dict(type="table", content=[dict(type="tableRow", content=[cell])])
            ],
        )
        body = dict(title="合并校验", blocks=[dict(kind="table", meta=dict(rich=rich))])
        self.assertEqual(422, self.api.post("/api/documents", json=body).status_code)
        cell["attrs"]["rowspan"] = 1
        self.api.post("/api/documents", json=body).raise_for_status()

    def test_sentence_attribution_for_single_and_multiple_chapters(self):
        sources = ["甲为 3.14", "乙为 6.28", "另一节"]
        sentences = [
            dict(text="乙为6.28。", refs=[2]),
            dict(text="甲为3.14。", refs=[1]),
            dict(text="乙是甲的两倍。", refs=[1, 2, 1]),
        ]
        section = {"paragraphs": [dict(sentences=sentences)]}
        result = checked("draft", section, sources)["paragraphs"][0]
        self.assertEqual("乙为6.28。甲为3.14。乙是甲的两倍。", result["text"])
        self.assertEqual([2, 1], result["refs"])
        self.assertEqual([[2], [1], [1, 2]], [s["refs"] for s in result["sentences"]])
        chapters = [Chapter(title="数据", refs=[1, 2]), Chapter(title="讨论", refs=[3])]
        obj = {"sections": [section, {"paragraphs": []}]}
        batch = checked("manuscript", obj, sources, chapters)
        self.assertEqual(result, batch["sections"][0]["paragraphs"][0])
        for invalid in [
            dict(text="无来源", refs=[]),
            dict(text="其他章节", refs=[3]),
            dict(text="手写【1】", refs=[1]),
            dict(text="不存在", refs=[4]),
            dict(text="无效", refs=[True]),
        ]:
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                sentences[1] = invalid
                checked("manuscript", obj, sources, chapters)

    def test_legacy_model_output_cannot_pool_ambiguous_sources(self):
        p = dict(text="记录为“3.14。”再次核对！", refs=[2])
        payload = dict(paragraphs=[p])
        result = checked("draft", payload, ["甲", "乙"])["paragraphs"][0]
        self.assertEqual(
            ["记录为“3.14。”", "再次核对！"], [s["text"] for s in result["sentences"]]
        )
        p["refs"] = [1, 2]
        with self.assertRaises(HTTPException) as error:
            checked("draft", payload, ["甲", "乙"])
        self.assertEqual(502, error.exception.status_code)

    def test_sentence_links_and_version_order_roundtrip(self):
        def mark(n):
            return dict(type="citation", attrs={"versionId": n})

        items = [
            dict(type="text", text="第一句。", marks=[dict(type="bold")]),
            mark(2),
            dict(type="text", text="第二句。"),
            mark(1),
            dict(type="text", text="比较。"),
            mark(2),
            mark(1),
        ]
        rich = dict(type="doc", content=[dict(type="paragraph", content=items)])
        body = dict(
            kind="paragraph",
            content="第一句。第二句。比较。",
            meta=dict(rich=rich, generated=True),
        )
        payload = dict(
            title="逐句标注",
            blocks=[
                body,
                dict(kind="quote", entry_version_id=1),
                dict(kind="paragraph", content="旧稿", meta=dict(refs=[2, 1])),
            ],
        )
        r = self.api.post("/api/documents", json=payload)
        r.raise_for_status()
        url = "/api/documents/" + str(r.json()["id"])
        view = self.api.get(url + "/preview").json()
        self.assertEqual(2, len(view["refs"]))
        self.assertEqual([2, 1], view["rows"][0]["meta"]["refs"])
        self.assertEqual([1, 2], view["rows"][0]["numbers"])
        self.assertEqual(2, view["rows"][1]["number"])
        doc = Document(BytesIO(self.api.get(url + "/export/docx").content))
        self.assertEqual("第一句。[1]第二句。[2]比较。[1][2]", doc.paragraphs[1].text)
        self.assertTrue(doc.paragraphs[1].runs[0].bold)
        self.assertEqual("旧稿 [1] [2]", doc.paragraphs[3].text)
        expected = [1, 2, 1, 2, 2, 1, 2]
        links = doc.element.xpath("//w:hyperlink")
        self.assertEqual(
            [f"TraceRef{i}" for i in expected], [n.get(qn("w:anchor")) for n in links]
        )
        starts = doc.element.xpath("//w:bookmarkStart")
        self.assertEqual(
            ["TraceRef1", "TraceRef2"], [n.get(qn("w:name")) for n in starts]
        )
        for i, node in enumerate(starts, 1):
            self.assertEqual(f"[{i}] {view['refs'][i - 1]}", node.getparent().text)
            self.assertEqual(
                node.get(qn("w:id")),
                node.getparent().xpath("./w:bookmarkEnd")[0].get(qn("w:id")),
            )
        md = self.api.get(url + "/export/md").content.decode("utf-8-sig")
        tex = self.api.get(url + "/export/tex").content.decode("utf-8-sig")
        self.assertIn("**第一句。**[[1]](#tw-ref-1)第二句。[[2]](#tw-ref-2)", md)
        self.assertIn(
            r"\textbf{第一句。}\hyperlink{tw-ref-1}{[1]}第二句。\hyperlink{tw-ref-2}{[2]}",
            tex,
        )
        for i in (1, 2):
            self.assertEqual(1, md.count(f'id="tw-ref-{i}"'))
            self.assertEqual(1, tex.count(r"\hypertarget{tw-ref-" + str(i) + "}"))
            self.assertEqual(expected.count(i), md.count(f"(#tw-ref-{i})"))
            self.assertEqual(
                expected.count(i), tex.count(r"\hyperlink{tw-ref-" + str(i) + "}")
            )
        self.api.put(
            url, json=dict(payload, revision=1, title="修订")
        ).raise_for_status()
        self.assertEqual(
            rich, self.api.get(url + "/history/1").json()["blocks"][0]["meta"]["rich"]
        )

    def test_inline_citation_validation_and_deleted_sources(self):
        marker = dict(type="citation", attrs=dict(versionId=1))
        rich = dict(type="doc", content=[dict(type="paragraph", content=[marker])])
        block = dict(kind="paragraph", meta=dict(rich=rich))

        def save():
            return self.api.post(
                "/api/documents", json=dict(title="验证", blocks=[block])
            ).status_code

        block["kind"] = "heading"
        self.assertEqual(422, save())
        block["kind"] = "paragraph"
        block["meta"]["refs"] = [2]
        self.assertEqual(422, save())
        del block["meta"]["refs"]
        for attrs in [
            dict(versionId=0),
            dict(versionId=True),
            dict(versionId=2, href="bad"),
            {},
        ]:
            marker["attrs"] = attrs
            self.assertEqual(422, save())
        marker["attrs"] = dict(versionId=999)
        self.assertEqual(409, save())
        self.api.delete("/api/entries/1?revision=1").raise_for_status()
        marker["attrs"] = dict(versionId=1)
        self.assertEqual(409, save())

    def test_publication_info_pinned_to_version_and_all_styles(self):
        info = dict(
            kind="journal",
            year="2024",
            journal="材料学报",
            volume="12",
            issue="3",
            pages="8-9",
            doi="10.1000/example",
        )
        source = dict(
            text="正文",
            source_title="中文题名",
            author="作者甲",
            locator="第八页",
            publication=info,
        )
        payload = dict(title="文献", collection_id=1, source=source)
        key = self.api.post("/api/entries", json=payload).json()["id"]

        def latest():
            return next(v for v in self.state()["versions"] if v["entry_id"] == key)

        old = latest()["id"]
        self.assertEqual(info, latest()["publication"])
        info["year"] = "2025"
        self.api.put(
            f"/api/entries/{key}", json=dict(payload, revision=1)
        ).raise_for_status()
        new = latest()["id"]
        self.assertNotEqual(old, new)
        del source["publication"]
        self.api.put(
            f"/api/entries/{key}", json=dict(payload, revision=2)
        ).raise_for_status()
        self.assertEqual(new, latest()["id"])
        for style, needle in [
            ("gb", "中文题名[J]"),
            ("apa", "(2024)"),
            ("ieee", "vol. 12"),
            ("custom", "中文题名 2024"),
        ]:
            layout = dict(refStyle=style, refPattern="{标题} {年份}")
            values = self.api.post(
                "/api/references", json=dict(layout=layout, ids=[old, new])
            ).json()
            self.assertIn(needle, values[str(old)])
            self.assertIn("2025", values[str(new)])
            doc = self.api.post(
                "/api/documents",
                json=dict(
                    layout=layout,
                    title="测试",
                    blocks=[dict(kind="quote", entry_version_id=old)],
                ),
            ).json()
            path = f"/api/documents/{doc['id']}"
            self.assertEqual(
                [values[str(old)]], self.api.get(path + "/preview").json()["refs"]
            )
            docx = Document(BytesIO(self.api.get(path + "/export/docx").content))
            self.assertEqual("[1] " + values[str(old)], docx.paragraphs[-1].text)

    def test_fact_check_only_returns_valid_sentence_positions(self):
        issue = dict(id=1, reason="核对增幅", suggestion="增长约93.22%。")
        self.assertEqual(
            [issue], checked("fact", dict(issues=[issue]), ["原句"])["issues"]
        )
        for issues in [
            [dict(issue, id=0)],
            [dict(issue, id=2)],
            [issue, issue],
            [dict(issue, suggestion="添加[1]")],
            [dict(issue, suggestion="先写一句。再加一句。")],
        ]:
            with self.assertRaises(ValueError):
                checked("fact", dict(issues=issues), ["原句"])

    def test_chart_sentences_keep_separate_data_rows(self):
        rows = [
            {"text": "今年增长。", "refs": [1, 2]},
            {"text": "去年为3亿元。", "refs": [1]},
        ]
        self.assertEqual(
            rows,
            checked("analysis", {"sentences": rows}, ["去年", "今年"])["sentences"],
        )
        with self.assertRaises(ValueError):
            checked("analysis", {"sentences": rows}, ["去年"])

    def test_chart_has_caption_and_clickable_sources(self):
        buf = BytesIO()
        Image.new("RGB", (200, 100), "white").save(buf, "PNG")
        key = self.upload("pictures", buf.getvalue()).json()["id"]
        block = dict(
            kind="image",
            content="研发投入变化",
            meta=dict(image=key, source="测试资料", refs=[2, 1]),
        )
        d = self.api.post(
            "/api/documents",
            json=dict(
                title="图表", blocks=[block, dict(kind="quote", entry_version_id=1)]
            ),
        ).json()
        base = f"/api/documents/{d['id']}/export/"
        doc = Document(BytesIO(self.api.get(base + "docx").content))
        self.assertEqual(1, len(doc.inline_shapes))
        self.assertIn(
            "图 1　研发投入变化　来源：测试资料[1][2]", doc.paragraphs[2].text
        )
        self.assertEqual(
            ["TraceRef1", "TraceRef2", "TraceRef2"],
            [el.get(qn("w:anchor")) for el in doc.element.xpath("//w:hyperlink")],
        )
        for ext, link in (
            ("md", "[[2]](#tw-ref-2)"),
            ("tex", r"\hyperlink{tw-ref-2}{[2]}"),
        ):
            with ZipFile(BytesIO(self.api.get(base + ext).content)) as z:
                text = z.read("document." + ext).decode("utf-8-sig")
                self.assertEqual(2, text.count(link))
                self.assertIn("研发投入变化", text)
