# Воздух · Бэкенд мессенджера

Бэкенд личных чатов, групп и каналов. REST API обслуживает авторизацию по JWT, историю сообщений, загрузку изображений и аудио, начисление звёзд за шаги и отправку подарков. WebSocket доставляет сообщения участникам чата.

**Стек** — Python 3.12, FastAPI, Uvicorn, Pydantic, SQLAlchemy Async, SQLite, aiosqlite, PyJWT и bcrypt.

## Структура

| Путь | Назначение |
| --- | --- |
| `main.py`, `routers/` | Приложение FastAPI и HTTP-маршруты |
| `database.py`, `models.py`, `migrations.py` | Сессии SQLite, модели и миграции |
| `schemas.py`, `auth.py` | Схемы данных, регистрация, вход и JWT |
| `messaging.py`, `websocket.py` | Права доступа, сообщения и рассылка |
| `media.py`, `uploads/` | Проверка и хранение вложений |
| `requirements.txt`, `.env.example` | Зависимости и переменные окружения |

## Запуск

```sh
git clone https://github.com/edu-projects-2026/messenger-backend.git
cd messenger-backend
```

Windows PowerShell

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8000 --no-access-log --log-level warning
```

macOS и Linux

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m uvicorn main:app --host 127.0.0.1 --port 8000 --no-access-log --log-level warning
```

[Swagger UI](http://127.0.0.1:8000/docs) · [OpenAPI JSON](http://127.0.0.1:8000/openapi.json)

Защищённые HTTP-маршруты принимают `Authorization: Bearer <token>`. Адрес WebSocket — `ws://127.0.0.1:8000/ws?token=<token>`. Рассылка рассчитана на один процесс Uvicorn.

При первом запуске создаётся `messenger.sqlite3`. Путь к базе можно задать через `DATABASE_URL`. По умолчанию ключ JWT генерируется при каждом запуске. Для сохранения действующих токенов между запусками задайте постоянный случайный `JWT_SECRET` длиной от 32 байт. [Переменные окружения](.env.example)
