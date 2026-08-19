from __future__ import annotations

import bcrypt


ROLE_PERMISSIONS = {
    "ADMIN": {
        "view",
        "upload_csv",
        "create_company",
        "edit_company",
        "archive_company",
        "delete_company",
    },
    "PARTNER": {"view", "upload_csv", "create_company", "edit_company"},
    "INVESTMENT_MANAGER": {"view", "upload_csv", "create_company", "edit_company"},
    "INTERN": {"view", "upload_csv"},
    "VIEWER": {"view"},
}


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except ValueError:
        return False


def can(role: str, permission: str) -> bool:
    return permission in ROLE_PERMISSIONS.get(role, set())
