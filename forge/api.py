import hashlib
import json
import logging
from collections.abc import Iterable
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Annotated, Any

from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, StrictBool
from redis import Redis
from redis.exceptions import RedisError
from sqlalchemy import func, select, text, update
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from forge import auth
from forge.config import settings
from forge.db import Execution, User, WorkflowConfig, now
from forge.errors import WorkflowError
from forge.logging import configure_logging
from forge.operations import queue_health
from forge.workflows.registry import TEMPLATES, Template, approval_plan, validate

DB = auth.DB
Reader = Annotated[User, Depends(auth.authenticated)]
Operator = Annotated[User, Depends(auth.operator)]
Admin = Annotated[User, Depends(auth.admin)]
logger = logging.getLogger("forge.api")
RECENT_LIMIT = 100
MAX_BODY = 3_500_000


class LimitBody:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["method"] not in {"POST", "PUT", "PATCH"}:
            await self.app(scope, receive, send)
            return
        body = bytearray()
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            body.extend(message.get("body", b""))
            if len(body) > MAX_BODY:
                await JSONResponse({"detail": "Request body too large."}, status_code=413)(
                    scope, receive, send
                )
                return
            if not message.get("more_body", False):
                break
        sent = False

        async def replay() -> Message:
            nonlocal sent
            if sent:
                return await receive()
            sent = True
            return {"type": "http.request", "body": bytes(body), "more_body": False}

        await self.app(scope, replay, send)


@asynccontextmanager
async def lifespan(app: FastAPI):
    configure_logging()
    yield


app = FastAPI(title="Automation Forge", version="0.1.0", lifespan=lifespan)
app.add_middleware(LimitBody)


class SignIn(BaseModel):
    username: str = Field(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_.-]+$")
    password: str = Field(min_length=1, max_length=128)


class Identity(BaseModel):
    username: str
    role: str


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"  # noqa: S105 — RFC 6750 token type, not a secret


class Configure(BaseModel):
    options: dict[str, Any]


class Submit(BaseModel):
    input: dict[str, Any]
    options: dict[str, Any] | None = None
    idempotency_key: str | None = Field(default=None, min_length=1, max_length=128)


class Approval(BaseModel):
    confirm: StrictBool


class ExecutionView(BaseModel):
    id: str
    workflow: str
    status: str
    requested_by: str
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    redacted_at: datetime | None
    approved_by: str | None
    approved_at: datetime | None
    attempts: int
    error: str | None
    error_code: str | None
    provider: str | None
    input_tokens: int
    output_tokens: int
    estimated_cost_usd: float

    model_config = {"from_attributes": True}


class ExecutionDetail(ExecutionView):
    approval: dict[str, Any] | None
    payload: dict[str, Any]
    options: dict[str, Any]
    result: dict[str, Any] | None


@app.exception_handler(RequestValidationError)
async def request_validation(request: Request, exc: RequestValidationError) -> JSONResponse:
    errors = [{"location": error["loc"], "kind": error["type"]} for error in exc.errors()[:10]]
    return JSONResponse(status_code=422, content={"detail": errors})


@app.exception_handler(WorkflowError)
async def workflow_validation(request: Request, exc: WorkflowError) -> JSONResponse:
    return JSONResponse(status_code=422, content={"detail": str(exc), "code": exc.code})


@app.get("/api/health/live")
def live() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/health/ready")
def ready(db: DB) -> dict[str, str]:
    try:
        db.execute(text("SELECT 1 FROM executions LIMIT 1"))
        with Redis.from_url(
            settings().redis_url, socket_timeout=2, socket_connect_timeout=2
        ) as redis:
            redis.ping()
    except (RedisError, SQLAlchemyError) as exc:
        raise HTTPException(503, "Database or broker unavailable.") from exc
    return {"status": "ok"}


