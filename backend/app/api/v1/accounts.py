import hashlib
import hmac
import os
import re
import secrets
from datetime import UTC, datetime, timedelta
from typing import Annotated
from uuid import uuid4

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.errors import ApiError
from app.db.session import get_session

router = APIRouter()
Db = Annotated[Session, Depends(get_session)]
COOKIE = "greentrack_session"
SESSION_LENGTH = timedelta(days=7)
EMAIL = re.compile(r"[^\s@]+@[^\s@.]+(?:\.[^\s@.]+)+")


class Login(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(min_length=1, max_length=128)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value):
        value = value.strip().lower()
        if not EMAIL.fullmatch(value):
            raise ValueError("Enter a valid email address.")
        return value


class Signup(Login):
    display_name: str = Field(min_length=1, max_length=80)
    password: str = Field(min_length=12, max_length=128)

    @field_validator("display_name", mode="before")
    @classmethod
    def strip_name(cls, value):
        return value.strip() if isinstance(value, str) else value


def digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def password_hash(password: str, salt: str | None = None) -> str:
    salt = salt or secrets.token_hex(16)
    hashed = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt),
                            n=2**15, r=8, p=3, maxmem=64 * 1024**2)
    return f"{salt}:{hashed.hex()}"


def limit(db: Session, key: str, maximum: int):
    row = db.execute(text("""
        INSERT INTO auth_limits (key, window_start, attempts) VALUES (:key, now(), 1)
        ON CONFLICT (key) DO UPDATE SET
            attempts = CASE WHEN auth_limits.window_start <= now() - interval '15 minutes'
                            THEN 1 ELSE auth_limits.attempts + 1 END,
            window_start = CASE WHEN auth_limits.window_start <= now() - interval '15 minutes'
                                THEN now() ELSE auth_limits.window_start END
        RETURNING attempts
    """), {"key": digest(key)}).scalar_one()
    db.commit()
    if row > maximum:
        raise ApiError(429, "TOO_MANY_ATTEMPTS", "Too many attempts. Try again in 15 minutes.")


def client_ip(request: Request) -> str:
    if os.getenv("VERCEL"):
        return request.headers.get("x-real-ip") or "unknown"
    return request.client.host if request.client else "unknown"


def cookies_secure(request: Request) -> bool:
    return bool(os.getenv("VERCEL")) or request.url.scheme == "https"


def create_session(db: Session, account_id, lifetime: timedelta):
    token = secrets.token_urlsafe(32)
    expires_at = datetime.now(UTC) + lifetime
    db.execute(text("""
        INSERT INTO web_sessions (id, token_hash, account_id, expires_at)
        VALUES (:id, :hash, :account_id, :expires_at)
    """), {"id": uuid4(), "hash": digest(token), "account_id": account_id,
           "expires_at": expires_at})
    return token, expires_at


def account_summary(account):
    return {key: account[key] for key in ("id", "display_name", "role")}


def new_join_code() -> str:
    return secrets.token_hex(8).upper()


def create_account(db: Session, payload: Signup, role: str, *, workspace_name: str | None = None):
    account = db.execute(text("""
        INSERT INTO accounts (id, email, display_name, password_hash, role, workspace_name, join_code)
        VALUES (:id, :email, :name, :hash, :role, :workspace, :code)
        ON CONFLICT (email) DO NOTHING RETURNING id, display_name, role
    """), {"id": uuid4(), "email": payload.email, "name": payload.display_name,
           "hash": password_hash(payload.password), "role": role, "workspace": workspace_name,
           "code": new_join_code() if role == "ADMIN" else None}).mappings().one_or_none()
    if account is None:
        raise ApiError(409, "EMAIL_IN_USE", "An account already uses this email. Sign in to continue.")
    return account


def revoke_session(db: Session, request: Request):
    if token := request.cookies.get(COOKIE):
        db.execute(text("DELETE FROM web_sessions WHERE token_hash = :hash"), {"hash": digest(token)})


def start_session(db: Session, request: Request, response: Response, account):
    revoke_session(db, request)
    token, expires_at = create_session(db, account["id"], SESSION_LENGTH)
    db.commit()
    response.set_cookie(COOKIE, token, httponly=True, secure=cookies_secure(request),
                        samesite="strict", path="/api/v1", expires=expires_at)
    return {"user": account_summary(account)}


def signed_in_account(request: Request, db: Db):
    token = request.cookies.get(COOKIE)
    account = None
    if token:
        account = db.execute(text("""
            SELECT accounts.id, accounts.display_name, accounts.role, accounts.legacy_inventory_access
            FROM web_sessions JOIN accounts ON accounts.id = web_sessions.account_id
            WHERE token_hash = :hash AND expires_at > now()
        """), {"hash": digest(token)}).mappings().one_or_none()
    if account is None:
        raise ApiError(401, "AUTH_REQUIRED", "Sign in to continue.")
    return account


Account = Annotated[dict, Depends(signed_in_account)]


def admin_account(account: Account):
    if account["role"] != "ADMIN":
        raise ApiError(403, "FORBIDDEN", "An administrator account is required.")
    return account


Admin = Annotated[dict, Depends(admin_account)]


@router.post("/auth/register", status_code=201)
def register(payload: Signup, request: Request, response: Response, db: Db):
    limit(db, "signup:" + client_ip(request), 20)
    return start_session(db, request, response, create_account(db, payload, "CITIZEN"))


@router.post("/auth/login")
def login(payload: Login, request: Request, response: Response, db: Db):
    ip = client_ip(request)
    limit(db, "login-ip:" + ip, 80)
    limit(db, f"login-source-email:{ip}:{payload.email}", 12)
    account = db.execute(text("""
        SELECT id, display_name, role, password_hash FROM accounts WHERE email = :email
    """), {"email": payload.email}).mappings().one_or_none()
    stored = account["password_hash"] if account else "0" * 32 + ":" + "0" * 128
    valid = hmac.compare_digest(password_hash(payload.password, stored.split(":")[0]), stored)
    if account is None or not valid:
        raise ApiError(401, "INVALID_CREDENTIALS", "Invalid email or password.")
    return start_session(db, request, response, account)


@router.post("/auth/logout", status_code=204)
def logout(request: Request, response: Response, db: Db):
    revoke_session(db, request)
    db.commit()
    response.delete_cookie(COOKIE, path="/api/v1", httponly=True,
                           secure=cookies_secure(request), samesite="strict")


@router.post("/auth/anonymous-sessions", status_code=201)
def anonymous_session(request: Request, db: Db):
    limit(db, "anonymous:" + client_ip(request), 120)
    token, expires_at = create_session(db, None, timedelta(days=1))
    db.commit()
    return {"session_token": token, "expires_at": expires_at}


@router.get("/me")
def me(account: Account):
    return {"user": account_summary(account)}
