from pathlib import PurePosixPath
from fastapi import HTTPException, UploadFile


MAX_UPLOAD_BYTES = 2 * 1024 * 1024

def read_upload(file: UploadFile):
    filename = (file.filename or "").replace("\\", "/").rsplit("/", 1)[-1]
    if PurePosixPath(filename).suffix.lower() not in {".py", ".zip"}:
        raise HTTPException(415, "Загрузите файл .py или .zip")
    content = file.file.read(MAX_UPLOAD_BYTES + 1)
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, "Файл больше 2 МиБ")
    return filename, content