"""Unit + integration tests for cet6_skill (stdlib unittest, no deps)."""
import json
import os
import tempfile
import unittest
import urllib.request
from pathlib import Path

from cet6_skill.api import serve
from cet6_skill.config import Config
import cet6_skill.generator as genmod
from cet6_skill.generator import generate, search_prediction
from cet6_skill.llm import LLMError, build_llm, extract_answers
from cet6_skill.models import SECTION_ORDER
from cet6_skill.pipeline import run
from cet6_skill.prompts import section_prompt
from cet6_skill.renderer import render
from cet6_skill.storage import make_exam_id, status, store
from cet6_skill.validator import annotate, clean_to_json, validate

DEMO = json.loads((Path(__file__).resolve().parents[1] / "cet6_skill" / "assets" / "demo_exam.json").read_text(encoding="utf-8"))


def mock_config(tmp=None):
    return Config(llm_provider="mock", db_path=str((tmp or Path(tempfile.mkdtemp())) / "exams.db"), max_retries=2)


class TestValidator(unittest.TestCase):
    def test_demo_valid(self):
        errors, _ = validate(DEMO)
        self.assertEqual(errors, [], errors)

    def test_answer_leak_rejected(self):
        bad = json.loads(json.dumps(DEMO))
        bad["careful_reading"][0]["questions"][0]["answer"] = "B"
        errors, _ = validate(bad)
        self.assertTrue(any("answer" in e for e in errors), errors)

    def test_clean_to_json_from_fence(self):
        raw = "Here:\n```json\n" + json.dumps({"a": 1}) + "\n```\nDone."
        self.assertEqual(clean_to_json(raw), {"a": 1})

    def test_wrong_question_count(self):
        bad = json.loads(json.dumps(DEMO))
        bad["careful_reading"][0]["questions"].pop()
        errors, _ = validate(bad)
        self.assertTrue(any("exactly 5 questions" in e for e in errors), errors)


class TestGeneration(unittest.TestCase):
    def test_mock_generate_passes_validation(self):
        dto = generate(mock_config(), topic="人工智能", topic_source="user")
        self.assertEqual(dto["validation"]["status"], "pass", dto["validation"]["errors"])
        self.assertEqual(len(dto["careful_reading"]), 2)
        self.assertEqual(len(dto["answer_key"]["word_bank"]), 10)

    def test_extract_answers_no_leak(self):
        llm = build_llm(Config(llm_provider="mock"))
        from cet6_skill.models import make_blank_dto
        dto = make_blank_dto("t", "topic", "user", [{"title": "t", "summary": "s", "url": "u", "date": "2026-11-27"}])
        for sec in SECTION_ORDER:
            raw = llm.complete(section_prompt(sec, "x", "y"))
            extract_answers(sec, clean_to_json(raw), dto)
        errors, _ = validate(dto)
        self.assertEqual(errors, [], errors)


class TestStorageAndRender(unittest.TestCase):
    def test_store_and_render(self):
        with tempfile.TemporaryDirectory() as td:
            cfg = mock_config(Path(td))
            dto = json.loads(json.dumps(DEMO))
            annotate(dto)
            res = store(dto, cfg.db_path)
            self.assertTrue(res["ok"], res)
            self.assertEqual(res["questions"], 10)
            st = status(cfg.db_path)
            self.assertEqual(st["exams"], 1)
            md = render(dto)
            ans_pos = md.find("# 参考答案与解析")
            self.assertGreater(ans_pos, 0)
            self.assertIn("Part V 写作", md[:ans_pos])  # questions before answers
            self.assertNotIn("**B**", md[:ans_pos])     # no answer marker before answer block

    def test_refuse_failed_validation(self):
        dto = json.loads(json.dumps(DEMO))
        dto["validation"] = {"status": "fail", "errors": ["x"]}
        with tempfile.TemporaryDirectory() as td:
            res = store(dto, str(Path(td) / "x.db"))
            self.assertFalse(res["ok"])


class TestPipeline(unittest.TestCase):
    def test_full_pipeline_mock(self):
        with tempfile.TemporaryDirectory() as td:
            cfg = mock_config(Path(td))
            result = run(cfg, topic="气候变化", topic_source="user", out_dir=td)
            self.assertTrue(result["ok"], result)
            self.assertTrue(Path(result["markdown"]).exists())
            self.assertTrue(Path(result["json"]).exists())
            self.assertEqual(status(cfg.db_path)["questions"], 10)


