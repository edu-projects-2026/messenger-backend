from collections.abc import Sequence
from typing import Annotated

from fastapi import APIRouter, HTTPException, Path
from sqlalchemy import select, text

from auth import AuthenticatedUserId, CurrentUser, Session, invalid_credentials
from messaging import chat_recipient_ids, require_post_permission
from models import Gift, Message, MessageType, User, UserGift
from schemas import GiftRead, GiftSend, GiftSendResult, MessageRead, ReceivedGift, UserGiftRead
from websocket import manager

router = APIRouter(tags=["gifts"])


@router.get("/gifts", response_model=list[GiftRead])
async def gift_catalog(session: Session) -> Sequence[Gift]:
    statement = select(Gift).order_by(Gift.price_stars, Gift.id)
    return (await session.scalars(statement)).all()


@router.post("/gifts/send", response_model=GiftSendResult, status_code=201)
async def send_gift(data: GiftSend, sender_id: AuthenticatedUserId, session: Session) -> GiftSendResult:
    notification: tuple[MessageRead, list[int]] | None = None
    async with session.begin():
        # Синхронизация шагов и покупка используют одну блокировку записи SQLite.
        await session.execute(text("BEGIN IMMEDIATE"))
        sender = await session.get(User, sender_id)
        if sender is None:
            raise invalid_credentials()
        gift = await session.get(Gift, data.gift_id)
        if gift is None:
            raise HTTPException(404, "Подарок не найден.")
        if await session.get(User, data.receiver_id) is None:
            raise HTTPException(404, "Получатель не найден.")
        if data.chat_id is not None:
            await require_post_permission(session, data.chat_id, sender_id)
        if sender.stars_balance < gift.price_stars:
            raise HTTPException(
                400, f"Не хватает звёзд. Нужно {gift.price_stars}, на балансе {sender.stars_balance}."
            )

        sender.stars_balance -= gift.price_stars
        purchase = UserGift(
            sender_id=sender_id,
            receiver_id=data.receiver_id,
            gift=gift,
            chat_id=data.chat_id,
            message=data.message or None,
        )
        session.add(purchase)
        chat_message = None
        if data.chat_id is not None:
            chat_message = Message(
                chat_id=data.chat_id,
                sender_id=sender_id,
                message_type=MessageType.gift,
                text=purchase.message,
                user_gift=purchase,
            )
            session.add(chat_message)
        await session.flush()
        if chat_message is not None:
            recipients = await chat_recipient_ids(session, chat_message.chat_id)
            notification = MessageRead.model_validate(chat_message), recipients
        result = GiftSendResult(
            **UserGiftRead.model_validate(purchase).model_dump(),
            stars_balance=sender.stars_balance,
        )

    if notification is not None:
        message, recipients = notification
        await manager.broadcast(recipients, message)
    return result


@router.get("/users/{user_id}/gifts", response_model=list[ReceivedGift])
async def received_gifts(
    user_id: Annotated[int, Path(gt=0, le=2**63 - 1)], viewer: CurrentUser, session: Session
) -> list[ReceivedGift]:
    if await session.get(User, user_id) is None:
        raise HTTPException(404, "Пользователь не найден.")
    statement = (
        select(UserGift)
        .where(UserGift.receiver_id == user_id)
        .order_by(UserGift.id.desc())
    )
    purchases = await session.scalars(statement)

    return [
        ReceivedGift.model_validate(purchase).model_copy(
            update={"message": purchase.message if viewer.id in (purchase.sender_id, user_id) else None}
        )
        for purchase in purchases
    ]