@app.post(
    "/api/auth/session",
    response_model=Identity,
    dependencies=[Depends(auth.client_header), Depends(auth.throttle)],
)
def sign_in(data: SignIn, response: Response, db: DB) -> Identity:
    user, token = auth.issue(db, data.username, data.password)
    response.set_cookie(
        auth.COOKIE,
        token,
        max_age=settings().session_hours * 3600,
        httponly=True,
        secure=settings().secure_cookies,
        samesite="strict",
        path="/api",
    )
    response.headers["Cache-Control"] = "no-store"
    return Identity(username=user.username, role=user.role)


@app.post("/api/auth/token", response_model=Token, dependencies=[Depends(auth.throttle)])
def issue_token(data: SignIn, response: Response, db: DB) -> Token:
    _, token = auth.issue(db, data.username, data.password)
    response.headers["Cache-Control"] = "no-store"
    return Token(access_token=token)


@app.get("/api/auth/me", response_model=Identity)
def identity(user: Reader) -> Identity:
    return Identity(username=user.username, role=user.role)


@app.delete("/api/auth/session", status_code=204)
def sign_out(db: DB, user: Reader, token: Annotated[str, Depends(auth.get_token)]) -> Response:
    login = db.get(auth.Login, auth.token_hash(token))
    if login:
        db.delete(login)
        db.commit()
    response = Response(status_code=204)
    response.delete_cookie(
        auth.COOKIE, path="/api", secure=settings().secure_cookies, httponly=True, samesite="strict"
    )
    return response


def template_for(slug: str) -> Template:
    if slug not in TEMPLATES:
        raise HTTPException(404, "Unknown workflow.")
    return TEMPLATES[slug]


def current_options(slug: str, db: DB) -> dict[str, Any]:
    template = template_for(slug)
    stored = db.get(WorkflowConfig, slug)
    if stored:
        return stored.options
    return validate(template.config_schema, template.defaults).model_dump(mode="json")


@app.get("/api/workflows")
def workflows(db: DB, user: Reader) -> list[dict[str, Any]]:
    return [
        {
            "slug": slug,
            "title": template.title,
            "input_schema": template.input_schema.model_json_schema(),
            "config_schema": template.config_schema.model_json_schema(),
            "example": template.example,
            "options": current_options(slug, db),
        }
        for slug, template in TEMPLATES.items()
    ]


@app.put("/api/workflows/{slug}/config")
def configure(slug: str, data: Configure, db: DB, user: Admin) -> dict[str, Any]:
    options = validate(template_for(slug).config_schema, data.options).model_dump(mode="json")
    approval_plan(TEMPLATES[slug], slug, options, settings())
    for attempt in range(2):
        row = db.get(WorkflowConfig, slug)
        if row is None:
            db.add(WorkflowConfig(slug=slug, options=options, updated_by=user.username))
        else:
            row.options, row.updated_by, row.updated_at = options, user.username, now()
        try:
            db.commit()
            return {"options": options}
        except IntegrityError:
            db.rollback()
            if attempt:
                raise
    raise AssertionError("Unreachable configuration update")


@app.post("/api/workflows/{slug}/executions", response_model=ExecutionView, status_code=202)
def submit(slug: str, data: Submit, db: DB, user: Operator) -> Execution:
    template = template_for(slug)
    payload = validate(template.input_schema, data.input).model_dump(mode="json")
    try:
        canonical = json.dumps([slug, payload, data.options], sort_keys=True, allow_nan=False)
    except (ValueError, RecursionError) as exc:
        raise HTTPException(
            422, "Input must contain finite JSON values within supported nesting limits."
        ) from exc
    fingerprint = hashlib.sha256(canonical.encode()).hexdigest()

    def existing() -> Execution | None:
        if data.idempotency_key is None:
            return None
        row = db.scalar(
            select(Execution).where(
                Execution.requested_by == user.username,
                Execution.idempotency_key == data.idempotency_key,
            )
        )
        if row is not None and row.fingerprint != fingerprint:
            raise HTTPException(
                409, "That idempotency key was already used for a different request."
            )
        return row

    replay = existing()
    if replay:
        return replay
    options = current_options(slug, db)
    if data.options is not None:
        options = validate(template.config_schema, options | data.options).model_dump(mode="json")
    approval = approval_plan(template, slug, options, settings())
    row = Execution(
        workflow=slug,
        payload=payload,
        options=options,
        approval=approval,
        status="awaiting_approval" if approval else "queued",
        requested_by=user.username,
        fingerprint=fingerprint,
        idempotency_key=data.idempotency_key,
    )
    db.add(row)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        replay = existing()
        if replay:
            return replay
        raise
    logger.info(
        "Execution accepted", extra={"execution_id": row.id, "workflow": slug, "status": row.status}
    )
    return row


