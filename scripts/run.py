"""Single executable entry point for the CET-6 Skill.

All capabilities declared in ../SKILL.md are invoked through this wrapper:

    python scripts/run.py <cli-command> [options]

It puts ``scripts/`` on sys.path so the bundled ``cet6_skill`` package is
importable without installation, then delegates to the package CLI.
"""
import sys
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS_DIR))

from cet6_skill.__main__ import main  # noqa: E402


if __name__ == "__main__":
    sys.exit(main())
