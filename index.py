"""Vercel entrypoint: one FastAPI app serves the Stitch UI (/) and the API on the same origin."""

from src.api.app import app

__all__ = ["app"]
