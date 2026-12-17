"""Run from backend: uv run python -m app.scripts.create_admin --help."""

import argparse
import asyncio
from getpass import getpass

from pydantic import ValidationError
from sqlalchemy.exc import IntegrityError

from app.database.session import AsyncSessionLocal, engine
from app.repositories.auth import AuthRepository
from app.schemas.auth import AdminCreate
from app.services.auth import AuthService


async def seed(data: AdminCreate):
    try:
        async with AsyncSessionLocal() as db:
            await AuthService(AuthRepository(db)).create_admin(data)
    finally:
        await engine.dispose()


def main():
    parser = argparse.ArgumentParser(description="Create an active Cloud Nexus administrator")
    parser.add_argument("--email", required=True)
    parser.add_argument("--name", required=True)
    parser.add_argument("--role", choices=["hr_admin", "sys_admin"], default="hr_admin")
    args = parser.parse_args()
    password = getpass("Password (12+ characters): ")
    if password != getpass("Confirm password: "):
        parser.error("Passwords do not match")
    try:
        data = AdminCreate(
            email=args.email, full_name=args.name.strip(), role=args.role, password=password
        )
        asyncio.run(seed(data))
    except ValidationError as exc:
        parser.error(str(exc.errors(include_input=False, include_url=False)))
    except (IntegrityError, ValueError):
        parser.error("Cannot create account. Check whether this email is registered.")
    print(f"Created {data.role} account for {data.email}")


if __name__ == "__main__":
    main()
