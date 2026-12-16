"""Allow ``python -m searchme_kb``."""

from .cli import main

if __name__ == "__main__":
    raise SystemExit(main())
