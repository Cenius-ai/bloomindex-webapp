"""Pytest bootstrap: make the single-file tool importable from the repo root.

The test suite imports ``bloomindex`` directly (no install step required), which
means the project root has to be on ``sys.path``. ``python3 -m pytest`` adds the
working directory automatically, but the ``pytest`` console script does not, so
the root is added explicitly here. This keeps `pytest`, `python3 -m pytest` and
`pytest tests/test_bloomindex.py` all green from a clean checkout.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
