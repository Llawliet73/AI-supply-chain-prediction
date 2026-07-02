"""Uvicorn / supervisor entrypoint.

Keeps the supervisor command (`uvicorn server:app`) stable while the actual
application lives in the `app` package.
"""
from app.main import app

__all__ = ["app"]
