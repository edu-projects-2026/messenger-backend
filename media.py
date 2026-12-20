import re
from pathlib import Path

from fastapi import HTTPException
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool
from starlette.responses import Response
from starlette.types import Scope

from models import MessageType

UPLOAD_DIRECTORY = Path(__file__).with_name("uploads")
UPLOAD_PREFIX = "/uploads"
MEDIA_TYPES = {
    ".jpg": (MessageType.image, "image/jpeg"),
    ".jpeg": (MessageType.image, "image/jpeg"),
    ".png": (MessageType.image, "image/png"),
    ".webp": (MessageType.image, "image/webp"),
    ".gif": (MessageType.image, "image/gif"),
    ".ogg": (MessageType.voice, "audio/ogg"),
    ".mp3": (MessageType.voice, "audio/mpeg"),
    ".wav": (MessageType.voice, "audio/wav"),
    ".m4a": (MessageType.voice, "audio/mp4"),
}
UPLOAD_NAME = re.compile(r"[0-9a-f]{32}(\.[a-z]+)")


def media_for_name(name: str) -> tuple[MessageType, str] | None:
    match = UPLOAD_NAME.fullmatch(name)
    return MEDIA_TYPES.get(match[1]) if match else None


async def validate_attachment(file_url: str, message_type: MessageType) -> None:
    prefix = f"{UPLOAD_PREFIX}/"
    if not file_url.startswith(prefix):
        raise HTTPException(422, "file_url must be returned by /files/upload")
    name = file_url[len(prefix):]
    media = media_for_name(name)
    if media is None or media[0] != message_type:
        raise HTTPException(422, "file_url does not match message_type")
    if not await run_in_threadpool((UPLOAD_DIRECTORY / name).is_file):
        raise HTTPException(404, "Uploaded file not found")


class UploadStaticFiles(StaticFiles):
    async def get_response(self, path: str, scope: Scope) -> Response:
        media = media_for_name(path)
        if media is None:
            raise HTTPException(404, "Uploaded file not found")
        response = await super().get_response(path, scope)
        if response.status_code == 200:
            response.headers["Content-Type"] = media[1]
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response
