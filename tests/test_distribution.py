"""验证下载版的初始数据与可选的本机配置，测试不读取真实密钥或联网。"""
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from fastapi.testclient import TestClient

import run
from server import assistant
from server.main import create_app


class Distribution(TestCase):
    def test_workspace_includes_papers_templates_versions_and_history(self):
        with TemporaryDirectory() as tmp, patch.dict(os.environ, TRACE_COURSE_DEMO="1"):
            database = Path(tmp) / "完整 课堂工作区.db"
            with TestClient(create_app(database, seed=True)) as client:
                st = client.get("/api/state").json()
                self.assertEqual([len(st[k]) for k in
                                  ("collections", "entries", "versions", "documents", "materials", "templates")],
                                 [6, 53, 55, 16, 29, 1])
                self.assertTrue(all(not item["deleted_at"] for item in st["documents"]))
                self.assertEqual(st["templates"][0]["name"], "研发投入年度对比简报")
                self.assertEqual(len(client.get("/api/documents/16/history").json()), 9)
                self.assertEqual(len(client.get("/api/documents/16/preview").json()["refs"]), 20)
                self.assertIn("第 2 版", client.get("/api/documents/8/preview").json()["refs"][1])
                self.assertIn("第 1 版", client.get("/api/documents/9/preview").json()["refs"][5])
                self.assertTrue(client.get("/api/materials/20/file").content.startswith(b"%PDF-"))
                resp = client.post("/api/collections", json={"name": "下载者自建库", "description": ""})
                self.assertIn(resp.status_code, (200, 201))
            with TestClient(create_app(database, seed=True)) as client:
                st = client.get("/api/state").json()
                self.assertEqual(len(st["collections"]), 7)
                self.assertIn("下载者自建库", [group["name"] for group in st["collections"]])
                self.assertEqual(len(st["documents"]), 16)

    def test_bad_attachment_rolls_back_and_restart_can_try_again(self):
        with TemporaryDirectory() as tmp, patch.dict(os.environ, TRACE_COURSE_DEMO="1"):
            database = Path(tmp) / "校验.db"
            with patch("server.workspace._attachment", side_effect=ValueError("校验失败")):
                with self.assertRaisesRegex(RuntimeError, "课堂数据初始化失败"):
                    with TestClient(create_app(database, seed=True)):
                        self.fail("首次导入不应成功")
            with patch("server.workspace._attachment", side_effect=ValueError("重试")):
                with self.assertRaisesRegex(RuntimeError, "课堂数据初始化失败"):
                    with TestClient(create_app(database, seed=True)):
                        self.fail("重试不应跳过校验")

    def test_course_demo_is_created_once_and_keeps_citation_versions(self):
        with TemporaryDirectory() as tmp, patch.dict(os.environ, TRACE_COURSE_DEMO="lite"):
            database = Path(tmp) / "我的 课程演示.db"
            for _ in range(2):
                with TestClient(create_app(database, seed=True)) as client:
                    state = client.get("/api/state").json()
                    self.assertEqual([len(state[k]) for k in
                                      ("collections", "entries", "documents", "materials", "templates")],
                                     [5, 33, 7, 6, 1])
                    by_title = {doc["title"]: doc["id"] for doc in state["documents"]}
                    archive = by_title["全国研发经费六年摘录（归档）"]
                    comparison = by_title["2024与2025年全国研发投入对比"]
                    old = client.get(f"/api/documents/{archive}/preview").json()["refs"]
                    new = client.get(f"/api/documents/{comparison}/preview").json()["refs"]
                    self.assertEqual((len(old), len(new)), (6, 4))
                    self.assertIn("第 1 版", old[5])
                    self.assertIn("第 2 版", new[1])
                    self.assertIn("第一部分第1段", new[1])
            with TestClient(create_app(Path(tmp) / "empty.db", seed=False)) as client:
                state = client.get("/api/state").json()
                self.assertFalse(any(state.values()))

    def test_local_ai_config_and_environment_priority(self):
        with TemporaryDirectory() as tmp, patch.object(run, "ROOT", Path(tmp)), patch.dict(os.environ):
            for var in ("TRACE_AI_KEY", "TRACE_AI_BASE"):
                os.environ.pop(var, None)
            run.ai_options(False)
            self.assertFalse(assistant.status()["configured"])
            config = Path(tmp) / "data" / "ai.local.json"
            config.parent.mkdir()
            local = dict(base_url="https://local.invalid/v1", api_key="test-file-value")
            config.write_text(json.dumps(local), encoding="utf-8-sig")
            run.ai_options(False)
            self.assertEqual(assistant.endpoint(), local["base_url"])
            self.assertEqual(assistant.key(), local["api_key"])
            self.assertTrue(assistant.status()["configured"])
            self.assertNotIn(local["api_key"], str(assistant.status()))
            os.environ.update(TRACE_AI_BASE="https://env.invalid/v1", TRACE_AI_KEY="test-env-value")
            run.ai_options(False)
            self.assertEqual(assistant.endpoint(), "https://env.invalid/v1")
            self.assertEqual(assistant.key(), "test-env-value")

    def test_prompt_does_not_persist_and_blank_disables_ai(self):
        with TemporaryDirectory() as tmp, patch.object(run, "ROOT", Path(tmp)), \
                patch.dict(os.environ, TRACE_AI_KEY="test-env-value"), \
                patch("sys.stdin.isatty", return_value=True), \
                patch("builtins.input", return_value="https://interactive.invalid/v1"), \
                patch("getpass.getpass", side_effect=["test-session-value", ""]):
            run.ai_options(True)
            self.assertEqual(assistant.key(), "test-session-value")
            self.assertEqual(assistant.endpoint(), "https://interactive.invalid/v1")
            run.ai_options(True)
            self.assertFalse(assistant.status()["configured"])
            self.assertFalse(list(Path(tmp).iterdir()))
