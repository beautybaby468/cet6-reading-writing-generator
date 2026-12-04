"""LLM client: OpenAI-compatible Chat Completions + offline mock provider.

The mock provider returns the bundled demo exam sections so the full pipeline
can be exercised end-to-end without network or API keys.
"""
import json
import re
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Dict

from .config import Config
from .prompts import GLOBAL_RULE

SYSTEM_PROMPT = (
    "You are a rigorous CET-6 exam setter. You output ONLY one valid JSON object, "
    "no Markdown fences, no commentary. " + GLOBAL_RULE
)
DEMO_PATH = Path(__file__).resolve().parent / "assets" / "demo_exam.json"


class LLMError(RuntimeError):
    pass


class BaseLLM:
    def complete(self, prompt: str, temperature: float = 0.7) -> str:
        raise NotImplementedError


class OpenAILLM(BaseLLM):
    """Minimal OpenAI-compatible client using only the standard library."""

    def __init__(self, config: Config):
        if not config.llm_api_key:
            raise LLMError("CET6_LLM_API_KEY is empty; set it or use LLM_PROVIDER=mock")
        self.cfg = config

    def complete(self, prompt: str, temperature: float = 0.7) -> str:
        url = self.cfg.llm_base_url.rstrip("/") + "/chat/completions"
        body = {
            "model": self.cfg.llm_model,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": prompt},
            ],
            "temperature": temperature,
            "response_format": {"type": "json_object"},
        }
        req = urllib.request.Request(
            url,
            data=json.dumps(body).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.cfg.llm_api_key}",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=self.cfg.llm_timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            return data["choices"][0]["message"]["content"]
        except (urllib.error.URLError, KeyError, ValueError) as exc:
            raise LLMError(f"LLM call failed: {exc}") from exc


class MockLLM(BaseLLM):
    """Offline provider: serves sections from the bundled validated exam."""

    def __init__(self):
        self.demo = json.loads(DEMO_PATH.read_text(encoding="utf-8"))

    def complete(self, prompt: str, temperature: float = 0.7) -> str:
        # Primary: explicit `section=<name>` marker emitted by prompts.section_prompt.
        marker = re.search(r"^section=([a-z_]+)\s*$", prompt, re.MULTILINE)
        section = marker.group(1) if marker else ""
        factories = {
            "word_bank": self._word_bank, "skimming": self._skimming,
            "careful_reading": self._careful, "translation": self._translation,
            "writing": self._writing,
        }
        if section in factories:
            return json.dumps(factories[section](), ensure_ascii=False)
        if "题源编辑" in prompt:
            return json.dumps({"indices": [0], "reason": "科技价值高、适合大学生讨论"}, ensure_ascii=False)
        raise LLMError(f"mock provider cannot identify section from prompt (marker={section!r})")

    def _word_bank(self):
        wb = self.demo["word_bank"]
        ak = self.demo["answer_key"]
        return {**wb, "answers": ak["word_bank"], "notes": ak["word_bank_notes"]}

    def _skimming(self):
        sk = self.demo["skimming"]
        ak = self.demo["answer_key"]
        return {**sk, "answers": ak["skimming"], "notes": ak["skimming_notes"]}

    def _careful(self):
        return {"passages": self.demo["careful_reading"], "answers": self.demo["answer_key"]["careful_reading"]}

    def _translation(self):
        ak = self.demo["answer_key"]
        return {**self.demo["translation"],
                "reference": ak["translation_reference"],
                "key_expressions": ak["translation_key_expressions"]}

    def _writing(self):
        ak = self.demo["answer_key"]
        return {**self.demo["writing"],
                "model_essay": ak["writing_reference"],
                "word_count": ak["writing_word_count"],
                "highlights": ak["writing_highlights"]}


def build_llm(config: Config) -> BaseLLM:
    if config.llm_provider == "mock":
        return MockLLM()
    if config.llm_provider == "openai":
        return OpenAILLM(config)
    raise LLMError(f"unknown LLM provider: {config.llm_provider}")


def extract_answers(section: str, result: Dict[str, Any], dto: Dict[str, Any]) -> None:
    """Split a section result into question side and answer_key side."""
    if not isinstance(result, dict):
        raise ValueError(f"section={section} expected a JSON object, got {type(result).__name__}")
    ak = dto["answer_key"]

    def pick(key):
        if key not in result:
            raise KeyError(f"section={section} missing key {key}")
        return result[key]
    if section == "word_bank":
        dto["word_bank"] = {k: pick(k) for k in ("passage", "word_count", "options")}
        ak["word_bank"] = pick("answers")
        ak["word_bank_notes"] = pick("notes")
    elif section == "skimming":
        dto["skimming"] = {k: pick(k) for k in ("passage_title", "paragraphs", "statements")}
        ak["skimming"] = pick("answers")
        ak["skimming_notes"] = pick("notes")
    elif section == "careful_reading":
        passages = pick("passages")
        dto["careful_reading"] = []
        for i, p in enumerate(passages):
            if not isinstance(p, dict):
                raise ValueError(f"section=careful_reading passages[{i}] must be an object")
            dto["careful_reading"].append({k: p[k] if k in p else _missing("careful_reading", k) for k in ("passage_title", "passage", "word_count", "questions")})
        ak["careful_reading"] = pick("answers")
    elif section == "translation":
        dto["translation"] = {k: pick(k) for k in ("direction", "chinese")}
        ak["translation_reference"] = pick("reference")
        ak["translation_key_expressions"] = pick("key_expressions")
    elif section == "writing":
        dto["writing"] = {k: pick(k) for k in ("direction", "prediction_source")}
        ak["writing_reference"] = pick("model_essay")
        ak["writing_word_count"] = pick("word_count")
        ak["writing_highlights"] = pick("highlights")


def _missing(section: str, key: str):
    raise KeyError(f"section={section} missing key {key}")
