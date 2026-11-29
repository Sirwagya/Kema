"""Create or reset a login account (use once KEMA_DEMO_AUTH=0 disables the seeded ones).

    python scripts/create_user.py USERNAME ROLE "Display Name"

ROLE is Manager, Staff or External. The password is read from the
KEMA_NEW_PASSWORD environment variable, or prompted for, so it never lands in
shell history or process listings. Minimum 12 characters.
"""
import getpass
import os
import secrets
import sys

from sqlalchemy import text

from app.core.security import hash_password
from app.db.session import engine

ROLES = ("Manager", "Staff", "External")


def main(argv: list[str]) -> int:
    if len(argv) != 4 or argv[2] not in ROLES:
        print(__doc__)
        return 2
    username, role, display = argv[1].strip().lower(), argv[2], argv[3].strip()
    password = os.environ.get("KEMA_NEW_PASSWORD") or getpass.getpass("Password: ")
    if len(password) < 12:
        print("Password must be at least 12 characters.")
        return 2
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO app_users (username, password_hash, display_name, role) VALUES (:u, :h, :d, :r) "
                "ON CONFLICT (username) DO UPDATE SET password_hash = EXCLUDED.password_hash, "
                "display_name = EXCLUDED.display_name, role = EXCLUDED.role"
            ),
            {"u": username, "h": hash_password(password, secrets.token_hex(8)), "d": display, "r": role},
        )
        conn.execute(text("DELETE FROM auth_sessions WHERE username = :u"), {"u": username})
    print(f"saved {role} account {username!r}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
