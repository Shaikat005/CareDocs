"""Create the first development user.

Example:
    python -m app.cli.create_user --email analyst@example.com --password 'a-long-secret'
"""

from __future__ import annotations

import argparse
import sys

from sqlalchemy.exc import IntegrityError

from app.core.config import get_settings
from app.db.session import session_scope
from app.services.auth import AuthService, normalize_email


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Create a CareDocs user")
    parser.add_argument("--email", required=True)
    parser.add_argument("--password", required=True)
    args = parser.parse_args(argv)
    email = normalize_email(args.email)
    if "@" not in email or len(args.password) < 8:
        print("Provide a valid email and a password of at least 8 characters.", file=sys.stderr)
        return 2
    settings = get_settings()
    try:
        with session_scope() as session:
            AuthService(session, settings).create_user(email, args.password)
    except IntegrityError:
        print("A user with that email already exists.", file=sys.stderr)
        return 1
    print(f"Created {email}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
