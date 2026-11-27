"""Create one administrator on the configured database from a trusted terminal."""

from getpass import getpass
from uuid import uuid4

from pydantic import ValidationError
from sqlalchemy import create_engine, text
from sqlalchemy.pool import NullPool

from app.api.v1.accounts import new_join_code, password_hash
from app.api.v1.onboarding import AdminSignup
from app.core.config import database_url


def main():
    email = input("Administrator email: ")
    name = input("Display name: ")
    workspace = input("Workspace name: ")
    password = getpass("New password (at least 12 characters): ")
    if password != getpass("Confirm password: "):
        raise SystemExit("Passwords do not match.")
    try:
        account = AdminSignup(email=email, display_name=name, password=password, workspace_name=workspace)
    except ValidationError as error:
        raise SystemExit(error.errors(include_input=False)[0]["msg"]) from None

    engine = create_engine(database_url(direct=True), poolclass=NullPool)
    try:
        with engine.begin() as connection:
            created = connection.execute(text("""
                INSERT INTO accounts (id, email, display_name, password_hash, role, workspace_name, join_code)
                VALUES (:id, :email, :name, :hash, 'ADMIN', :workspace, :code)
                ON CONFLICT (email) DO NOTHING RETURNING id
            """), {"id": uuid4(), "email": account.email, "name": account.display_name,
                   "hash": password_hash(account.password), "workspace": account.workspace_name,
                   "code": new_join_code()}).scalar_one_or_none()
    finally:
        engine.dispose()
    if not created:
        raise SystemExit("That email already has an account. Existing roles were left intact.")
    print("Administrator account created.")


if __name__ == "__main__":
    main()