class TestHardening(unittest.TestCase):
    """Regression tests for the P0-P3 audit findings."""

    def test_max_retries_zero_does_not_crash(self):
        with tempfile.TemporaryDirectory() as td:
            cfg = Config(llm_provider="mock", max_retries=0, db_path=str(Path(td) / "e.db"))
            result = generate(cfg, topic="x", topic_source="user")
            self.assertIn(result["validation"]["status"], ("pass", "fail"))

    def test_annotate_non_dict_is_safe(self):
        self.assertEqual(annotate(["not a dict"]), ["not a dict"])
        self.assertEqual(annotate(None), None)

    def test_null_careful_reading_element_rejected_not_crash(self):
        bad = json.loads(json.dumps(DEMO))
        bad["careful_reading"][0] = None
        errors, _ = validate(bad)
        self.assertTrue(errors)

    def test_null_question_elements_rejected_not_crash(self):
        bad = json.loads(json.dumps(DEMO))
        bad["careful_reading"][0]["questions"][2] = None
        errors, _ = validate(bad)
        self.assertTrue(errors)

    def test_chinese_evidence_no_longer_passes(self):
        bad = json.loads(json.dumps(DEMO))
        bad["answer_key"]["careful_reading"][0][0]["evidence"] = "这是一个纯中文定位句"
        errors, _ = validate(bad)
        self.assertTrue(any("evidence not in passage" in e for e in errors), errors)

    def test_exam_id_is_content_addressed(self):
        a = json.loads(json.dumps(DEMO)); a["meta"]["generated_at"] = "2026-01-01T00:00:00+08:00"
        b = json.loads(json.dumps(DEMO)); b["meta"]["generated_at"] = "2026-01-01T00:00:01+08:00"
        self.assertEqual(make_exam_id(a), make_exam_id(b))

    def test_extract_answers_error_names_section(self):
        from cet6_skill.models import make_blank_dto
        dto = make_blank_dto("t", "topic", "user",
                             [{"title": "t", "summary": "s", "url": "u", "date": "2026-12-04"}])
        with self.assertRaises(KeyError) as ctx:
            extract_answers("word_bank", {"passage": "x"}, dto)
        self.assertIn("section=word_bank", str(ctx.exception))
        self.assertIn("missing key", str(ctx.exception))

    def test_mock_llm_uses_explicit_section_marker(self):
        llm = build_llm(Config(llm_provider="mock"))
        for sec in SECTION_ORDER:
            raw = llm.complete(f"section={sec}\nsome arbitrary prose")
            self.assertIsInstance(clean_to_json(raw), dict)
        with self.assertRaises(LLMError):
            llm.complete("no marker here")

    def test_search_prediction_returns_no_raw_html(self):
        text = search_prediction("六级 预测", 8)
        self.assertNotIn("<!DOCTYPE", text)
        self.assertNotIn("<html", text)

    def test_mock_mode_skips_network(self):
        calls = []
        orig_n, orig_s = genmod.fetch_news, genmod.search_prediction
        genmod.fetch_news = lambda **kw: (calls.append("news"), ([], {}))[1]
        genmod.search_prediction = lambda *a, **kw: (calls.append("bing"), "x")[1]
        try:
            with tempfile.TemporaryDirectory() as td:
                cfg = Config(llm_provider="mock", db_path=str(Path(td) / "e.db"))
                genmod.generate(cfg, topic="x", topic_source="hot_news")
        finally:
            genmod.fetch_news, genmod.search_prediction = orig_n, orig_s
        self.assertEqual(calls, [])

    def test_empty_url_renders_plain_text(self):
        bad = json.loads(json.dumps(DEMO))
        bad["meta"]["hot_topics"][0]["url"] = ""
        md = render(bad)
        self.assertNotIn("]()", md)


class TestAPI(unittest.TestCase):
    def test_health_and_status(self):
        with tempfile.TemporaryDirectory() as td:
            cfg = mock_config(Path(td))
            server, _ = serve(cfg, "127.0.0.1", 0)
            port = server.server_address[1]
            try:
                for path in ("/health", "/status"):
                    with urllib.request.urlopen(f"http://127.0.0.1:{port}{path}", timeout=5) as r:
                        body = json.loads(r.read().decode("utf-8"))
                        self.assertTrue(body["ok"])
            finally:
                server.shutdown()

    def test_generate_endpoint(self):
        with tempfile.TemporaryDirectory() as td:
            cfg = mock_config(Path(td))
            server, _ = serve(cfg, "127.0.0.1", 0)
            port = server.server_address[1]
            try:
                data = json.dumps({"topic": "绿色能源", "topic_source": "user"}).encode("utf-8")
                req = urllib.request.Request(f"http://127.0.0.1:{port}/generate", data=data,
                                             headers={"Content-Type": "application/json"}, method="POST")
                with urllib.request.urlopen(req, timeout=30) as r:
                    body = json.loads(r.read().decode("utf-8"))
                self.assertTrue(body["ok"], body)
                self.assertIn("exam_id", body)
            finally:
                server.shutdown()


if __name__ == "__main__":
    unittest.main()
