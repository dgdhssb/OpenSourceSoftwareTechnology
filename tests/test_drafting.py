"""引用范围仅作用于确认过的本次选材，测试不向云端发请求。"""

import json
import os
import unittest
from unittest.mock import patch

import httpx
from fastapi import HTTPException
from pydantic import ValidationError

from server.assistant import Task, generate, split_sentences
from server.drafting import Chapter, review_result


class Scopes(unittest.TestCase):
    def setUp(self):
        self.strict = Chapter(title="第一章", mode="strict", refs=[1])
        self.extra = Chapter(
            title="第二章", mode="expand", refs=[2], extra=[1, 3], limit=1
        )

    def simulate(self, obj, chapters, action="draft", sources=None, previous=None):
        task = Task(
            action=action,
            approved=True,
            chapters=chapters,
            sources=["甲", "乙", "丙"] if sources is None else sources,
            previous=previous,
        )
        self.calls = []

        def provider(_, req):
            self.calls.append(json.loads(req.content))
            response = obj if isinstance(obj, str) else json.dumps(obj)
            return httpx.Response(
                200,
                json={
                    "choices": [
                        {"finish_reason": "stop", "message": {"content": response}}
                    ]
                },
            )

        with (
            patch.dict(os.environ, TRACE_AI_KEY="offline"),
            patch("httpx.HTTPTransport.handle_request", provider),
        ):
            return generate(task)["result"]

    def test_strict_does_not_forward_unassigned_candidates(self):
        for chapter in [
            self.strict,
            self.strict.model_copy(update={"extra": [2, 3]}),
            self.extra.model_copy(update={"extra": [1, 2, 3]}),
            self.extra.model_copy(update={"extra": [1, 4]}),
        ]:
            with self.assertRaises(HTTPException) as caught:
                self.simulate({}, [chapter])
            self.assertEqual(caught.exception.status_code, 422)
            self.assertFalse(self.calls)
        with self.assertRaises(ValidationError):
            Chapter(title="错误", refs=[True], mode="strict")

    def test_strict_keeps_paragraphs_with_invalid_siblings(self):
        data = {
            "paragraphs": [
                {
                    "sentences": [
                        {"text": "起始值3.14。", "refs": ["1"]},
                        {"text": "越界[7]。", "refs": [7]},
                        {"text": "无出处。"},
                        {"text": "更正后的值【1】。", "refs": "[1]"},
                        {"text": "请核对。", "refs": [1, False, 0]},
                        None,
                    ]
                },
                {"text": "另一段。", "refs": [1]},
            ]
        }
        r = self.simulate(data, [self.strict], sources=["甲"])
        self.assertEqual(1, r["skipped"])
        self.assertEqual(2, len(r["paragraphs"]))
        lines = r["paragraphs"][0]["sentences"]
        self.assertEqual([[1], [], [], [1], [1]], [s["refs"] for s in lines])
        self.assertEqual(
            [False, True, False, False, True], [bool(s["issues"]) for s in lines]
        )
        self.assertEqual("更正后的值。", lines[3]["text"])
        self.assertEqual(len(self.calls), 1)
        self.assertIn("只能引用本节", self.calls[0]["messages"][0]["content"])
        self.assertEqual(
            len(json.loads(self.calls[0]["messages"][1]["content"])["materials"]), 1
        )

    def test_cited_and_uncited_sentences_can_coexist_in_all_drafting_actions(self):
        lines = [
            {"text": "先比较两种建模思路。", "refs": []},
            {"text": "模型在路网上聚合邻域特征。", "refs": [1]},
            "接下来讨论预测时长。",
        ]
        paragraph = {"sentences": lines}
        for action, chapter in [("draft", self.strict), ("manuscript", self.extra)]:
            lines[1]["refs"] = chapter.refs
            data = {"paragraphs": [paragraph]}
            if action == "manuscript":
                data = {"sections": [data]}
            result = self.simulate(
                data, [chapter], action, sources=["甲"] if action == "draft" else None
            )
            if action == "manuscript":
                result = result["sections"][0]
            got = result["paragraphs"][0]["sentences"]
            self.assertEqual([[], chapter.refs, []], [s["refs"] for s in got])
            self.assertTrue(all(not s["issues"] for s in got))
            prompt = self.calls[0]["messages"][0]["content"]
            self.assertIn("可不引用", prompt)
            self.assertNotIn("每个句子须有直接依据", prompt)
        result = self.simulate(lines[0], [self.strict], "redraft", sources=["甲"])
        self.assertEqual([], result["paragraphs"][0]["sentences"][0]["issues"])

    def test_empty_refs_do_not_hide_conflicting_numbers(self):
        data = {"sentences": [
            {"text": "不明编号[2]。", "refs": []},
            {"text": "格式异常。", "refs": ["未知"]},
            {"text": "超出范围。", "refs": [5]},
        ]}
        got = self.simulate(data, [self.strict], sources=["甲"])
        lines = got["paragraphs"][0]["sentences"]
        self.assertTrue(all(not s["refs"] and s["issues"] for s in lines))

    def test_batch_reorders_by_index_and_enforces_distinct_cap_per_section(self):
        rows = [
            {
                "index": 2,
                "paragraphs": [
                    {
                        "sentences": [
                            {"text": "主数据。", "refs": [2]},
                            {
                                "text": "对照。",
                                "refs": [3, 3],
                                "reasons": {"3": "用来比较基期"},
                            },
                            {"text": "再次比较。", "refs": [2, 3]},
                            {"text": "超限。", "refs": [1, 2]},
                        ]
                    }
                ],
            },
            {"index": 1, "paragraphs": [{"text": "跨节。", "refs": [2]}]},
        ]
        r = self.simulate({"sections": rows}, [self.strict, self.extra], "manuscript")
        first, second = [s["paragraphs"][0]["sentences"] for s in r["sections"]]
        self.assertEqual([], first[0]["refs"])
        self.assertTrue(first[0]["issues"])
        self.assertEqual([[2], [3], [2, 3], [2]], [s["refs"] for s in second])
        self.assertEqual({"3": "用来比较基期"}, second[1]["reasons"])
        self.assertIn("上限", second[-1]["issues"][0])
        sent = json.loads(self.calls[0]["messages"][1]["content"])["chapters"]
        self.assertEqual([[], [1, 3]], [c["extra"] for c in sent])
        rows[0]["index"] = "2"
        result = self.simulate(
            {"sections": rows[:1]}, [self.strict, self.extra], "manuscript"
        )
        self.assertEqual(1, result["sections"][0]["skipped"])
        self.assertEqual(second, result["sections"][1]["paragraphs"][0]["sentences"])

    def test_ambiguous_sources_become_reviewable_text(self):
        r = review_result(
            "draft",
            {"sentences": [{"text": "第一句。第二句。", "refs": [1, 2]}]},
            [self.extra],
            split_sentences,
        )
        lines = r["paragraphs"][0]["sentences"]
        self.assertEqual(2, len(lines))
        self.assertTrue(all(not s["refs"] and s["issues"] for s in lines))

    def test_no_refs_draft_can_use_text_but_not_fake_citations(self):
        c = Chapter(title="展望", mode="none", refs=[], position=4)
        previous = [
            {"position": 1, "title": "投入", "text": "增速放缓。", "pending": False}
        ]
        r = self.simulate(
            {
                "paragraphs": [
                    {
                        "sentences": [
                            {"text": "综合前文[1]，值得关注。", "refs": [1]},
                            {"text": "建议跟踪投入质量。"},
                        ]
                    }
                ]
            },
            [c],
            sources=[],
            previous=previous,
        )
        lines = r["paragraphs"][0]["sentences"]
        self.assertEqual("综合前文，值得关注。", lines[0]["text"])
        self.assertTrue(all(not l["refs"] and not l["issues"] for l in lines))
        prompts = self.calls[0]["messages"]
        sent = json.loads(prompts[1]["content"])
        self.assertEqual([], sent["materials"])
        self.assertEqual(previous, sent["previous"])
        self.assertIn("无需引用", prompts[0]["content"])
        self.assertIn("前文", prompts[0]["content"])
        self.assertEqual(4, sent["chapters"][0]["position"])
        single = self.simulate({"text": "保持投入。"}, [c], "redraft", sources=[])
        self.assertFalse(single["paragraphs"][0]["sentences"][0]["refs"])
        self.assertNotIn(
            "previous", json.loads(self.calls[0]["messages"][1]["content"])
        )

    def test_unreferenced_plan_and_batch(self):
        c = Chapter(title="展望", mode="none", refs=[], position=3)
        result = self.simulate(
            {"sections": [{"title": "展望", "hint": "归纳", "refs": []}]},
            [],
            "plan",
            sources=[],
        )
        self.assertEqual([], result["sections"][0]["refs"])
        obj = {
            "sections": [
                {"index": 1, "text": "甲。", "refs": [1]},
                {"index": 2, "text": "总结【1】。", "refs": [1]},
            ]
        }
        rows = self.simulate(
            obj,
            [self.strict.model_copy(update={"position": 1}), c],
            "manuscript",
            ["甲"],
            [{"position": 2, "title": "分析", "text": "此前内容。"}],
        )["sections"]
        a, b = [r["paragraphs"][0]["sentences"][0] for r in rows]
        self.assertEqual([1], a["refs"])
        self.assertEqual(("总结。", []), (b["text"], b["refs"]))
        result = self.simulate(
            obj, [c.model_copy(update={"position": 1}), c], "manuscript", [], []
        )
        self.assertTrue(
            all(
                not r["paragraphs"][0]["sentences"][0]["refs"]
                for r in result["sections"]
            )
        )

    def test_previous_cannot_supply_a_reference_or_include_future_chapters(self):
        c = Chapter(title="总结", mode="none", refs=[], position=2)
        for chapter, src, previous in [
            (c.model_copy(update={"refs": [1]}), ["甲"], []),
            (c.model_copy(update={"mode": "strict"}), [], []),
            (c.model_copy(update={"mode": "expand", "limit": 1}), [], []),
            (c, [], [{"position": 2, "title": "本节", "text": "当前正文"}]),
            (c, [], [{"position": 3, "title": "下一节", "text": "未来正文"}]),
            (c, [], [{"position": 1, "title": "超过上限", "text": "字" * 60000}]),
        ]:
            with self.assertRaises(HTTPException):
                self.simulate({}, [chapter], sources=src, previous=previous)
            self.assertFalse(self.calls)

    def test_previous_does_not_change_strict_sources(self):
        c = self.strict.model_copy(update={"position": 2})
        previous = [
            {"position": 1, "title": "背景", "text": "先前段落不计入可选材料。"}
        ]
        r = self.simulate(
            {"text": "提到前文。", "refs": [1, 2]},
            [c],
            sources=["甲"],
            previous=previous,
        )
        line = r["paragraphs"][0]["sentences"][0]
        self.assertEqual([1], line["refs"])
        self.assertTrue(line["issues"])
        plan = self.simulate(
            {"sections": [{"title": "展望", "refs": [1]}]}, [], "plan", sources=[]
        )
        self.assertFalse(plan["sections"][0]["refs"])

    def test_redraft_is_exactly_one_sentence(self):
        r = self.simulate({"text": "重写一句。", "refs": [2]}, [self.extra], "redraft")
        self.assertEqual([2], r["paragraphs"][0]["sentences"][0]["refs"])
        for obj in [{}, {"text": "第一句。第二句。", "refs": [2]}, '{"incomplete"']:
            with self.assertRaises(HTTPException) as caught:
                self.simulate(obj, [self.extra], "redraft")
            self.assertEqual(502, caught.exception.status_code)
