"""Run the Search Me evaluation from a source checkout.

Usage:
    PYTHONPATH=src python3 scripts/evaluate.py --check-baseline
"""

from searchme_kb.evaluation.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
