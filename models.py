from datetime import datetime, timezone
from enum import StrEnum

from sqlalchemy import CheckConstraint, Enum, ForeignKey, Index, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from database import Base


class ChatType(StrEnum):
    private = "private"
    group = "group"
    channel = "channel"


class MemberRole(StrEnum):
    owner = "owner"
    admin = "admin"
    member = "member"


class MessageType(StrEnum):
    text = "text"
    image = "image"
    voice = "voice"
    gift = "gift"


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(50), unique=True)
    username_key: Mapped[str] = mapped_column(String(150), unique=True)
    password_hash: Mapped[str] = mapped_column(String(60))
    stars_balance: Mapped[int] = mapped_column(server_default=text("0"))
    total_steps: Mapped[int] = mapped_column(server_default=text("0"))
    unconverted_steps: Mapped[int] = mapped_column(server_default=text("0"))
    created_at: Mapped[datetime] = mapped_column(default=utc_now)


class StepLog(Base):
    __tablename__ = "step_logs"
    __table_args__ = (Index("ix_step_logs_user_id_created_at", "user_id", "created_at"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    steps_added: Mapped[int]
    stars_earned: Mapped[int]
    created_at: Mapped[datetime] = mapped_column(default=utc_now)


class Chat(Base):
    __tablename__ = "chats"

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str | None] = mapped_column(String(100))
    type: Mapped[ChatType] = mapped_column(
        Enum(ChatType, create_constraint=True, validate_strings=True)
    )
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    private_key: Mapped[str | None] = mapped_column(String(41), unique=True)


class ChatMember(Base):
    __tablename__ = "chat_members"

    chat_id: Mapped[int] = mapped_column(ForeignKey("chats.id"), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True, index=True)
    role: Mapped[MemberRole] = mapped_column(
        Enum(MemberRole, create_constraint=True, validate_strings=True)
    )


class Gift(Base):
    __tablename__ = "gifts"
    __table_args__ = (CheckConstraint("price_stars > 0", name="ck_gifts_positive_price"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    price_stars: Mapped[int]
    emoji: Mapped[str] = mapped_column(String(16))


class UserGift(Base):
    __tablename__ = "user_gifts"
    __table_args__ = (Index("ix_user_gifts_receiver_id_id", "receiver_id", "id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    sender_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    receiver_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    gift_id: Mapped[int] = mapped_column(ForeignKey("gifts.id"))
    chat_id: Mapped[int | None] = mapped_column(ForeignKey("chats.id"))
    message: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(default=utc_now)
    gift: Mapped[Gift] = relationship(lazy="joined")


class Message(Base):
    __tablename__ = "messages"
    __table_args__ = (Index("ix_messages_chat_id_id", "chat_id", "id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    chat_id: Mapped[int] = mapped_column(ForeignKey("chats.id"))
    sender_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    message_type: Mapped[MessageType] = mapped_column(
        Enum(MessageType, name="message_type", create_constraint=True, validate_strings=True),
        default=MessageType.text,
        server_default=MessageType.text.value,
    )
    file_url: Mapped[str | None] = mapped_column(String(100))
    text: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(default=utc_now)
    user_gift_id: Mapped[int | None] = mapped_column(ForeignKey("user_gifts.id"), unique=True)
    user_gift: Mapped[UserGift | None] = relationship(lazy="selectin")
