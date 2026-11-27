from datetime import UTC, datetime
from math import ceil
from typing import Annotated
from uuid import uuid4

from fastapi import APIRouter, Header, Request
from pydantic import BaseModel, Field
from sqlalchemy import text

from app.api.v1.accounts import Account, Admin, COOKIE, Db, digest, signed_in_account
from app.api.v1.inventory import BIN_ACCESS, ZONE_ACCESS, Category, workspace_params
from app.api.v1.onboarding import ApprovedCollector
from app.core.errors import ApiError

router = APIRouter()


class QrRequest(BaseModel):
    qr_token: str = Field(min_length=20, max_length=128)


class CheckIn(QrRequest):
    declared_category_code: Category | None = None


def find_bin(db: Db, token: str, *, workspace=None):
    scope = f" AND {ZONE_ACCESS}" if workspace is not None else ""
    bin_row = db.execute(text(f"""
        SELECT bins.id AS bin_id, bin_code, category_code, zones.name AS zone_name, bins.status
        FROM bins JOIN zones ON bins.zone_id = zones.id
        WHERE qr_token = :token{scope}
    """), {"token": token.strip(), **(workspace or {})}).mappings().one_or_none()
    if bin_row is None:
        raise ApiError(404, "QR_NOT_FOUND_OR_REVOKED", "This QR label is unknown or has been replaced.")
    return bin_row


@router.post("/public/bins/resolve")
def resolve_qr(payload: QrRequest, db: Db):
    return dict(find_bin(db, payload.qr_token))


@router.post("/collector/bins/resolve")
def resolve_collector_qr(payload: QrRequest, db: Db, member: ApprovedCollector):
    return dict(find_bin(db, payload.qr_token, workspace={
        "admin_id": member["admin_id"], "legacy": member["legacy_inventory_access"],
    }))


def actor(request: Request, db: Db):
    if request.cookies.get(COOKIE):
        account = signed_in_account(request, db)
        if account["role"] not in {"CITIZEN", "ADMIN"}:
            raise ApiError(403, "FORBIDDEN", "This account cannot record citizen check-ins.")
        return account["id"], account["id"]
    token = request.headers.get("x-anonymous-session", "")
    actor_id = db.execute(text("""
        SELECT id FROM web_sessions
        WHERE token_hash = :hash AND account_id IS NULL AND expires_at > now()
    """), {"hash": digest(token)}).scalar_one_or_none()
    if actor_id is None:
        raise ApiError(401, "AUTH_REQUIRED", "Start a guest session or sign in to check in.")
    return actor_id, None


def event(row):
    return {**row, "event_type": "DISPOSAL_INTERACTION"}


@router.post("/citizen/disposal-events", status_code=201)
def record(payload: CheckIn, request: Request, db: Db,
           idempotency_key: Annotated[str, Header(min_length=8, max_length=128)]):
    actor_id, account_id = actor(request, db)
    # The transaction lock covers both idempotency lookup and cooldown enforcement.
    db.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:actor, 0))"),
               {"actor": str(actor_id)})
    previous = db.execute(text("""
        SELECT id, bin_id, bin_code, accepted_at, declared_category_code
        FROM check_ins WHERE actor_id = :actor AND idempotency_key = :key
    """), {"actor": actor_id, "key": idempotency_key}).mappings().one_or_none()
    if previous:
        return event(previous)
    bin_row = find_bin(db, payload.qr_token)
    if bin_row["status"] != "ACTIVE":
        raise ApiError(422, "BIN_NOT_ACTIVE", "This bin is currently out of service.")
    latest = db.execute(text("""
        SELECT max(accepted_at) FROM check_ins WHERE actor_id = :actor AND bin_id = :bin_id
    """), {"actor": actor_id, "bin_id": bin_row["bin_id"]}).scalar_one()
    if latest:
        wait = ceil(300 - (datetime.now(UTC) - latest).total_seconds())
        if wait > 0:
            raise ApiError(429, "COOLDOWN_ACTIVE", f"Please wait {wait}s before checking in again.",
                           retry_after_seconds=wait)
    created = db.execute(text("""
        INSERT INTO check_ins (id, actor_id, account_id, bin_id, bin_code,
                               declared_category_code, idempotency_key)
        VALUES (:id, :actor_id, :account_id, :bin_id, :bin_code, :category, :key)
        RETURNING id, bin_id, bin_code, accepted_at, declared_category_code
    """), {"id": uuid4(), "actor_id": actor_id, "account_id": account_id,
           "bin_id": bin_row["bin_id"], "bin_code": bin_row["bin_code"],
           "category": payload.declared_category_code, "key": idempotency_key}).mappings().one()
    db.commit()
    return event(created)


@router.get("/citizen/disposal-events/me")
def history(account: Account, db: Db):
    if account["role"] != "CITIZEN":
        raise ApiError(403, "FORBIDDEN", "A citizen account is required.")
    items = db.execute(text("""
        SELECT id, bin_id, bin_code, accepted_at, declared_category_code
        FROM check_ins WHERE account_id = :account
        ORDER BY accepted_at DESC LIMIT 100
    """), {"account": account["id"]}).mappings()
    return {"items": [event(row) for row in items]}


@router.get("/admin/check-ins")
def recent_activity(db: Db, admin: Admin):
    items = db.execute(text(f"""
        SELECT id, bin_id, bin_code, accepted_at, declared_category_code
        FROM check_ins
        WHERE bin_id IN (SELECT id FROM bins WHERE {BIN_ACCESS})
        ORDER BY accepted_at DESC LIMIT 6
    """), workspace_params(admin)).mappings()
    return {"items": [event(row) for row in items]}
