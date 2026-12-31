"""Upload validation: extension allowlist, canonical MIME types and content
sniffing. The client-supplied Content-Type is never trusted."""

from __future__ import annotations

import re
import unicodedata
from pathlib import PurePath

from app.core.exceptions import UnsupportedMediaTypeError

OOXML = b"PK\x03\x04"
OLE2 = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"

# extension -> (canonical mime type, accepted magic prefixes or None for text)
FILE_TYPES: dict[str, tuple[str, tuple[bytes, ...] | None]] = {
    "pdf": ("application/pdf", (b"%PDF-",)),
    "doc": ("application/msword", (OLE2,)),
    "docx": ("application/vnd.openxmlformats-officedocument.wordprocessingml.document", (OOXML,)),
    "xls": ("application/vnd.ms-excel", (OLE2,)),
    "xlsx": ("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", (OOXML,)),
    "ppt": ("application/vnd.ms-powerpoint", (OLE2,)),
    "pptx": ("application/vnd.openxmlformats-officedocument.presentationml.presentation", (OOXML,)),
    "odt": ("application/vnd.oasis.opendocument.text", (OOXML,)),
    "ods": ("application/vnd.oasis.opendocument.spreadsheet", (OOXML,)),
    "odp": ("application/vnd.oasis.opendocument.presentation", (OOXML,)),
    "rtf": ("application/rtf", (b"{\\rtf",)),
    "txt": ("text/plain", None),
    "md": ("text/markdown", None),
    "csv": ("text/csv", None),
    "html": ("text/html", None),
    "json": ("application/json", None),
}

_SAFE_CHARS = re.compile(r"[^A-Za-z0-9._ ()\-]+")


def sanitize_filename(name: str | None) -> str:
    """Strip paths and control characters; keep a readable original name."""
    base = PurePath((name or "").replace("\\", "/")).name
    base = unicodedata.normalize("NFKC", base)
    base = "".join(ch for ch in base if unicodedata.category(ch)[0] != "C")
    base = _SAFE_CHARS.sub("_", base).strip(" .")
    return (base or "upload")[:255]


def extension_of(filename: str) -> str:
    suffix = PurePath(filename).suffix.lower().lstrip(".")
    return suffix


def resolve_type(filename: str, allowed: list[str]) -> tuple[str, str]:
    ext = extension_of(filename)
    if not ext or ext not in allowed or ext not in FILE_TYPES:
        raise UnsupportedMediaTypeError(
            f"File type '.{ext or '?'}' is not allowed. Allowed: {', '.join(allowed)}",
            code="file_type_not_allowed",
        )
    return ext, FILE_TYPES[ext][0]


def verify_content(ext: str, head: bytes) -> None:
    """Check the file's leading bytes match its declared type."""
    _, magics = FILE_TYPES[ext]
    if not head:
        raise UnsupportedMediaTypeError("File is empty", code="file_empty")
    if magics is None:
        if b"\x00" in head:
            raise UnsupportedMediaTypeError(
                "Text file contains binary data", code="file_content_mismatch"
            )
        try:
            head.decode("utf-8")
        except UnicodeDecodeError as exc:
            # A multi-byte char may be cut at the sniff boundary; retry trimmed.
            try:
                head[: exc.start].decode("utf-8")
                if exc.start < len(head) - 4:
                    raise
            except UnicodeDecodeError:
                raise UnsupportedMediaTypeError(
                    "Text files must be UTF-8 encoded", code="file_content_mismatch"
                ) from exc
        return
    if not any(head.startswith(m) for m in magics):
        raise UnsupportedMediaTypeError(
            f"File content does not match the .{ext} format", code="file_content_mismatch"
        )
