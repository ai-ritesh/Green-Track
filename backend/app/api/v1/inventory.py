import json
import secrets
from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.api.v1.accounts import Admin, Db
from app.core.errors import ApiError

router = APIRouter(prefix="/admin")
Category = Literal["WET", "PLASTIC", "PAPER", "METAL_GLASS", "OTHER"]
BinStatus = Literal["ACTIVE", "INACTIVE", "DAMAGED", "RELOCATED", "DECOMMISSIONED"]
ZoneStatus = Literal["ACTIVE", "INACTIVE"]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
Code = Annotated[str, StringConstraints(strip_whitespace=True, to_upper=True, min_length=1, max_length=80)]
Capacity = Annotated[float, Field(gt=0, le=100000)]
BIN_FIELDS = "id, bin_code, zone_id, category_code, capacity_litres, location, status"
ZONE_FIELDS = "id, name, description, status, center"
ZONE_ACCESS = "(owner_id = :admin_id OR (owner_id IS NULL AND :legacy))"
BIN_ACCESS = f"zone_id IN (SELECT id FROM zones WHERE {ZONE_ACCESS})"
BIN_CODE_CONSTRAINTS = {"bins_workspace_code_unique", "bins_legacy_code_unique", "bins_bin_code_key"}


def workspace_params(admin):
    return {"admin_id": admin["id"], "legacy": admin["legacy_inventory_access"]}


def bin_conflict(error: IntegrityError):
    constraint = getattr(getattr(error.orig, "diag", None), "constraint_name", None)
    if constraint in BIN_CODE_CONSTRAINTS:
        raise ApiError(409, "DUPLICATE_BIN_CODE", "A bin in this workspace already uses this code.") from None


class Coordinate(BaseModel):
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)


class ZoneCreate(BaseModel):
    name: Name
    description: str = Field("", max_length=1000)
    center: Coordinate | None = None


class ZoneUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: Name | None = None
    description: str | None = Field(None, max_length=1000)
    status: ZoneStatus | None = None


class BinCreate(BaseModel):
    bin_code: Code
    zone_id: UUID
    category_code: Category
    capacity_litres: Capacity
    location: Coordinate


class BinUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    zone_id: UUID | None = None
    category_code: Category | None = None
    capacity_litres: Capacity | None = None
    location: Coordinate | None = None
    status: BinStatus | None = None


def token():
    return "gt_qr_" + secrets.token_urlsafe(24)


def require_row(row, kind: str):
    if row is None:
        raise ApiError(404, f"{kind.upper()}_NOT_FOUND", f"{kind} not found.")
    return dict(row)


def require_zone(db: Db, zone_id: UUID, admin: Admin):
    existing = db.execute(text(f"SELECT id FROM zones WHERE id = :id AND {ZONE_ACCESS}"),
                          {"id": zone_id, **workspace_params(admin)}).scalar_one_or_none()
    if existing is None:
        raise ApiError(404, "ZONE_NOT_FOUND", "Zone not found.")


@router.get("/zones")
def list_zones(db: Db, admin: Admin):
    rows = db.execute(text(f"SELECT {ZONE_FIELDS} FROM zones WHERE {ZONE_ACCESS} ORDER BY name"),
                      workspace_params(admin)).mappings()
    return {"items": [dict(row) for row in rows]}


@router.post("/zones", status_code=201)
def create_zone(payload: ZoneCreate, db: Db, admin: Admin):
    created = db.execute(text(f"""
        INSERT INTO zones (id, name, description, center, owner_id)
        VALUES (:id, :name, :description, CAST(:center AS jsonb), :owner_id) RETURNING {ZONE_FIELDS}
    """), {"id": uuid4(), "name": payload.name, "description": payload.description, "owner_id": admin["id"],
           "center": payload.center.model_dump_json() if payload.center else None}).mappings().one()
    db.commit()
    return dict(created)


