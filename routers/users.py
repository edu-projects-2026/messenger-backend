from typing import Annotated

from fastapi import APIRouter, Query
from sqlalchemy import select

from auth import CurrentUser, Session
from models import User
from schemas import UserProfile, UserSummary

router = APIRouter(prefix="/users", tags=["users"])


@router.get("/me", response_model=UserProfile)
async def me(user: CurrentUser) -> User:
    return user


@router.get("/search", response_model=list[UserSummary])
async def search_users(
    query: Annotated[str, Query(min_length=1, max_length=50)],
    session: Session,
    _user: CurrentUser,
):
    query = query.strip().casefold()
    if not query:
        return []
    statement = (
        select(User)
        .where(User.username_key.contains(query, autoescape=True))
        .order_by(User.username_key)
        .limit(50)
    )
    return (await session.scalars(statement)).all()
