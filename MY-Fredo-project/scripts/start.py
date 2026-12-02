#!/usr/bin/env python3
"""
JARVIS start script.
Run: python scripts/start.py
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent


def check_python() -> None:
    if sys.version_info < (3, 10):
        print(f"ERROR: Python 3.10+ required. You have {sys.version}")
        sys.exit(1)


def check_env() -> None:
    env_file = ROOT / ".env"
    example = ROOT / ".env.example"
    if not env_file.exists():
        print(f"No .env file found. Copying .env.example → .env")
        env_file.write_text(example.read_text())
        print("Edit .env and add at least one provider key, then re-run.")
        print("Zero-cost options: JARVIS_GROQ_API_KEY or JARVIS_GOOGLE_API_KEY")


def main() -> None:
    check_python()
    check_env()

    print("Starting JARVIS backend...")
    subprocess.run(
        [sys.executable, "-m", "jarvis"],
        cwd=ROOT,
    )


if __name__ == "__main__":
    main()
