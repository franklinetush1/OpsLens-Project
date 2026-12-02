
import os
from datetime import datetime, timedelta, timezone
from typing import cast
from uuid import UUID

import jwt
from pwdlib import PasswordHash
from dotenv import load_dotenv


password_hash = PasswordHash.recommended()

ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 30

load_dotenv()

SECRET_KEY = os.getenv("JWT_SECRET_KEY")

if not SECRET_KEY:
    raise RuntimeError("JWT_SECRET_KEY is not configured")


def hash_password(password: str) -> str:
    return password_hash.hash(password)


def verify_password(password: str, hashed_password: str) -> bool:
    return password_hash.verify(password, hashed_password)


def create_access_token(user_id: UUID) -> str:
    expires_at = datetime.now(timezone.utc) + timedelta(
        minutes=ACCESS_TOKEN_EXPIRE_MINUTES
    )

    payload = {
        "sub": str(user_id),
        "exp": expires_at
    }

    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)


def decode_access_token(token: str) -> UUID | None:
    try:
        payload = cast(
            dict[str, object],
            jwt.decode(
                token,
                SECRET_KEY,
                algorithms=[ALGORITHM]
            )
        )

        subject = payload.get("sub")

        if not isinstance(subject, str):
            return None

        return UUID(subject)

    except (jwt.InvalidTokenError, ValueError):
        return None
