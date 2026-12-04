"""Validate ExamDTO against the full CET-6 contract, including anti-leak rules.

Exit codes (CLI): 0 pass, 3 validation fail, 1 unexpected error.
"""
import argparse
import json
import re
import sys
from datetime import datetime, timezone

FENCE_RE = re.compile(r"```(?:json)?\s*(.*?)```", re.DOTALL | re.IGNORECASE)
WORD_RE = re.compile(r"[A-Za-z]+(?:['-][A-Za-z]+)*")
CJK_RE = re.compile(r"[\u4e00-\u9fff]")
ANSWERS = {"A", "B", "C", "D"}
VALID_Q_TYPES = {"main_idea", "detail", "inference", "vocab"}
ANTI_LEAK = {"answer", "explanation", "evidence", "reference", "model_essay",
             "highlights", "key_expressions"}


def clean_to_json(text):
    """Strip code fences / stray prose and parse the first complete JSON object."""
    if isinstance(text, (dict, list)):
        return text
    text = (text or "").strip()
    m = FENCE_RE.search(text)
    if m:
        text = m.group(1).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    depth, start, in_str, esc = 0, -1, False, False
    for i, ch in enumerate(text):
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"':
            in_str = True
        elif ch == "{":
            if depth == 0:
                start = i
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0 and start >= 0:
                try:
                    return json.loads(text[start:i + 1])
                except json.JSONDecodeError:
                    break
    raise ValueError("no valid JSON object found in output")


def wc(text):
    return len(WORD_RE.findall(text or ""))


def norm(text):
    return re.sub(r"[^a-z0-9]", "", (text or "").lower())


def _check_options(q, idx, label, errors):
    opts = q.get("options")
    if not isinstance(opts, dict) or set(opts.keys()) != ANSWERS:
        errors.append(f"{label}[{idx}].options must have exactly A/B/C/D")
    else:
        for k in ANSWERS:
            if not str(opts.get(k, "")).strip():
                errors.append(f"{label}[{idx}].option {k} is empty")


