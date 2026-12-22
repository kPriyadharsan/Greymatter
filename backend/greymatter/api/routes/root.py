"""Public root welcome endpoint for the Grey Matter API."""

from __future__ import annotations

from typing import cast

from fastapi import APIRouter, FastAPI, Request

from greymatter.api.schemas import RootLinks, RootResponse

router = APIRouter(tags=["root"])

API_BASE_PATH = "/api/v1"
WELCOME_MESSAGE = "Welcome to Grey Matter — Your knowledge, intelligently connected."
API_DESCRIPTION = "AI-powered document intelligence and retrieval-augmented generation."


@router.get("/", response_model=RootResponse, response_model_exclude_none=True)
async def root(request: Request) -> RootResponse:
    """Return a lightweight public welcome response without external service calls."""
    app = cast(FastAPI, request.app)
    return RootResponse(
        name=app.title,
        message=WELCOME_MESSAGE,
        description=API_DESCRIPTION,
        status="operational",
        version=app.version,
        links=RootLinks(
            health="/health",
            api_base=API_BASE_PATH,
            documentation=app.docs_url,
        ),
    )
