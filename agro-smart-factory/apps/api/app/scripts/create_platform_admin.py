"""Create (or reset) a platform administrator.

Usage:
    uv run python -m app.scripts.create_platform_admin --email ops@example.com --name "Ops"
The password is read from the PLATFORM_ADMIN_PASSWORD environment variable, or prompted (never echoed,
never passed on the command line where it would land in shell history).
"""

import argparse
import getpass
import os
import sys

from sqlalchemy import func, select

from app.core.db import session_scope
from app.core.security import hash_password
from app.models.identity import User
from app.services.admin import sync_permissions_and_roles


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--email", required=True)
    parser.add_argument("--name", default="Administrateur plateforme")
    parser.add_argument("--reset-password", action="store_true", help="Reset the password if the user exists")
    args = parser.parse_args(argv)
    password = os.environ.get("PLATFORM_ADMIN_PASSWORD") or getpass.getpass("Mot de passe (12 caractères min.) : ")
    if len(password) < 12:
        print("Mot de passe trop court (12 caractères minimum).", file=sys.stderr)
        return 2
    email = args.email.strip().lower()
    with session_scope() as db:
        sync_permissions_and_roles(db)
        user = db.scalars(select(User).where(func.lower(User.email) == email)).first()
        if user is None:
            db.add(
                User(email=email, full_name=args.name, password_hash=hash_password(password), is_platform_admin=True)
            )
            print(f"Administrateur plateforme créé : {email}")
        else:
            user.is_platform_admin = True
            if args.reset_password:
                user.password_hash = hash_password(password)
            print(
                f"Utilisateur existant promu administrateur plateforme : {email}"
                + (" (mot de passe réinitialisé)" if args.reset_password else "")
            )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