def validate(dto):
    """Return (errors, warnings) for a parsed ExamDTO."""
    errors, warnings = [], []
    if not isinstance(dto, dict):
        return ["top-level must be a JSON object"], []

    meta = dto.get("meta") or {}
    if meta.get("task_type") != "full_paper":
        errors.append("meta.task_type must be 'full_paper'")
    hot = meta.get("hot_topics")
    if not isinstance(hot, list) or len(hot) < 1:
        errors.append("meta.hot_topics must contain at least 1 hot news item")

    # 0. Anti-leak: question objects must not carry answer-class fields.
    section_banned = {
        "word_bank": ANTI_LEAK,
        "skimming": ANTI_LEAK | {"word_count"},
        "translation": ANTI_LEAK | {"word_count", "reference"},
        "writing": ANTI_LEAK | {"word_count", "reference", "model_essay"},
    }
    for sec, banned in section_banned.items():
        obj = dto.get(sec) or {}
        leaked = banned & set(obj.keys())
        if leaked:
            errors.append(f"{sec} contains answer-class fields {sorted(leaked)}; move them to answer_key")
    for pi, p in enumerate(dto.get("careful_reading") or []):
        p = p or {}
        if not isinstance(p, dict):
            errors.append(f"careful_reading[{pi}] must be an object")
            continue
        leaked = ANTI_LEAK & set(p.keys())
        if leaked:
            errors.append(f"careful_reading[{pi}] contains answer-class fields {sorted(leaked)}")
        for qi, q in enumerate(p.get("questions") or []):
            q = q or {}
            if not isinstance(q, dict):
                errors.append(f"careful_reading[{pi}].q[{qi}] must be an object")
                continue
            leaked = ANTI_LEAK & set(q.keys())
            if leaked:
                errors.append(f"careful_reading[{pi}].q[{qi}] contains answer fields {sorted(leaked)}")

    # 1. Word bank: 15 options, 10 blanks, 200-260 words
    wb = dto.get("word_bank") or {}
    pw = wc(wb.get("passage", ""))
    if not 200 <= pw <= 260:
        errors.append(f"word_bank passage word count {pw} out of 200-260")
    if not isinstance(wb.get("options"), list) or len(wb["options"]) != 15:
        errors.append("word_bank.options must have exactly 15 items")
    for i in range(1, 11):
        if "{{" + str(i) + "}}" not in wb.get("passage", ""):
            errors.append(f"word_bank passage missing blank {{{{{i}}}}}")

    # 2. Skimming: 10 paragraphs A-J + 10 statements
    sk = dto.get("skimming") or {}
    paras = sk.get("paragraphs")
    if not isinstance(paras, list) or len(paras) != 10:
        errors.append("skimming.paragraphs must be exactly 10")
    else:
        labels = [p.get("label") for p in paras]
        if labels != list("ABCDEFGHIJ"):
            errors.append("skimming paragraph labels must be A-J in order")
        for i, p in enumerate(paras):
            if wc(p.get("text", "")) < 40:
                errors.append(f"skimming paragraph {labels[i]} too short (<40 words)")
            if not str(p.get("main_idea", "")).strip():
                errors.append(f"skimming paragraph {labels[i]} missing main_idea")
    if not isinstance(sk.get("statements"), list) or len(sk["statements"]) != 10:
        errors.append("skimming.statements must be exactly 10")

    # 3. Careful reading: 2 passages x 5 questions
    cr = dto.get("careful_reading")
    if not isinstance(cr, list) or len(cr) != 2:
        errors.append("careful_reading must have exactly 2 passages")
    else:
        for pi, p in enumerate(cr):
            p = p or {}
            if not isinstance(p, dict):
                errors.append(f"careful_reading[{pi}] must be an object")
                continue
            n = wc(p.get("passage", ""))
            if not 300 <= n <= 420:
                errors.append(f"careful_reading[{pi}] word count {n} out of 300-420")
            if p.get("word_count") != n:
                errors.append(f"careful_reading[{pi}].word_count mismatch")
            qs = p.get("questions")
            if not isinstance(qs, list) or len(qs) != 5:
                errors.append(f"careful_reading[{pi}] must have exactly 5 questions")
            else:
                for qi, q in enumerate(qs):
                    q = q or {}
                    if not isinstance(q, dict):
                        errors.append(f"careful_reading[{pi}].q[{qi}] must be an object")
                        continue
                    if q.get("id") != qi + 1:
                        errors.append(f"careful_reading[{pi}].q[{qi}].id should be {qi + 1}")
                    if q.get("type") not in VALID_Q_TYPES:
                        errors.append(f"careful_reading[{pi}].q[{qi}].type invalid")
                    _check_options(q, qi, f"careful_reading[{pi}].q", errors)

    # 4. Translation
    tr = dto.get("translation") or {}
    cn = len(CJK_RE.findall(tr.get("chinese", "")))
    if not 140 <= cn <= 160:
        errors.append(f"translation chinese length {cn} chars out of 140-160")

    # 5. Writing (question side)
    wr = dto.get("writing") or {}
    if not str(wr.get("direction", "")).strip():
        errors.append("writing.direction is empty")
    if not str(wr.get("prediction_source", "")).strip():
        errors.append("writing.prediction_source must cite a searched prediction source")

    # 6. Answer key
    ak = dto.get("answer_key") or {}
    wba = ak.get("word_bank")
    if not isinstance(wba, list) or len(wba) != 10:
        errors.append("answer_key.word_bank must have exactly 10 answers")
    elif any(a not in [chr(65 + i) for i in range(15)] for a in wba):
        errors.append("answer_key.word_bank contains answer outside A-O")
    if not isinstance(ak.get("word_bank_notes"), list) or len(ak["word_bank_notes"]) != 10:
        errors.append("answer_key.word_bank_notes must have 10 items")
    ska = ak.get("skimming")
    if not isinstance(ska, list) or len(ska) != 10:
        errors.append("answer_key.skimming must have exactly 10 answers")
    elif any(a not in list("ABCDEFGHIJ") for a in ska):
        errors.append("answer_key.skimming contains answer outside A-J")
    if not isinstance(ak.get("skimming_notes"), list) or len(ak["skimming_notes"]) != 10:
        errors.append("answer_key.skimming_notes must have 10 items")
    cra = ak.get("careful_reading")
    if not isinstance(cra, list) or len(cra) != 2:
        errors.append("answer_key.careful_reading must have 2 arrays")
    else:
        for pi, arr in enumerate(cra):
            if not isinstance(arr, list) or len(arr) != 5:
                errors.append(f"answer_key.careful_reading[{pi}] must have 5 items")
            else:
                passage_text = (cr[pi] or {}).get("passage", "") if isinstance(cr, list) and len(cr) > pi else ""
                for qi, item in enumerate(arr):
                    if item.get("answer") not in ANSWERS:
                        errors.append(f"answer_key.careful_reading[{pi}][{qi}].answer invalid")
                    if not str(item.get("explanation", "")).strip():
                        errors.append(f"answer_key.careful_reading[{pi}][{qi}].explanation empty")
                    ev = item.get("evidence", "")
                    if not str(ev).strip():
                        errors.append(f"answer_key.careful_reading[{pi}][{qi}].evidence empty")
                    else:
                        # Compare on a punctuation-stripped continuous substring. norm() drops
                        # non-ASCII, so a CJK-only string normalizes to "" and would match everything.
                        haystack = re.sub(r"[\s\W_]+", "", passage_text, flags=re.UNICODE).lower()
                        needle = re.sub(r"[\s\W_]+", "", ev, flags=re.UNICODE).lower()
                        if not needle or needle not in haystack:
                            errors.append(f"answer_key.careful_reading[{pi}][{qi}].evidence not in passage")
    if wc(ak.get("translation_reference", "")) < 80:
        errors.append("answer_key.translation_reference too short (<80 words)")
    if not isinstance(ak.get("translation_key_expressions"), list) or len(ak["translation_key_expressions"]) < 5:
        errors.append("answer_key.translation_key_expressions must have >=5 items")
    ewc = wc(ak.get("writing_reference", ""))
    if not 150 <= ewc <= 200:
        errors.append(f"answer_key.writing_reference word count {ewc} out of 150-200")
    if ak.get("writing_word_count") != ewc:
        errors.append("answer_key.writing_word_count mismatch")
    if not isinstance(ak.get("writing_highlights"), list) or len(ak["writing_highlights"]) < 3:
        errors.append("answer_key.writing_highlights must have >=3 items")
    return errors, warnings


