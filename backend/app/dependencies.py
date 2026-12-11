"""Shared FastAPI dependencies: database session, authentication, roles, payment provider."""

from dataclasses import dataclass
from functools import lru_cache

import jwt
from fastapi import Depends
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.errors import ForbiddenError, ServiceUnavailableError, UnauthorizedError
from app.models import User
from app.payments.base import PaymentProvider
from app.payments.stripe_provider import StripeProvider
from app.security import TokenClaims, decode_access_token
from app.services.auth import is_revoked

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/login")

@dataclass(frozen=True)
class CurrentAuth:
    user: User
    claims: TokenClaims


def get_current_auth(
    token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)
) -> CurrentAuth:
    invalid = UnauthorizedError("Invalid or expired token")
    try:
        claims = decode_access_token(token)
    except jwt.PyJWTError:
        raise invalid from None
    if is_revoked(db, claims.jti):
        raise UnauthorizedError("This token has been logged out")
    user = db.get(User, claims.user_id)
    if user is None or not user.is_active:
        raise invalid
    return CurrentAuth(user=user, claims=claims)


def get_current_user(auth: CurrentAuth = Depends(get_current_auth)) -> User:
    return auth.user


def get_admin_user(user: User = Depends(get_current_user)) -> User:
    if not user.is_admin:
        raise ForbiddenError("Admin role required")
    return user


@lru_cache
def _stripe_provider() -> PaymentProvider:
    settings = get_settings()
    if not settings.stripe_secret_key or not settings.stripe_webhook_secret:
        raise ServiceUnavailableError("Payments are not configured on this server")
    return StripeProvider(settings.stripe_secret_key, settings.stripe_webhook_secret)


def get_payment_provider() -> PaymentProvider:
    return _stripe_provider()