@app.get("/api/executions", response_model=list[ExecutionView])
def executions(
    db: DB,
    user: Reader,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
    offset: Annotated[int, Query(ge=0, le=100_000)] = 0,
    state: Annotated[str | None, Query(max_length=24)] = None,
) -> Iterable[Execution]:
    query = select(Execution)
    if state:
        query = query.where(Execution.status == state)
    return list(
        db.scalars(
            query.order_by(Execution.created_at.desc(), Execution.id.desc())
            .offset(offset)
            .limit(limit)
        )
    )


@app.get("/api/executions/{execution_id}", response_model=ExecutionDetail)
def execution(execution_id: str, db: DB, user: Operator) -> Execution:
    row = db.get(Execution, execution_id)
    if row is None:
        raise HTTPException(404, "Execution not found.")
    return row


@app.post("/api/executions/{execution_id}/approval", response_model=ExecutionView)
def approve(execution_id: str, data: Approval, db: DB, user: Admin) -> Execution:
    if not data.confirm:
        raise HTTPException(400, "Explicit confirmation is required.")
    row = db.get(Execution, execution_id)
    if row is None:
        raise HTTPException(404, "Execution not found.")
    if row.status != "awaiting_approval" or row.approval != approval_plan(
        template_for(row.workflow), row.workflow, row.options, settings()
    ):
        raise HTTPException(409, "Execution is no longer eligible for this approval.")
    changed = db.scalars(
        update(Execution)
        .where(Execution.id == execution_id, Execution.status == "awaiting_approval")
        .values(status="queued", approved_by=user.username, approved_at=now(), available_at=now())
        .returning(Execution)
    ).one_or_none()
    if changed is None:
        raise HTTPException(409, "The approval has already been processed.")
    db.commit()
    logger.info("Execution approved", extra={"execution_id": execution_id, "status": "queued"})
    return changed


@app.get("/api/ops/queue")
def queue_status(db: DB, user: Reader) -> dict[str, int | bool]:
    return queue_health(db, now(), settings().queue_alert_seconds)


@app.get("/api/stats")
def stats(db: DB, user: Reader) -> dict[str, Any]:
    counts = dict(
        db.execute(select(Execution.status, func.count()).group_by(Execution.status)).tuples().all()
    )
    usage = db.execute(
        select(
            Execution.provider,
            func.sum(Execution.input_tokens),
            func.sum(Execution.output_tokens),
            func.sum(Execution.estimated_cost_usd),
        )
        .where(Execution.provider.is_not(None))
        .group_by(Execution.provider)
    ).all()
    return {
        "counts": counts,
        "usage": [
            {
                "provider": name,
                "input_tokens": incoming,
                "output_tokens": outgoing,
                "estimated_cost_usd": round(cost, 8),
            }
            for name, incoming, outgoing, cost in usage
        ],
    }


@app.get("/api/errors", response_model=list[ExecutionView])
def recent_errors(db: DB, user: Reader) -> Iterable[Execution]:
    return list(
        db.scalars(
            select(Execution)
            .where(Execution.error_code.is_not(None))
            .order_by(Execution.created_at.desc(), Execution.id.desc())
            .limit(RECENT_LIMIT)
        )
    )
