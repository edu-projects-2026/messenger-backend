from typing import Annotated

from fastapi import APIRouter, HTTPException, Path, Query
from sqlalchemy import select
from sqlalchemy.dialects.sqlite import insert

from auth import CurrentUser, Session
from messaging import require_membership, save_message
from models import Chat, ChatMember, ChatType, MemberRole, Message, User
from schemas import ChatCreate, ChatRead, MessageCreate, MessagePage, MessageRead, UserSummary
from websocket import manager

router = APIRouter(prefix="/chats", tags=["chats"])
PathId = Annotated[int, Path(gt=0, le=2**63 - 1)]


@router.post("/private/{target_user_id}", response_model=ChatRead)
async def create_private(target_user_id: PathId, session: Session, user: CurrentUser) -> Chat:
    if target_user_id == user.id:
        raise HTTPException(400, "A private chat requires another user")
    if await session.get(User, target_user_id) is None:
        raise HTTPException(404, "User not found")

    first_id, second_id = sorted((user.id, target_user_id))
    private_key = f"{first_id}:{second_id}"
    statement = (
        insert(Chat)
        .values(type=ChatType.private, owner_id=user.id, private_key=private_key)
        .on_conflict_do_nothing(index_elements=[Chat.private_key])
        .returning(Chat)
    )
    chat = (await session.scalars(statement)).one_or_none()
    if chat is None:
        existing = select(Chat).where(Chat.private_key == private_key)
        chat = (await session.scalars(existing)).one()
    else:
        session.add_all([
            ChatMember(chat_id=chat.id, user_id=user.id, role=MemberRole.owner),
            ChatMember(chat_id=chat.id, user_id=target_user_id, role=MemberRole.member),
        ])
    await session.commit()
    return chat


@router.post("/create", response_model=ChatRead, status_code=201)
async def create_chat(data: ChatCreate, session: Session, user: CurrentUser) -> Chat:
    member_ids = set(data.member_ids) - {user.id}
    if member_ids:
        existing = await session.scalars(select(User.id).where(User.id.in_(member_ids)))
        if missing := member_ids - set(existing):
            raise HTTPException(404, {"missing_user_ids": sorted(missing)})

    chat = Chat(type=data.type, title=data.title, owner_id=user.id)
    session.add(chat)
    await session.flush()
    session.add(ChatMember(chat_id=chat.id, user_id=user.id, role=MemberRole.owner))
    session.add_all(
        ChatMember(chat_id=chat.id, user_id=member_id, role=MemberRole.member)
        for member_id in member_ids
    )
    await session.commit()
    return chat


@router.get("", response_model=list[ChatRead])
async def list_chats(session: Session, user: CurrentUser):
    statement = (
        select(Chat)
        .join(ChatMember, Chat.id == ChatMember.chat_id)
        .where(ChatMember.user_id == user.id)
        .order_by(Chat.id.desc())
    )
    return (await session.scalars(statement)).all()


@router.get("/{chat_id}/messages", response_model=MessagePage)
async def get_messages(
    chat_id: PathId,
    session: Session,
    user: CurrentUser,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    before_id: Annotated[int | None, Query(gt=0, le=2**63 - 1)] = None,
) -> MessagePage:
    await require_membership(session, chat_id, user.id)
    statement = (
        select(Message)
        .where(Message.chat_id == chat_id)
        .order_by(Message.id.desc())
        .limit(limit + 1)
    )
    if before_id is not None:
        statement = statement.where(Message.id < before_id)
    rows = (await session.scalars(statement)).all()
    page = rows[:limit]
    return MessagePage(
        messages=[MessageRead.model_validate(row) for row in page],
        next_before_id=page[-1].id if len(rows) > limit else None,
    )


@router.get("/{chat_id}/members", response_model=list[UserSummary])
async def list_chat_members(chat_id: PathId, session: Session, user: CurrentUser):
    await require_membership(session, chat_id, user.id)
    statement = (
        select(User)
        .join(ChatMember, ChatMember.user_id == User.id)
        .where(ChatMember.chat_id == chat_id)
        .order_by(User.username_key, User.id)
    )
    return (await session.scalars(statement)).all()


@router.post("/{chat_id}/messages", response_model=MessageRead, status_code=201)
async def post_message(
    chat_id: PathId, data: MessageCreate, session: Session, user: CurrentUser
) -> MessageRead:
    message, recipients = await save_message(session, chat_id, user.id, data)
    await manager.broadcast(recipients, message)
    return message
