"""HTTP layer: the /chat contract (contract/openapi.yaml) plus health endpoints."""
from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from . import orchestrator, tracing
from .config import get_settings


class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    employee_id: str = Field(min_length=1, max_length=64)
    session_id: str = Field(min_length=1, max_length=200)
    message: str = Field(min_length=1, max_length=4000)


class Action(BaseModel):
    type: str
    status: str


class ChatResponse(BaseModel):
    reply: str
    actions: list[Action]


def create_app(components: orchestrator.Components | None = None) -> FastAPI:
    holder: dict[str, orchestrator.Components] = {}

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        holder["c"] = components or orchestrator.Components.build(get_settings())
        yield
        await holder["c"].hris.aclose()
        await holder["c"].llm.aclose()

    app = FastAPI(title="Ask HR", version="1.0", lifespan=lifespan)

    @app.exception_handler(RequestValidationError)
    async def _invalid(_: Request, exc: RequestValidationError):
        errors = [{"field": ".".join(str(p) for p in e.get("loc", [])[1:]), "message": e.get("msg")}
                  for e in exc.errors()]
        return JSONResponse(status_code=422, content={"error": "validation_failed", "details": errors})

    @app.post("/chat", response_model=ChatResponse)
    async def chat(req: ChatRequest) -> dict:
        if not req.message.strip():
            return JSONResponse(status_code=422, content={"error": "validation_failed",
                                                          "details": [{"field": "message",
                                                                       "message": "must not be blank"}]})
        return await orchestrator.handle(holder["c"], req.employee_id.strip(), req.session_id, req.message)

    @app.get("/health")
    async def health() -> dict:
        return {"status": "ok"}

    @app.get("/ready")
    async def ready() -> dict:
        c = holder["c"]
        s = c.settings
        return {
            "status": "ready" if c.retriever.size and s.hris_base_url and c.llm.configured else "degraded",
            "policy_sections": c.retriever.size,
            "hris_configured": bool(s.hris_base_url),
            "llm_configured": c.llm.configured,
            "llm_provider": s.llm_provider,
            "central_india_configured": s.cin_configured,
            "active_sessions": len(c.sessions),
        }

    @app.get("/metrics")
    async def metrics() -> dict:
        return tracing.METRICS.snapshot()

    return app


app = create_app()