def update_record(db: Db, table: Literal["zones", "bins"], columns: str, kind: str, row_id: UUID,
                  changes: dict, admin: Admin):
    # Keys come exclusively from the validated ZoneUpdate or BinUpdate fields.
    clauses = [f"{key} = :{key}" for key in changes if key != "location"]
    if "location" in changes:
        changes["location"] = json.dumps(changes["location"])
        clauses.append("location = CAST(:location AS jsonb)")
    scope = ZONE_ACCESS if table == "zones" else BIN_ACCESS
    where = f"id = :id AND {scope}"
    if clauses:
        statement = f"UPDATE {table} SET {', '.join(clauses)} WHERE {where} RETURNING {columns}"
    else:
        statement = f"SELECT {columns} FROM {table} WHERE {where}"
    values = {"id": row_id, **changes, **workspace_params(admin)}
    result = require_row(db.execute(text(statement), values).mappings().one_or_none(), kind)
    db.commit()
    return result


@router.patch("/zones/{zone_id}")
def update_zone(zone_id: UUID, payload: ZoneUpdate, db: Db, admin: Admin):
    return update_record(db, "zones", ZONE_FIELDS, "Zone", zone_id, payload.model_dump(exclude_none=True), admin)


@router.get("/bins")
def list_bins(db: Db, admin: Admin, zone_id: UUID | None = None,
              category_code: Category | None = None, status: BinStatus | None = None):
    filters = {key: value for key, value in
               {"zone_id": zone_id, "category_code": category_code, "status": status}.items()
               if value is not None}
    where = " AND ".join([BIN_ACCESS, *(f"{key} = :{key}" for key in filters)])
    statement = f"SELECT {BIN_FIELDS} FROM bins WHERE {where} ORDER BY bin_code"
    rows = db.execute(text(statement), {**workspace_params(admin), **filters}).mappings()
    return {"items": [dict(row) for row in rows]}


@router.post("/bins", status_code=201)
def create_bin(payload: BinCreate, db: Db, admin: Admin):
    require_zone(db, payload.zone_id, admin)
    qr = token()
    try:
        created = db.execute(text(f"""
            INSERT INTO bins (id, bin_code, zone_id, category_code, capacity_litres, location, qr_token)
            VALUES (:id, :bin_code, :zone_id, :category_code, :capacity_litres, CAST(:location AS jsonb), :qr)
            RETURNING {BIN_FIELDS}
        """), {**payload.model_dump(), "id": uuid4(), "location": payload.location.model_dump_json(),
               "qr": qr}).mappings().one()
    except IntegrityError as error:
        bin_conflict(error)
        raise
    db.commit()
    return {"bin": dict(created), "qr_token": qr, "qr_payload": qr}


@router.get("/bins/{bin_id}")
def get_bin(bin_id: UUID, db: Db, admin: Admin):
    return require_row(db.execute(text(f"SELECT {BIN_FIELDS} FROM bins WHERE id = :id AND {BIN_ACCESS}"),
                                  {"id": bin_id, **workspace_params(admin)}).mappings().one_or_none(), "Bin")


@router.patch("/bins/{bin_id}")
def update_bin(bin_id: UUID, payload: BinUpdate, db: Db, admin: Admin):
    if payload.zone_id:
        require_zone(db, payload.zone_id, admin)
    try:
        return update_record(db, "bins", BIN_FIELDS, "Bin", bin_id, payload.model_dump(exclude_none=True), admin)
    except IntegrityError as error:
        bin_conflict(error)
        raise


@router.get("/bins/{bin_id}/qr")
def get_qr(bin_id: UUID, db: Db, admin: Admin):
    row = require_row(db.execute(text(f"SELECT qr_token FROM bins WHERE id = :id AND {BIN_ACCESS}"),
                                  {"id": bin_id, **workspace_params(admin)}).mappings().one_or_none(), "Bin")
    return {**row, "qr_payload": row["qr_token"]}


@router.post("/bins/{bin_id}/qr/rotate")
def rotate_qr(bin_id: UUID, db: Db, admin: Admin):
    qr = token()
    row = require_row(db.execute(text(f"""
        UPDATE bins SET qr_token = :qr WHERE id = :id AND {BIN_ACCESS}
        RETURNING id AS bin_id, now() AS rotated_at
    """), {"id": bin_id, "qr": qr, **workspace_params(admin)}).mappings().one_or_none(), "Bin")
    db.commit()
    return {**row, "qr_token": qr, "qr_payload": qr}
