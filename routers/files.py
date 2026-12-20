from pathlib import Path
from shutil import copyfileobj
from tempfile import NamedTemporaryFile
from typing import Annotated, BinaryIO
from uuid import uuid4

from fastapi import APIRouter, File, HTTPException, UploadFile
from starlette.concurrency import run_in_threadpool

from auth import CurrentUser
from media import MEDIA_TYPES, UPLOAD_DIRECTORY, UPLOAD_PREFIX
from schemas import FileUpload

router = APIRouter(prefix="/files", tags=["files"])
MAX_FILE_SIZE = 20 * 1024 * 1024


def save_upload(source: BinaryIO, destination: Path) -> None:
    temporary = NamedTemporaryFile(dir=UPLOAD_DIRECTORY, suffix=".part", delete=False)
    temp_path = Path(temporary.name)
    try:
        with temporary:
            copyfileobj(source, temporary, length=1024 * 1024)
        temp_path.replace(destination)
    finally:
        temp_path.unlink(missing_ok=True)


@router.post("/upload", response_model=FileUpload, status_code=201)
async def upload_file(_user: CurrentUser, file: Annotated[UploadFile, File()]) -> FileUpload:
    extension = Path(file.filename or "").suffix.lower()
    media = MEDIA_TYPES.get(extension)
    if media is None:
        raise HTTPException(415, "Unsupported file extension")
    if not file.size:
        raise HTTPException(400, "File is empty")
    if file.size > MAX_FILE_SIZE:
        raise HTTPException(413, "File exceeds 20 MiB")

    filename = f"{uuid4().hex}{extension}"
    await run_in_threadpool(save_upload, file.file, UPLOAD_DIRECTORY / filename)
    return FileUpload(file_url=f"{UPLOAD_PREFIX}/{filename}", message_type=media[0])
