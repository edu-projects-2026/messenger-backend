from collections.abc import Sequence
from datetime import timedelta

from fastapi import APIRouter, HTTPException
from sqlalchemy import func, select, text
from sqlalchemy.engine import RowMapping

from auth import AuthenticatedUserId, CurrentUser, Session, invalid_credentials
from models import StepLog, User, utc_now
from schemas import StepLeaderboardEntry, StepLogRead, StepSync, StepSyncResult

router = APIRouter(prefix="/steps", tags=["steps"])
STEPS_PER_STAR = 1_000
MAX_STEPS_PER_SYNC = 50_000
MAX_STEPS_PER_24_HOURS = 100_000
STEP_LIMIT_WINDOW = timedelta(hours=24)


@router.post(
    "/sync",
    response_model=StepSyncResult,
    responses={400: {"description": "Некорректное количество шагов или превышен лимит"}},
)
async def sync_steps(data: StepSync, user_id: AuthenticatedUserId, session: Session) -> StepSyncResult:
    if not 1 <= data.steps <= MAX_STEPS_PER_SYNC:
        raise HTTPException(400, "За один запрос можно добавить от 1 до 50 000 шагов.")

    async with session.begin():
        # Блокировка до чтения не даёт двум запросам обойти лимит.
        await session.execute(text("BEGIN IMMEDIATE"))
        user = await session.get(User, user_id)
        if user is None:
            raise invalid_credentials()

        now = utc_now()
        recent_steps = await session.scalar(
            select(func.coalesce(func.sum(StepLog.steps_added), 0))
            .where(StepLog.user_id == user.id, StepLog.created_at > now - STEP_LIMIT_WINDOW)
        )
        if recent_steps + data.steps > MAX_STEPS_PER_24_HOURS:
            available = MAX_STEPS_PER_24_HOURS - recent_steps
            raise HTTPException(
                400,
                f"Лимит за последние 24 часа — 100 000 шагов. Сейчас можно добавить ещё {available}.",
            )

        stars_earned, remainder = divmod(user.unconverted_steps + data.steps, STEPS_PER_STAR)
        user.total_steps += data.steps
        user.unconverted_steps = remainder
        user.stars_balance += stars_earned
        session.add(
            StepLog(user_id=user.id, steps_added=data.steps, stars_earned=stars_earned, created_at=now)
        )
        result = StepSyncResult(
            steps_added=data.steps,
            stars_earned=stars_earned,
            unconverted_steps=remainder,
            steps_to_next_star=STEPS_PER_STAR - remainder,
            stars_balance=user.stars_balance,
        )
    return result


@router.get("/history", response_model=list[StepLogRead])
async def step_history(user: CurrentUser, session: Session) -> Sequence[StepLog]:
    statement = (
        select(StepLog)
        .where(StepLog.user_id == user.id)
        .order_by(StepLog.created_at.desc(), StepLog.id.desc())
    )
    return (await session.scalars(statement)).all()


@router.get("/leaderboard", response_model=list[StepLeaderboardEntry])
async def step_leaderboard(_user: CurrentUser, session: Session) -> Sequence[RowMapping]:
    statement = (
        select(User.id, User.username, User.total_steps)
        .order_by(User.total_steps.desc(), User.id)
        .limit(10)
    )
    return (await session.execute(statement)).mappings().all()