def annotate(dto, errors=None, warnings=None):
    """Attach a validation report to the DTO (in place) and return it."""
    if not isinstance(dto, dict):
        return dto  # non-dict input cannot carry a validation report
    if errors is None:
        errors, warnings = validate(dto)
    dto["validation"] = {
        "status": "pass" if not errors else "fail",
        "errors": errors,
        "warnings": warnings or [],
        "checked_at": datetime.now(timezone.utc).isoformat(),
    }
    return dto


def main(argv=None):
    ap = argparse.ArgumentParser(description="Validate an ExamDTO")
    ap.add_argument("--in", dest="inp", default="-")
    ap.add_argument("--out", dest="out", default="-")
    ap.add_argument("--self-test", action="store_true")
    args = ap.parse_args(argv)
    if args.self_test:
        sample = json.load(open(__file__.replace("validator.py", "assets/demo_exam.json"), encoding="utf-8"))
        errors, _ = validate(sample)
        assert not errors, errors
        leak = json.loads(json.dumps(sample))
        leak["careful_reading"][0]["questions"][0]["answer"] = "B"
        errors, _ = validate(leak)
        assert any("answer-class fields" in e or "answer fields" in e for e in errors), errors
        print("SELF-TEST PASS")
        return 0
    raw = sys.stdin.read() if args.inp == "-" else open(args.inp, encoding="utf-8").read()
    try:
        dto = clean_to_json(raw)
        errors, warnings = validate(dto)
    except Exception as exc:  # noqa: BLE001
        print(json.dumps({"validation": {"status": "fail", "errors": [f"parse: {exc}"]}}, ensure_ascii=False), file=sys.stderr)
        return 3
    annotate(dto, errors, warnings)
    payload = json.dumps(dto, ensure_ascii=False, indent=2)
    if args.out == "-":
        print(payload)
    else:
        open(args.out, "w", encoding="utf-8").write(payload)
        print(f"[validate] {dto['validation']['status']} errors={len(errors)} -> {args.out}", file=sys.stderr)
    return 0 if not errors else 3


if __name__ == "__main__":
    sys.exit(main())
