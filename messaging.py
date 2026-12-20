from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from media import validate_attachment
from models import Chat, ChatMember, ChatType, MemberRole, Message
from schemas import MessageCreate, MessageRead


async def require_membership(
    session: AsyncSession, chat_id: int, user_id: int
) -> tuple[Chat, MemberRole]:
    statement = (
        select(Chat, ChatMember.role)
        .join(ChatMember, Chat.id == ChatMember.chat_id)
        .where(Chat.id == chat_id, ChatMember.user_id == user_id)
    )
    row = (await session.execute(statement)).one_or_none()
    if row is None:
        raise HTTPException(404, "Chat not found")
    chat, role = row
    return chat, role


async def require_post_permission(session: AsyncSession, chat_id: int, sender_id: int) -> None:
    chat, role = await require_membership(session, chat_id, sender_id)
    if chat.type == ChatType.channel and role not in (MemberRole.owner, MemberRole.admin):
        raise HTTPException(403, "Only the owner and admins can post in a channel")


async def chat_recipient_ids(session: AsyncSession, chat_id: int) -> list[int]:
    member_ids = await session.scalars(select(ChatMember.user_id).where(ChatMember.chat_id == chat_id))
    return list(member_ids)


async def save_message(
    session: AsyncSession, chat_id: int, sender_id: int, data: MessageCreate
) -> tuple[MessageRead, list[int]]:
    await require_post_permission(session, chat_id, sender_id)
    if data.file_url is not None:
        await validate_attachment(data.file_url, data.message_type)
    recipients = await chat_recipient_ids(session, chat_id)
    message = Message(
        chat_id=chat_id,
        sender_id=sender_id,
        text=data.text,
        message_type=data.message_type,
        file_url=data.file_url,
        user_gift=None,
    )
    session.add(message)
    await session.commit()
    return MessageRead.model_validate(message), recipients
