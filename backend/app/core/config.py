import os
from pathlib import Path

from dotenv import dotenv_values
from sqlalchemy.engine import URL, make_url


def database_url(*, direct: bool = False) -> URL:
    env_path = Path(__file__).resolve().parents[2] / ".env"
    keys = ("DATABASE_URL_UNPOOLED", "DATABASE_URL") if direct else ("DATABASE_URL",)
    local = dotenv_values(env_path)
    value = next((os.environ.get(key) or local.get(key) for key in keys
                  if os.environ.get(key) or local.get(key)), None)
    if not value:
        raise ValueError("Set DATABASE_URL in backend/.env or the environment.")
    url = make_url(value)
    if url.drivername == "postgresql":
        url = url.set(drivername="postgresql+psycopg")
    if url.drivername != "postgresql+psycopg":
        raise ValueError("DATABASE_URL must use the postgresql+psycopg driver.")
    return url
