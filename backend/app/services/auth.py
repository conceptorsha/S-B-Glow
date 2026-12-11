from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.errors import ConflictError, UnauthorizedError
from app.models import CustomerProfile, RevokedToken, User
from app.schemas.auth import RegisterIn
from app.security import DUMMY_PASSWORD_HASH, TokenClaims, hash_password, verify_password


def register_customer(db: Session, data: RegisterIn) -> User:
    email = data.email.lower()
    if db.scalar(select(User.id).where(User.email == email)) is not None:
        raise ConflictError("An account with this email already exists")

    user = User(
        email=email,
        password_hash=hash_password(data.password),
        is_active=True,
        is_admin=False,
        profile=CustomerProfile(
            first_name=data.first_name.strip(),
            last_name=data.last_name.strip(),
            phone=data.phone,
        ),
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError as exc:  # two registrations with the same email at the same moment
        db.rollback()
        raise ConflictError("An account with this email already exists") from exc
    db.refresh(user)
    return user


def authenticate(db: Session, email: str, password: str) -> User:
    user = db.scalar(select(User).where(User.email == email.lower()))
    if user is None:
        verify_password(password, DUMMY_PASSWORD_HASH)  # keep timing the same as a real check
        raise UnauthorizedError("Incorrect email or password")
    if not verify_password(password, user.password_hash):
        raise UnauthorizedError("Incorrect email or password")
    if not user.is_active:
        raise UnauthorizedError("This account is disabled")
    return user


def revoke_token(db: Session, claims: TokenClaims) -> None:
    """Mark the token as logged out. Expired revoked tokens are pruned at the same time."""
    if db.get(RevokedToken, claims.jti) is None:
        db.add(RevokedToken(jti=claims.jti, expires_at=claims.expires_at))
    db.execute(
        RevokedToken.__table__.delete().where(RevokedToken.expires_at < datetime.now(UTC))
    )
    db.commit()


def is_revoked(db: Session, jti: str) -> bool:
    return db.get(RevokedToken, jti) is not None
