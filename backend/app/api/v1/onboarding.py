from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, StringConstraints, field_validator
from sqlalchemy import text

from app.api.v1.accounts import Account, Admin, Db, Signup, client_ip, create_account, limit, start_session
from app.core.errors import ApiError

router = APIRouter()


class AdminSignup(Signup):
    workspace_name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]


class CollectorSignup(Signup):
    join_code: Annotated[str, StringConstraints(pattern=r"^[A-F0-9]{16}$")]

    @field_validator("join_code", mode="before")
    @classmethod
    def normalize_code(cls, value):
        return "".join(value.replace("-", "").split()).upper() if isinstance(value, str) else value


class Decision(BaseModel):
    status: Literal["APPROVED", "DECLINED"]


@router.post("/auth/register/admin", status_code=201)
def register_admin(payload: AdminSignup, request: Request, response: Response, db: Db):
    limit(db, "signup:" + client_ip(request), 20)
    account = create_account(db, payload, "ADMIN", workspace_name=payload.workspace_name)
    return start_session(db, request, response, account)


@router.post("/auth/register/collector", status_code=201)
def register_collector(payload: CollectorSignup, request: Request, response: Response, db: Db):
    limit(db, "signup:" + client_ip(request), 20)
    admin = db.execute(text("""
        SELECT id FROM accounts WHERE role = 'ADMIN' AND join_code = :code
    """), {"code": payload.join_code}).scalar_one_or_none()
    if admin is None:
        raise ApiError(422, "INVALID_JOIN_CODE", "That admin code was not found. Check the code and try again.")
    account = create_account(db, payload, "COLLECTOR")
    db.execute(text("""
        INSERT INTO collector_memberships (collector_id, admin_id) VALUES (:collector, :admin)
    """), {"collector": account["id"], "admin": admin})
    return start_session(db, request, response, account)


@router.get("/admin/workspace")
def admin_workspace(db: Db, admin: Admin):
    row = db.execute(text("""
        SELECT workspace_name, join_code FROM accounts WHERE id = :id
    """), {"id": admin["id"]}).mappings().one()
    return dict(row)


@router.get("/admin/collector-requests")
def list_requests(db: Db, admin: Admin):
    rows = db.execute(text("""
        SELECT collector_id, accounts.display_name, accounts.email, status, requested_at
        FROM collector_memberships JOIN accounts ON accounts.id = collector_id
        WHERE admin_id = :id
        ORDER BY (status = 'PENDING') DESC, requested_at DESC
    """), {"id": admin["id"]}).mappings()
    return {"items": [dict(row) for row in rows]}


@router.patch("/admin/collector-requests/{collector_id}")
def decide_request(collector_id: UUID, decision: Decision, db: Db, admin: Admin):
    status = db.execute(text("""
        UPDATE collector_memberships SET status = :status, decided_at = now()
        WHERE collector_id = :collector AND admin_id = :admin AND status = 'PENDING'
        RETURNING status
    """), {"status": decision.status, "collector": collector_id, "admin": admin["id"]}).scalar_one_or_none()
    if status is None:
        status = db.execute(text("""
            SELECT status FROM collector_memberships WHERE collector_id = :collector AND admin_id = :admin
        """), {"collector": collector_id, "admin": admin["id"]}).scalar_one_or_none()
        if status is None:
            raise ApiError(404, "REQUEST_NOT_FOUND", "This request is unavailable.")
        if status != decision.status:
            raise ApiError(409, "REQUEST_ALREADY_REVIEWED", "This request has already been reviewed.")
    db.commit()
    return {"status": status}


def membership(db: Db, account: Account):
    if account["role"] != "COLLECTOR":
        raise ApiError(403, "FORBIDDEN", "A collector account is required.")
    row = db.execute(text("""
        SELECT status, workspace_name, admin_id, legacy_inventory_access
        FROM collector_memberships JOIN accounts ON accounts.id = admin_id
        WHERE collector_id = :collector
    """), {"collector": account["id"]}).mappings().one_or_none()
    if row is None:
        raise ApiError(403, "MEMBERSHIP_REQUIRED", "This account has no collector workspace.")
    return row


def approved_membership(member: Annotated[dict, Depends(membership)]):
    if member["status"] != "APPROVED":
        raise ApiError(403, "COLLECTOR_INACTIVE", "Your admin must approve your collector account.")
    return member


ApprovedCollector = Annotated[dict, Depends(approved_membership)]


@router.get("/collector/membership")
def collector_membership(member: Annotated[dict, Depends(membership)]):
    return {"status": member["status"], "workspace_name": member["workspace_name"]}
