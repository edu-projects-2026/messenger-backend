from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

import auth
import websocket
from database import engine
from media import UPLOAD_DIRECTORY, UPLOAD_PREFIX, UploadStaticFiles
from migrations import initialize_database
from routers import chats, files, gifts, steps, users


@asynccontextmanager
async def lifespan(_app: FastAPI):
    try:
        UPLOAD_DIRECTORY.mkdir(exist_ok=True)
        async with engine.begin() as connection:
            await initialize_database(connection)
        yield
    finally:
        await engine.dispose()


app = FastAPI(title="Messenger API", version="0.4.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(auth.router)
app.include_router(users.router)
app.include_router(chats.router)
app.include_router(files.router)
app.include_router(steps.router)
app.include_router(gifts.router)
app.include_router(websocket.router)
app.mount(UPLOAD_PREFIX, UploadStaticFiles(directory=UPLOAD_DIRECTORY, check_dir=False), name="uploads")
demo_client_path = Path(__file__).with_name("demo_client")
if demo_client_path.is_dir():
    app.mount("/app", StaticFiles(directory=demo_client_path, html=True), name="demo_client")


@app.exception_handler(RequestValidationError)
async def validation_error(_request: Request, exc: RequestValidationError):
    # Ошибки валидации могут содержать пароль.
    errors = [
        {"loc": error["loc"], "msg": error["msg"], "type": error["type"]}
        for error in exc.errors()
    ]
    return JSONResponse(status_code=422, content={"detail": errors})
