"""How a stored file is sent: the right content type for what it is (so a phone can show it), never guessed by the browser, never cached, and the file name encoded safely
(spaces and non-ASCII letters work). The files are private: every route that uses this has already checked who is asking."""
import os

from fastapi.responses import FileResponse

CONTENT_TYPES = {".pdf": "application/pdf", ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp",
                 ".txt": "text/plain; charset=utf-8", ".csv": "text/csv; charset=utf-8"}


def content_type_for(filename: str) -> str:
    return CONTENT_TYPES.get(os.path.splitext(filename or "")[1].lower(), "application/octet-stream")


def send_file(path: str, filename: str) -> FileResponse:
    """`filename` is what the person sees on the saved file (Starlette writes it as filename= and filename*= so non-ASCII names survive)."""
    return FileResponse(path, media_type=content_type_for(filename), filename=filename, headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "no-store"})
