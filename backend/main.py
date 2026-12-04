"""Standalone FastAPI entrypoint re-exporting `app` from `api.index`.

Chạy local hoặc deploy trên Render/Railway:
    uvicorn backend.main:app --host 0.0.0.0 --port 8000
"""

from __future__ import annotations

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from api.index import app  # noqa: E402, F401
