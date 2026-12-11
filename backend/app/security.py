"""Password hashing and JWT access tokens."""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import jwt
from pwdlib import PasswordHash

from app.config import get_settings

ALGORITHM = "HS256"
_password_hash = PasswordHash.recommended()  # Argon2id


def hash_password(password: str) -> str:
    return _password_hash.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    return _password_hash.verify(password, password_hash)


# Used when no account matches, so a failed login costs the same time either way.
DUMMY_PASSWORD_HASH = hash_password("not-a-real-password")


@dataclass(frozen=True)
class IssuedToken:
    token: str
    jti: str
    expires_at: datetime


@dataclass(frozen=True)
class TokenClaims:
    user_id: uuid.UUID
    jti: str
    expires_at: datetime


def create_access_token(user_id: uuid.UUID) -> IssuedToken:
    settings = get_settings()
    now = datetime.now(UTC)
    expires_at = now + timedelta(minutes=settings.access_token_expire_minutes)
    jti = uuid.uuid4().hex
    payload = {"sub": str(user_id), "jti": jti, "iat": now, "exp": expires_at}
    token = jwt.encode(payload, settings.secret_key, algorithm=ALGORITHM)
    return IssuedToken(token=token, jti=jti, expires_at=expires_at)


def decode_access_token(token: str) -> TokenClaims:
    """Raises jwt.PyJWTError if the signature is wrong, the token is expired, or it is malformed."""
    payload = jwt.decode(token, get_settings().secret_key, algorithms=[ALGORITHM])
    return TokenClaims(
        user_id=uuid.UUID(payload["sub"]),
        jti=payload["jti"],
        expires_at=datetime.fromtimestamp(payload["exp"], tz=UTC),
    )
