"""End-to-end pipeline: generate -> validate -> persist -> render."""
import json
from pathlib import Path
from typing import Any, Dict

from .config import Config
from .generator import generate
from .renderer import render
from .storage import store
from .validator import validate


def run(
    config: Config,
    topic: str = "",
    topic_source: str = "hot_news",
    prediction: str = "",
    force: bool = False,
    out_dir: str = "",
) -> Dict[str, Any]:
    """Execute the full pipeline and return a summary with file paths."""
    out = Path(out_dir) if out_dir else Path(config.db_path).resolve().parent
    out.mkdir(parents=True, exist_ok=True)

    dto = generate(config, topic=topic, topic_source=topic_source, prediction=prediction, force=force)
    errors, warnings = validate(dto)
    dto.setdefault("validation", {})["status"] = "pass" if not errors else "fail"
    dto["validation"]["errors"] = errors
    dto["validation"]["warnings"] = warnings
    if errors:
        return {"ok": False, "stage": "validate", "errors": errors, "exam": dto}

    result = store(dto, config.db_path, force=force)
    if not result.get("ok"):
        return {"ok": False, "stage": "store", "errors": [result.get("error", "")], "exam": dto}

    json_path = out / "exam.json"
    md_path = out / "paper.md"
    json_path.write_text(json.dumps(dto, ensure_ascii=False, indent=2), encoding="utf-8")
    md_path.write_text(render(dto), encoding="utf-8")

    return {
        "ok": True,
        "exam_id": result["exam_id"],
        "questions_stored": result["questions"],
        "json": str(json_path),
        "markdown": str(md_path),
        "validation": dto["validation"],
        "exam": dto,
    }
