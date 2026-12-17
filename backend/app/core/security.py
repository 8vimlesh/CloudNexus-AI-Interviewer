import hashlib
import secrets
from datetime import UTC, datetime, timedelta
from typing import Literal

from jose import JWTError, jwt
from pwdlib import PasswordHash
from pwdlib.hashers.argon2 import Argon2Hasher

from app.core.config import settings

_passwords = PasswordHash((Argon2Hasher(),))
TokenType = Literal["access", "refresh"]


def hash_password(password: str) -> str:
    return _passwords.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    return _passwords.verify(password, password_hash)


def _issue(subject: str, kind: TokenType, lifetime: timedelta, session_id: str | None) -> str:
    now = datetime.now(UTC)
    claims = {
        "sub": str(subject),
        "type": kind,
        "iat": now,
        "exp": now + lifetime,
        "jti": secrets.token_hex(16),
    }
    if session_id:
        claims["sid"] = session_id
    return jwt.encode(claims, settings.jwt_secret_key.get_secret_value(), algorithm="HS256")


def create_access_token(subject: str, session_id: str | None = None) -> str:
    return _issue(subject, "access", timedelta(minutes=settings.access_token_minutes), session_id)


def create_refresh_token(subject: str, session_id: str | None = None) -> str:
    return _issue(subject, "refresh", timedelta(days=settings.refresh_token_days), session_id)


def decode_token(token: str, expected_type: TokenType = "access") -> dict:
    claims = jwt.decode(
        token,
        settings.jwt_secret_key.get_secret_value(),
        algorithms=["HS256"],
        options={"require_exp": True, "require_sub": True},
    )
    if claims.get("type") != expected_type:
        raise JWTError("Unexpected token type")
    return claims


def generate_interview_token() -> str:
    """Return the secret for the invitation. Persist only its digest."""
    return secrets.token_urlsafe(32)


def hash_interview_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def verify_interview_token(token: str, digest: str) -> bool:
    return secrets.compare_digest(hash_interview_token(token), digest)
