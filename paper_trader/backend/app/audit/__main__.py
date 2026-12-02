"""
Entry point so `python -m app.audit [--watch] [--json] [--no-tests]` works
without the double-import RuntimeWarning you get from running a submodule.
"""
import sys

from app.audit.orchestrator import _main

if __name__ == "__main__":
    raise SystemExit(_main(sys.argv[1:]))
