"""authorizer: decides whether a card payment is approved.

It keeps no data, so you can scale it to any number of pods.
"""

import os
import secrets
import socket
from datetime import date

from fastapi import FastAPI
from pydantic import BaseModel, Field

from .rules import decide

POD_NAME = socket.gethostname()
# Highest amount approved per payment, in whole currency units.
APPROVAL_LIMIT_MINOR = int(float(os.getenv("APPROVAL_LIMIT", "5000")) * 100)

app = FastAPI(title="Card authorizer", version="1.0.0")


class AuthorizationRequest(BaseModel):
    pan: str
    expiry: str
    amount_minor: int = Field(gt=0)
    currency: str = Field(pattern="^[A-Z]{3}$")


class AuthorizationResponse(BaseModel):
    approved: bool
    response_code: str
    response_text: str
    auth_code: str | None
    pod: str


@app.get("/healthz")
def healthz() -> dict:
    return {"status": "ok", "pod": POD_NAME, "approval_limit": APPROVAL_LIMIT_MINOR / 100}


@app.post("/authorize")
def authorize(request: AuthorizationRequest) -> AuthorizationResponse:
    decision = decide(
        request.pan,
        request.expiry,
        request.amount_minor,
        APPROVAL_LIMIT_MINOR,
        date.today(),
    )
    return AuthorizationResponse(
        approved=decision.approved,
        response_code=decision.code,
        response_text=decision.text,
        auth_code=f"{secrets.randbelow(1_000_000):06d}" if decision.approved else None,
        pod=POD_NAME,
    )
