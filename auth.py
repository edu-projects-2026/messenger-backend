import os
import secrets
from datetime import datetime, timedelta, timezone
from typing import Annotated

import bcrypt
import jwt
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from database import get_session
from models import User
from schemas import Credentials, Registration, Token, UserProfile

router = APIRouter(prefix="/auth", tags=["auth"])
Session = Annotated[AsyncSession, Depends(get_session)]
bearer = HTTPBearer(auto_error=False)
JWT_SECRET = os.getenv("JWT_SECRET", secrets.token_urlsafe(48))
if len(JWT_SECRET.encode("utf-8")) < 32:
    raise ValueError("JWT_SECRET must be at least 32 bytes")

TOKEN_LIFETIME = timedelta(hours=1)
DUMMY_HASH = bcrypt.hashpw(b"placeholder", bcrypt.gensalt())


def invalid_credentials() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid credentials or expired token",
        headers={"WWW-Authenticate": "Bearer"},
    )


def decode_token(token: str) -> tuple[int, int]:
    try:
        claims = jwt.decode(
            token, JWT_SECRET, algorithms=["HS256"], options={"require": ["sub", "exp"]}
        )
        user_id = int(claims["sub"])
        if not 0 < user_id <= 2**63 - 1:
            raise ValueError("Invalid user ID")
        return user_id, int(claims["exp"])
    except (jwt.InvalidTokenError, ValueError, TypeError, OverflowError) as exc:
        raise invalid_credentials() from exc


async def get_authenticated_user_id(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> int:
    if credentials is None:
        raise invalid_credentials()
    user_id, _ = decode_token(credentials.credentials)
    return user_id


AuthenticatedUserId = Annotated[int, Depends(get_authenticated_user_id)]


async def get_current_user(session: Session, user_id: AuthenticatedUserId) -> User:
    user = await session.get(User, user_id)
    if user is None:
        raise invalid_credentials()
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("ascii")


@router.post("/register", response_model=UserProfile, status_code=201)
async def register(data: Registration, session: Session) -> User:
    password_hash = await run_in_threadpool(hash_password, data.password)
    statement = (
        insert(User)
        .values(username=data.username, username_key=data.username.casefold(), password_hash=password_hash)
        .on_conflict_do_nothing(index_elements=[User.username_key])
        .returning(User)
    )
    user = (await session.scalars(statement)).one_or_none()
    if user is None:
        raise HTTPException(409, "Username is already taken")
    await session.commit()
    return user


@router.post("/login", response_model=Token)
async def login(data: Credentials, session: Session) -> Token:
    user = await session.scalar(select(User).where(User.username_key == data.username.casefold()))
    password_hash = user.password_hash.encode("ascii") if user else DUMMY_HASH
    valid = await run_in_threadpool(bcrypt.checkpw, data.password.encode("utf-8"), password_hash)
    if user is None or not valid:
        raise invalid_credentials()
    token = jwt.encode(
        {"sub": str(user.id), "exp": datetime.now(timezone.utc) + TOKEN_LIFETIME},
        JWT_SECRET,
        algorithm="HS256",
    )
    return Token(access_token=token)
