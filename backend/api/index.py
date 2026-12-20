"""Vercel Python serverless entrypoint exporting the FastAPI ASGI ``app``."""

from __future__ import annotations

import sys
from pathlib import Path

_BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

from greymatter.main import app  # noqa: E402, F401
