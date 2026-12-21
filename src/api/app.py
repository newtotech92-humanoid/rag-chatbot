"""FastAPI surface for the facts-only FAQ assistant + Stitch UI."""

from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import Any, Literal

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator

from src.ask import ask
from src.config import load_config
from src.generation.prompts import DISCLAIMER

logger = logging.getLogger(__name__)

UI_STATIC_DIR = Path(__file__).resolve().parent.parent / "ui" / "static"
UI_INDEX = UI_STATIC_DIR / "index.html"
UI_CONFIG_JS = UI_STATIC_DIR / "config.js"

DEFAULT_CORS_ORIGINS = (
    "http://localhost:8501",
    "http://127.0.0.1:8501",
    "http://localhost:3000",
    "http://127.0.0.1:3000",
    "http://localhost:8000",
    "http://127.0.0.1:8000",
)


def parse_cors_allow_origins(raw: str | None = None) -> list[str]:
    """
    Build the CORS allowlist from defaults plus ``CORS_ALLOW_ORIGINS``.

    ``CORS_ALLOW_ORIGINS`` is a comma-separated list of browser origins
    (e.g. ``https://app.vercel.app,http://localhost:3000``).
    A lone ``*`` allows all origins (credentials stay disabled).
    """
    env_value = raw if raw is not None else os.getenv("CORS_ALLOW_ORIGINS", "")
    extras = [part.strip().rstrip("/") for part in env_value.split(",") if part.strip()]
    if "*" in extras:
        return ["*"]

    ordered: list[str] = []
    seen: set[str] = set()
    for origin in (*DEFAULT_CORS_ORIGINS, *extras):
        if origin not in seen:
            seen.add(origin)
            ordered.append(origin)
    return ordered


def serve_ui_enabled() -> bool:
    """When false (API-only deploy), skip hosting the Stitch HTML."""
    value = os.getenv("SERVE_UI", "true").strip().lower()
    return value not in {"0", "false", "no", "off"}


app = FastAPI(
    title="HDFC Mutual Fund FAQ Assistant",
    description="Facts-only RAG FAQ for selected HDFC Direct Growth schemes.",
    version="0.4.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=parse_cors_allow_origins(),
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)


class AskRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=2000)
    context_scheme_id: str | None = Field(default=None, max_length=200)

    @field_validator("question")
    @classmethod
    def strip_question(cls, value: str) -> str:
        cleaned = (value or "").strip()
        if not cleaned:
            raise ValueError("question must not be empty")
        return cleaned


class AskResponse(BaseModel):
    type: Literal["answer", "refusal"]
    text: str
    citation_url: str
    last_updated_from_sources: str = ""
    disclaimer: str = DISCLAIMER
    scheme_id: str | None = None


class SchemeMeta(BaseModel):
    scheme_id: str
    scheme_name: str
    url: str


class MetaResponse(BaseModel):
    amc: str
    disclaimer: str
    example_questions: list[str]
    schemes: list[SchemeMeta]


class HealthResponse(BaseModel):
    status: str


@app.get("/health", response_model=HealthResponse)
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/meta", response_model=MetaResponse)
def meta() -> dict[str, Any]:
    cfg = load_config()
    schemes = [
        {
            "scheme_id": s["scheme_id"],
            "scheme_name": s["scheme_name"],
            "url": s["url"],
        }
        for s in cfg.get("corpus", [])
    ]
    return {
        "amc": cfg.get("amc", "HDFC Mutual Fund"),
        "disclaimer": cfg.get("disclaimer") or DISCLAIMER,
        "example_questions": list(cfg.get("example_questions") or [])[:3],
        "schemes": schemes,
    }


@app.post("/ask", response_model=AskResponse)
def ask_endpoint(body: AskRequest) -> dict[str, Any]:
    try:
        result = ask(body.question, context_scheme_id=body.context_scheme_id)
    except Exception as exc:  # noqa: BLE001
        logger.exception("POST /ask failed: %s", type(exc).__name__)
        raise HTTPException(
            status_code=500,
            detail="Unable to answer right now. Please try again.",
        ) from exc

    return {
        "type": result.get("type", "answer"),
        "text": result.get("text", ""),
        "citation_url": result.get("citation_url", ""),
        "last_updated_from_sources": result.get("last_updated_from_sources") or "",
        "disclaimer": result.get("disclaimer") or DISCLAIMER,
        "scheme_id": result.get("scheme_id"),
    }


@app.get("/config.js")
def serve_config_js() -> FileResponse:
    """Expose API_BASE_URL config for local same-origin UI."""
    if not UI_CONFIG_JS.is_file():
        raise HTTPException(status_code=404, detail="config.js not found")
    return FileResponse(
        UI_CONFIG_JS,
        media_type="application/javascript; charset=utf-8",
    )


@app.get("/", response_model=None)
def serve_ui() -> Response:
    """Serve the Stitch UI locally, or a small API pointer when SERVE_UI=false."""
    if not serve_ui_enabled():
        return JSONResponse(
            {
                "service": "hdfc-mf-faq-api",
                "status": "ok",
                "ui": "hosted separately (set SERVE_UI=true to serve Stitch HTML here)",
                "endpoints": ["/health", "/meta", "/ask", "/docs"],
            }
        )
    if not UI_INDEX.is_file():
        raise HTTPException(status_code=404, detail="UI not found")
    return FileResponse(UI_INDEX, media_type="text/html; charset=utf-8")


if UI_STATIC_DIR.is_dir() and serve_ui_enabled():
    app.mount("/static", StaticFiles(directory=str(UI_STATIC_DIR)), name="static")
