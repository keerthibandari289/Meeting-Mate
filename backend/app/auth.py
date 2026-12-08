from datetime import datetime, timedelta, timezone as dt_timezone
import os
import secrets

import bcrypt
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
import jwt

from app.database import ValidationError
from app.user_repository import get_user_by_id

JWT_ALGORITHM = "HS256"
DEFAULT_JWT_EXPIRE_MINUTES = 60
MIN_JWT_SECRET_BYTES = 32
_PRODUCTION_ENV_NAMES = {"production", "prod"}
_PLACEHOLDER_JWT_SECRETS = {
    "replace_with_a_long_random_secret_key",
    "your_jwt_secret_here",
    "changeme",
    "secret",
}

# Process-local fallback secret used ONLY in development/test when JWT_SECRET_KEY is unset.
_EPHEMERAL_JWT_SECRET = secrets.token_urlsafe(32)
_BEARER_SCHEME = HTTPBearer(auto_error=False)


class AuthenticationError(Exception):
    """Raised when credentials or JWT access tokens are missing, invalid, or expired."""


class AuthorizationError(Exception):
    """Raised when an authenticated user attempts to access another user's resource."""


def is_production_env():
    """Return True when the runtime environment indicates production deployment."""
    for env_key in ("APP_ENV", "ENVIRONMENT", "MEETING_MATE_ENV"):
        val = os.getenv(env_key, "").strip().lower()
        if val in _PRODUCTION_ENV_NAMES:
            return True
    return False


def validate_jwt_configuration():
    """
    Validate JWT signing secret configuration.

    In production (APP_ENV/ENVIRONMENT/MEETING_MATE_ENV=production|prod), requires an
    explicit non-placeholder JWT_SECRET_KEY of at least 32 UTF-8 bytes and never falls back
    to an ephemeral random secret. In non-production dev/test runs, uses an explicit
    JWT_SECRET_KEY if provided or falls back to a process-local 256-bit ephemeral secret.
    """
    env_secret = os.getenv("JWT_SECRET_KEY", "").strip()
    if is_production_env():
        if not env_secret:
            raise RuntimeError(
                "JWT_SECRET_KEY must be configured in production (minimum 32 bytes)."
            )
        if env_secret.lower() in _PLACEHOLDER_JWT_SECRETS:
            raise RuntimeError(
                "JWT_SECRET_KEY cannot use a placeholder value in production."
            )
        if len(env_secret.encode("utf-8")) < MIN_JWT_SECRET_BYTES:
            raise RuntimeError(
                f"JWT_SECRET_KEY must be at least {MIN_JWT_SECRET_BYTES} UTF-8 bytes in production."
            )
        return env_secret

    return env_secret if env_secret else _EPHEMERAL_JWT_SECRET


def get_jwt_secret():
    return validate_jwt_configuration()


def get_jwt_expire_minutes():
    raw = os.getenv("JWT_EXPIRE_MINUTES", str(DEFAULT_JWT_EXPIRE_MINUTES))
    try:
        minutes = int(raw)
        return minutes if minutes > 0 else DEFAULT_JWT_EXPIRE_MINUTES
    except ValueError:
        return DEFAULT_JWT_EXPIRE_MINUTES


def validate_password_strength(password):
    if not isinstance(password, str) or len(password) < 8:
        raise ValidationError("Password must be at least 8 characters long.")
    if len(password.encode("utf-8")) > 72:
        raise ValidationError("Password must not exceed 72 UTF-8 bytes.")
    return password


def hash_password(password):
    """Hash a plaintext password with a fresh bcrypt salt."""
    valid_password = validate_password_strength(password)
    hashed = bcrypt.hashpw(valid_password.encode("utf-8"), bcrypt.gensalt())
    return hashed.decode("utf-8")


def verify_password(plain_password, password_hash):
    """Verify a plaintext password against a stored bcrypt hash."""
    if not plain_password or not password_hash:
        return False
    try:
        return bcrypt.checkpw(
            plain_password.encode("utf-8"),
            password_hash.encode("utf-8"),
        )
    except (ValueError, TypeError):
        return False


def create_access_token(user_id, email, expires_minutes=None, token_version=0):
    """Issue a signed HS256 JWT access token for an authenticated user."""
    ttl_minutes = (
        expires_minutes if expires_minutes is not None else get_jwt_expire_minutes()
    )
    now = datetime.now(dt_timezone.utc)
    expire_at = now + timedelta(minutes=ttl_minutes)
    payload = {
        "sub": str(user_id),
        "email": email,
        "type": "access",
        "tv": int(token_version or 0),
        "iat": int(now.timestamp()),
        "exp": int(expire_at.timestamp()),
    }
    token = jwt.encode(payload, get_jwt_secret(), algorithm=JWT_ALGORITHM)
    return token, ttl_minutes * 60


def decode_access_token(token):
    """Decode and validate a JWT access token."""
    if not isinstance(token, str) or not token.strip():
        raise AuthenticationError("Missing authentication token.")
    try:
        payload = jwt.decode(
            token.strip(),
            get_jwt_secret(),
            algorithms=[JWT_ALGORITHM],
            options={"require": ["sub", "exp"]},
        )
    except jwt.ExpiredSignatureError as error:
        raise AuthenticationError("Authentication token has expired.") from error
    except jwt.PyJWTError as error:
        raise AuthenticationError("Invalid authentication token.") from error

    if payload.get("type") != "access":
        raise AuthenticationError("Invalid token type.")

    try:
        user_id = int(payload["sub"])
    except (ValueError, TypeError) as error:
        raise AuthenticationError("Invalid token subject.") from error

    if user_id <= 0:
        raise AuthenticationError("Invalid token subject.")
    try:
        token_version = int(payload.get("tv", 0) or 0)
    except (ValueError, TypeError) as error:
        raise AuthenticationError("Invalid token version.") from error
    return {
        "user_id": user_id,
        "email": payload.get("email"),
        "token_version": token_version,
    }


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_BEARER_SCHEME),
):
    """FastAPI dependency resolving the currently authenticated user from Bearer JWT."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise AuthenticationError("Authentication credentials were not provided.")

    token_data = decode_access_token(credentials.credentials)
    user = get_user_by_id(token_data["user_id"])
    if user is None:
        raise AuthenticationError("Authenticated user no longer exists.")
    if int(user.get("token_version", 0) or 0) != int(token_data.get("token_version", 0)):
        raise AuthenticationError("Session has been revoked. Please sign in again.")
    return user


def get_optional_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_BEARER_SCHEME),
):
    """Resolve authenticated user when Bearer header is provided; return None when anonymous."""
    if credentials is None:
        return None
    if credentials.scheme.lower() != "bearer":
        raise AuthenticationError("Authentication credentials were not provided.")
    token_data = decode_access_token(credentials.credentials)
    user = get_user_by_id(token_data["user_id"])
    if user is None:
        raise AuthenticationError("Authenticated user no longer exists.")
    if int(user.get("token_version", 0) or 0) != int(token_data.get("token_version", 0)):
        raise AuthenticationError("Session has been revoked. Please sign in again.")
    return user


def verify_resource_owner(resource_user_id, current_user, resource_name="resource"):
    """Enforce strict ownership; ownerless (None) records are never exposed to arbitrary users."""
    if resource_user_id is None or resource_user_id != current_user["id"]:
        raise AuthorizationError(
            f"You do not have permission to access this {resource_name}."
        )
