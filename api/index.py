"""Vercel Python function entrypoint for the existing FastAPI application."""

import sys
from pathlib import Path

backend = Path(__file__).resolve().parents[1] / "backend"
sys.path.insert(0, str(backend))

from main import app  # noqa: E402

__all__ = ["app"]
