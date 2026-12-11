import hashlib
import hmac
import secrets
from datetime import timedelta
from typing import Annotated

from fastapi import Depends, HTTPException, Request, Security
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from redis import Redis
from redis.exceptions import RedisError
from sqlalchemy import select
from sqlalchemy.orm import Session

from forge.config import settings
from forge.db import Login, User, database, now

COOKIE = "forge_session"
ROLES = ("viewer", "operator", "admin")
DB = Annotated[Session, Depends(database)]
DUMMY = "0" * 32 + ":" + "0" * 128


def password_hash(password: str, salt: bytes | None = None) -> str:
    salt = salt if salt is not None else secrets.token_bytes(16)
    key = hashlib.scrypt(password.encode(), salt=salt, n=2**15, r=8, p=1, maxmem=64 * 1024**2)
    return f"{salt.hex()}:{key.hex()}"


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def verify_password(password: str, stored: str) -> bool:
    salt, _ = stored.split(":")
    return hmac.compare_digest(password_hash(password, bytes.fromhex(salt)), stored)


def client_header(request: Request) -> None:
    if request.headers.get("X-Forge-Client") != "dashboard":
        raise HTTPException(403, "Browser mutations require the dashboard request header.")


def throttle(request: Request) -> None:
    peer = request.client.host if request.client else "unknown"
    key = f"forge:login:{token_hash(peer)}:{int(now().timestamp()) // 60}"
    try:
        with Redis.from_url(
            settings().redis_url, socket_timeout=2, socket_connect_timeout=2
        ) as redis:
            with redis.pipeline() as pipe:
                count, _ = pipe.incr(key).expire(key, 65).execute()
    except RedisError as exc:
        raise HTTPException(503, "Authentication is temporarily unavailable.") from exc
    if count > settings().login_attempts_per_minute:
        raise HTTPException(429, "Too many sign-in attempts.", headers={"Retry-After": "60"})


def get_token(
    request: Request,
    bearer: Annotated[HTTPAuthorizationCredentials | None, Security(HTTPBearer(auto_error=False))],
) -> str:
    if request.headers.get("authorization"):
        if bearer and 32 <= len(bearer.credentials) <= 128:
            return bearer.credentials
    else:
        cookie = request.cookies.get(COOKIE, "")
        if 32 <= len(cookie) <= 128:
            if request.method not in {"GET", "HEAD", "OPTIONS"}:
                client_header(request)
            return cookie
    raise HTTPException(401, "Sign in required.", headers={"WWW-Authenticate": "Bearer"})


def issue(session: Session, username: str, password: str) -> tuple[User, str]:
    user = session.get(User, username.casefold())
    if not verify_password(password, user.password_hash if user else DUMMY) or user is None:
        raise HTTPException(401, "Invalid username or password.")
    raw = secrets.token_urlsafe(32)
    session.add(
        Login(
            token_hash=token_hash(raw),
            username=user.username,
            expires_at=now() + timedelta(hours=settings().session_hours),
        )
    )
    session.commit()
    return user, raw


def authenticated(db: DB, token: Annotated[str, Depends(get_token)]) -> User:
    user = db.scalar(
        select(User)
        .join(Login)
        .where(Login.token_hash == token_hash(token), Login.expires_at > now())
    )
    if user is None:
        raise HTTPException(401, "Session expired.", headers={"WWW-Authenticate": "Bearer"})
    return user


def operator(user: Annotated[User, Depends(authenticated)]) -> User:
    if user.role not in {"admin", "operator"}:
        raise HTTPException(403, "Operator access required.")
    return user


def admin(user: Annotated[User, Depends(authenticated)]) -> User:
    if user.role != "admin":
        raise HTTPException(403, "Administrator access required.")
    return user
