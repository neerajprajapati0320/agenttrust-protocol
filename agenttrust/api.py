"""FastAPI REST service over AgentTrustService.

Run locally::

    uvicorn agenttrust.api:app --reload

Demo-mode key handling: ``POST /agents`` generates an Ed25519 identity
server-side and returns the private key exactly once so the demo flow can
dual-sign mandates. That is acceptable only for this simulated MVP. A hosted
production service must never custody agent private keys — agents sign
client-side and register only their public key.
"""

from __future__ import annotations

import base64
from typing import Optional

from cryptography.hazmat.primitives import serialization
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from .errors import (
    AgentTrustError,
    IdempotencyConflictError,
    InsufficientFundsError,
    InvalidTransitionError,
    NotFoundError,
    ValidationError,
)
from .service import AgentTrustService


class CreateAgentRequest(BaseModel):
    name: str
    principal: str
    initial_balance_minor: int = Field(default=0, ge=0)
    currency: str = "INR"


class CreateDealRequest(BaseModel):
    buyer_agent_id: str
    seller_agent_id: str
    title: str
    deliverables: list[str]
    acceptance_criteria: list[str]
    test_bundle: dict[str, str]
    amount_minor: int = Field(gt=0)
    currency: str = "INR"
    deadline: Optional[str] = None
    dispute_window_hours: int = Field(default=72, ge=0)
    timeout_default: str = "refund"
    idempotency_key: Optional[str] = None


class IdempotentRequest(BaseModel):
    idempotency_key: Optional[str] = None


class SubmitRequest(BaseModel):
    files: dict[str, str]
    idempotency_key: Optional[str] = None


class DisputeRequest(BaseModel):
    raised_by_agent_id: str
    reason: str
    idempotency_key: Optional[str] = None


class ResolveDisputeRequest(BaseModel):
    human_approved: bool = False


def _raise_http(exc: AgentTrustError) -> None:
    if isinstance(exc, NotFoundError):
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    if isinstance(
        exc, (InvalidTransitionError, InsufficientFundsError, IdempotencyConflictError)
    ):
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    if isinstance(exc, ValidationError):
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    raise HTTPException(status_code=400, detail=str(exc)) from exc


def create_app(service: Optional[AgentTrustService] = None) -> FastAPI:
    svc = service or AgentTrustService()
    app = FastAPI(
        title="AgentTrust Protocol (simulated escrow MVP)",
        version="0.1.0",
        description=(
            "Verified-delivery settlement for agent-to-agent digital work. "
            "SIMULATED escrow: no real money moves through this service."
        ),
    )
    app.state.service = svc

    @app.get("/health")
    def health() -> dict:
        return {"status": "ok", "simulated": True, "version": "0.1.0"}

    @app.post("/agents", status_code=201)
    def create_agent(request: CreateAgentRequest) -> dict:
        try:
            identity = svc.create_agent(
                request.name,
                request.principal,
                request.initial_balance_minor,
                request.currency,
            )
        except AgentTrustError as exc:
            _raise_http(exc)
        private_raw = identity.private_key.private_bytes(
            serialization.Encoding.Raw,
            serialization.PrivateFormat.Raw,
            serialization.NoEncryption(),
        )
        return {
            **identity.public_dict(),
            "balance_minor": svc.agent_balance(identity.agent_id, request.currency),
            "currency": request.currency.upper(),
            # Demo only: returned once so clients can sign. See module docstring.
            "private_key_b64_demo_only": base64.b64encode(private_raw).decode("ascii"),
            "simulated": True,
        }

    @app.get("/agents/{agent_id}")
    def get_agent(agent_id: str) -> dict:
        try:
            identity = svc.get_agent(agent_id)
        except AgentTrustError as exc:
            _raise_http(exc)
        return identity.public_dict()

    @app.get("/agents/{agent_id}/balance")
    def get_balance(agent_id: str, currency: str = "INR") -> dict:
        try:
            balance = svc.agent_balance(agent_id, currency)
        except AgentTrustError as exc:
            _raise_http(exc)
        return {
            "agent_id": agent_id,
            "balance_minor": balance,
            "currency": currency.upper(),
            "simulated": True,
        }

    @app.post("/deals", status_code=201)
    def create_deal(request: CreateDealRequest) -> dict:
        try:
            return svc.create_deal(**request.model_dump())
        except AgentTrustError as exc:
            _raise_http(exc)

    @app.get("/deals")
    def list_deals() -> list[dict]:
        return svc.list_deals()

    @app.get("/deals/{deal_id}")
    def get_deal(deal_id: str) -> dict:
        try:
            return svc.get_deal(deal_id)
        except AgentTrustError as exc:
            _raise_http(exc)

    @app.post("/deals/{deal_id}/fund")
    def fund_deal(deal_id: str, request: IdempotentRequest) -> dict:
        try:
            return svc.fund_deal(deal_id, idempotency_key=request.idempotency_key)
        except AgentTrustError as exc:
            _raise_http(exc)

    @app.post("/deals/{deal_id}/start")
    def start_work(deal_id: str) -> dict:
        try:
            return svc.start_work(deal_id)
        except AgentTrustError as exc:
            _raise_http(exc)

    @app.post("/deals/{deal_id}/submit")
    def submit(deal_id: str, request: SubmitRequest) -> dict:
        try:
            return svc.submit_deliverable(
                deal_id, request.files, idempotency_key=request.idempotency_key
            )
        except AgentTrustError as exc:
            _raise_http(exc)

    @app.post("/deals/{deal_id}/verify")
    def verify(deal_id: str, request: IdempotentRequest) -> dict:
        try:
            return svc.verify_deal(deal_id, idempotency_key=request.idempotency_key)
        except AgentTrustError as exc:
            _raise_http(exc)

    @app.post("/deals/{deal_id}/dispute")
    def dispute(deal_id: str, request: DisputeRequest) -> dict:
        try:
            return svc.raise_dispute(
                deal_id,
                request.raised_by_agent_id,
                request.reason,
                idempotency_key=request.idempotency_key,
            )
        except AgentTrustError as exc:
            _raise_http(exc)

    @app.post("/deals/{deal_id}/dispute/resolve")
    def resolve_dispute(deal_id: str, request: ResolveDisputeRequest) -> dict:
        try:
            return svc.resolve_dispute(
                deal_id, human_approved=request.human_approved
            )
        except AgentTrustError as exc:
            _raise_http(exc)

    @app.get("/deals/{deal_id}/evidence")
    def evidence(deal_id: str) -> dict:
        try:
            return svc.get_evidence(deal_id)
        except AgentTrustError as exc:
            _raise_http(exc)

    return app


app = create_app()
