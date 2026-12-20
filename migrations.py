from sqlalchemy import MetaData, insert, select
from sqlalchemy.ext.asyncio import AsyncConnection
from sqlalchemy.schema import CreateIndex, CreateTable

from database import Base
from models import Chat, Gift, Message, User, UserGift

STARTER_GIFTS = (
    ("Мишка", 10, "🧸"),
    ("Сердце", 25, "❤️"),
    ("Ракета", 50, "🚀"),
    ("Кубок", 100, "🏆"),
    ("Корона", 250, "👑"),
)


async def initialize_database(connection: AsyncConnection) -> None:
    # BEGIN IMMEDIATE сериализует миграции и включает DDL в транзакцию.
    await connection.exec_driver_sql("BEGIN IMMEDIATE")
    await connection.run_sync(Base.metadata.create_all)

    user_columns = (await connection.exec_driver_sql("PRAGMA table_info(users)")).mappings()
    if not any(column["name"] == "unconverted_steps" for column in user_columns):
        await connection.exec_driver_sql(
            "ALTER TABLE users ADD COLUMN unconverted_steps INTEGER NOT NULL DEFAULT 0"
        )

    if await connection.scalar(select(Gift.id).limit(1)) is None:
        await connection.execute(
            insert(Gift),
            [
                {"name": name, "price_stars": price, "emoji": emoji}
                for name, price, emoji in STARTER_GIFTS
            ],
        )

    columns = {
        column["name"]
        for column in (await connection.exec_driver_sql("PRAGMA table_info(messages)")).mappings()
    }
    if "user_gift_id" in columns:
        return

    # Изменение CHECK для message_type требует пересоздания таблицы.
    metadata = MetaData()
    for model in (User, Chat, Gift, UserGift):
        model.__table__.to_metadata(metadata)
    messages = Message.__table__
    replacement = messages.to_metadata(metadata, name="messages_v4")
    await connection.execute(CreateTable(replacement))
    old_fields = "id, chat_id, sender_id, text, created_at"
    if "message_type" in columns:
        old_fields += ", message_type, file_url"
    await connection.exec_driver_sql(
        f"INSERT INTO messages_v4 ({old_fields}) SELECT {old_fields} FROM messages"
    )
    await connection.exec_driver_sql("DROP TABLE messages")
    await connection.exec_driver_sql("ALTER TABLE messages_v4 RENAME TO messages")
    for index in messages.indexes:
        await connection.execute(CreateIndex(index))
