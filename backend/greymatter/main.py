"""Canonical FastAPI ASGI entrypoint for local uvicorn and cloud runtimes."""

from greymatter.api.app import app, create_app

__all__ = ["app", "create_app"]
