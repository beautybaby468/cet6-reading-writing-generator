"""cet6_skill - a standalone, dependency-free CET-6 mock-paper generator.

Pipeline: fetch hot news -> search predictions -> generate 5 sections via LLM ->
validate (anti-leak) -> persist to SQLite -> render Markdown with answers at end.

No third-party packages required. Python 3.9+.
"""
from .config import Config

__version__ = "1.0.0"
__all__ = ["Config", "__version__"]
