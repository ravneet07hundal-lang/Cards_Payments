"""payments-api: takes a payment, asks the authorizer, stores the result."""

import logging
import os
import socket
import time
from contextlib import asynccontextmanager
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

import httpx
import psycopg
from fastapi import FastAPI, Header, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from psycopg_pool import PoolTimeout
from pydantic import BaseModel, Field

from . import db
from .cards import TEST_CARDS

log = logging.getLogger("uvicorn.error")

POD_NAME = socket.gethostname()
AUTHORIZER_URL = os.getenv("AUTHORIZER_URL", "http://localhost:8081")

# No keep-alive: a reused connection would stick to one authorizer pod, and the
# demo is meant to show payments spreading across pods when you scale up.
authorizer = httpx.Client(
    base_url=AUTHORIZER_URL,
    timeout=httpx.Timeout(3.0),
    limits=httpx.Limits(max_keepalive_connections=0),
)


@asynccontextmanager
async def lifespan(_: FastAPI):
    db.pool.open()  # connects in the background, so the pod starts even if the database is down
    yield
    db.pool.close()
    authorizer.close()


app = FastAPI(
    title="Cards payment API",
    version="1.0.0",
    description="Demo service. Published test cards only.",
    docs_url="/api/docs",
    openapi_url="/api/openapi.json",
    redoc_url=None,
    lifespan=lifespan,
)


@app.exception_handler(psycopg.OperationalError)
@app.exception_handler(PoolTimeout)
def database_down(_: Request, error: Exception) -> JSONResponse:
    log.warning("Database not reachable: %s", type(error).__name__)
    return JSONResponse(
        {"detail": "The database is not reachable. No payment was taken."}, status_code=503
    )


@app.exception_handler(RequestValidationError)
def invalid_request(_: Request, error: RequestValidationError) -> JSONResponse:
    first = error.errors()[0]
    field = ".".join(str(part) for part in first["loc"][1:])
    return JSONResponse({"detail": f"{field}: {first['msg']}"}, status_code=422)


class PaymentRequest(BaseModel):
    card_token: str = Field(examples=["tok_visa"])
    amount: Decimal = Field(gt=0, le=1_000_000, decimal_places=2, examples=["49.99"])
    currency: Literal["USD", "EUR", "GBP", "INR"] = "USD"
    merchant: str = Field(default="Demo store", min_length=1, max_length=60)


class Payment(BaseModel):
    id: UUID
    merchant: str
    card_brand: str
    card_last4: str
    amount: Decimal
    currency: str
    status: str
    response_code: str | None
    response_text: str | None
    auth_code: str | None
    api_pod: str
    authorizer_pod: str | None
    created_at: datetime


class PaymentResult(Payment):
    timings_ms: dict[str, float]


def to_payment(row: dict) -> dict:
    return {**row, "amount": Decimal(row["amount_minor"]) / 100}


def ask_authorizer(card, amount_minor: int, currency: str) -> dict:
    """Return the issuer decision, or code 91 when the authorizer does not answer.

    91 means "issuer or switch inoperative". One failing service gives a clean
    decline instead of an error page.
    """
    try:
        response = authorizer.post(
            "/authorize",
            json={
                "pan": card.pan,
                "expiry": card.expiry,
                "amount_minor": amount_minor,
                "currency": currency,
            },
        )
        response.raise_for_status()
        return response.json()
    except httpx.HTTPError as error:
        log.warning("Authorizer did not answer: %s", type(error).__name__)
        return {
            "approved": False,
            "response_code": "91",
            "response_text": "Authorizer not available",
            "auth_code": None,
            "pod": None,
        }


@app.get("/healthz", include_in_schema=False)
def healthz() -> dict:
    """Liveness: the process is running. Does not depend on other services."""
    return {"status": "ok"}


@app.get("/readyz", include_in_schema=False)
def readyz() -> dict:
    """Readiness: the tables exist. Needs the database once, at the first start.

    After that a database outage does not take this pod out of service. It keeps
    answering with a clear 503, and the page shows which tier is down.
    """
    db.ensure_schema()
    return {"status": "ready"}


@app.get("/api/status")
def status() -> dict:
    """Health of each tier, and which pod answered. The page polls this."""
    result = {"payments_api": {"ok": True, "pod": POD_NAME}}
    try:
        health = authorizer.get("/healthz").raise_for_status().json()
        result["authorizer"] = {
            "ok": True, "pod": health["pod"], "approval_limit": health["approval_limit"],
        }
    except httpx.HTTPError:
        result["authorizer"] = {"ok": False, "pod": None}
    try:
        result["database"] = {"ok": True, **db.database_info()}
    except (psycopg.Error, PoolTimeout):
        result["database"] = {"ok": False}
    return result


@app.get("/api/test-cards")
def test_cards() -> list[dict]:
    return [card.public() for card in TEST_CARDS.values()]


@app.post("/api/payments", status_code=201)
def create_payment(
    request: PaymentRequest,
    idempotency_key: Annotated[str | None, Header(max_length=100)] = None,
) -> PaymentResult:
    card = TEST_CARDS.get(request.card_token)
    if card is None:
        raise HTTPException(422, "Unknown card token. GET /api/test-cards lists the valid ones.")
    amount_minor = int(request.amount * 100)

    started = time.perf_counter()
    row, is_new = db.insert_pending(
        idempotency_key=idempotency_key,
        merchant=request.merchant,
        brand=card.brand,
        last4=card.last4,
        amount_minor=amount_minor,
        currency=request.currency,
        api_pod=POD_NAME,
    )
    stored = time.perf_counter()
    decided = stored
    if is_new:
        decision = ask_authorizer(card, amount_minor, request.currency)
        decided = time.perf_counter()
        row = db.record_decision(
            row["id"],
            approved=decision["approved"],
            code=decision["response_code"],
            text=decision["response_text"],
            auth_code=decision["auth_code"],
            authorizer_pod=decision["pod"],
        )
    finished = time.perf_counter()

    return PaymentResult(
        **to_payment(row),
        timings_ms={
            "authorizer": round((decided - stored) * 1000, 1),
            "database": round((stored - started + finished - decided) * 1000, 1),
            "total": round((finished - started) * 1000, 1),
        },
    )


@app.get("/api/payments")
def payments(limit: Annotated[int, Query(ge=1, le=100)] = 25) -> list[Payment]:
    return [Payment(**to_payment(row)) for row in db.list_payments(limit)]


def change_status(payment_id: UUID, expected: str, new: str) -> Payment:
    row = db.move_status(payment_id, expected=expected, new=new)
    if row is None:
        current = db.get_payment(payment_id)
        if current is None:
            raise HTTPException(404, "Payment not found.")
        raise HTTPException(
            409, f"This payment is {current['status'].lower()}, not {expected.lower()}."
        )
    return Payment(**to_payment(row))


@app.post("/api/payments/{payment_id}/capture")
def capture(payment_id: UUID) -> Payment:
    """Take the money for an approved payment."""
    return change_status(payment_id, "APPROVED", "CAPTURED")


@app.post("/api/payments/{payment_id}/refund")
def refund(payment_id: UUID) -> Payment:
    """Return the money for a captured payment."""
    return change_status(payment_id, "CAPTURED", "REFUNDED")
