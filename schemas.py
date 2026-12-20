from datetime import datetime, timezone
from typing import Annotated, Literal

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    StrictInt,
    StringConstraints,
    field_validator,
    model_validator,
)

from models import ChatType, MessageType

ResourceId = Annotated[int, Field(gt=0, le=2**63 - 1)]
Username = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=50)]


def as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


UtcDateTime = Annotated[datetime, AfterValidator(as_utc)]


class Credentials(BaseModel):
    username: Username
    password: str = Field(min_length=1, max_length=72, repr=False)

    @field_validator("password")
    @classmethod
    def validate_password(cls, value: str) -> str:
        try:
            size = len(value.encode("utf-8"))
        except UnicodeEncodeError as exc:
            raise ValueError("Password must be valid UTF-8") from exc
        if size > 72:
            raise ValueError("Password must be at most 72 UTF-8 bytes")
        return value


class Registration(Credentials):
    password: str = Field(min_length=8, max_length=72, repr=False)


class Token(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"


class UserSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str


class UserProfile(UserSummary):
    stars_balance: int
    total_steps: int
    unconverted_steps: int
    created_at: UtcDateTime


class StepSync(BaseModel):
    steps: StrictInt


class StepSyncResult(BaseModel):
    steps_added: int
    stars_earned: int
    unconverted_steps: int
    steps_to_next_star: int
    stars_balance: int


class StepLogRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    steps_added: int
    stars_earned: int
    created_at: UtcDateTime


class StepLeaderboardEntry(UserSummary):
    total_steps: int


class ChatCreate(BaseModel):
    type: Literal[ChatType.group, ChatType.channel]
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
    member_ids: list[ResourceId] = Field(default_factory=list, max_length=100)


class ChatRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str | None
    type: ChatType
    owner_id: int


class GiftRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    price_stars: int
    emoji: str


class GiftSend(BaseModel):
    gift_id: ResourceId
    receiver_id: ResourceId
    chat_id: ResourceId | None = None
    message: Annotated[str, StringConstraints(strip_whitespace=True, max_length=4000)] | None = None


class ReceivedGift(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    sender_id: int
    receiver_id: int
    gift_id: int
    gift: GiftRead
    message: str | None
    created_at: UtcDateTime


class UserGiftRead(ReceivedGift):
    chat_id: int | None


class GiftSendResult(UserGiftRead):
    stars_balance: int


class MessageCreate(BaseModel):
    message_type: Literal[MessageType.text, MessageType.image, MessageType.voice] = MessageType.text
    file_url: str | None = Field(default=None, max_length=100)
    text: Annotated[str, StringConstraints(strip_whitespace=True, max_length=4000)] | None = None

    @model_validator(mode="after")
    def validate_content(self) -> "MessageCreate":
        if self.message_type == MessageType.text:
            if not self.text or self.file_url is not None:
                raise ValueError("Text messages require text and cannot include file_url")
        elif not self.file_url:
            raise ValueError("Media messages require file_url")
        self.text = self.text or None
        return self


class WebSocketMessage(MessageCreate):
    chat_id: ResourceId


class MessageRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    chat_id: int
    sender_id: int
    message_type: MessageType
    file_url: str | None
    text: str | None
    created_at: UtcDateTime
    gift: UserGiftRead | None = Field(default=None, validation_alias="user_gift")


class FileUpload(BaseModel):
    file_url: str
    message_type: Literal[MessageType.image, MessageType.voice]


class MessagePage(BaseModel):
    messages: list[MessageRead]
    next_before_id: int | None
