"""Unit tests: upload filename sanitising and content sniffing."""

from __future__ import annotations

import pytest

from app.core.exceptions import UnsupportedMediaTypeError
from app.services.file_validation import resolve_type, sanitize_filename, verify_content

ALLOWED = ["pdf", "docx", "txt", "md", "csv"]


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("../../etc/passwd", "passwd"),
        ("C:\\Users\\me\\brochure.pdf", "brochure.pdf"),
        ("fee\x00list.pdf", "feelist.pdf"),
        ("", "upload"),
        ("...", "upload"),
    ],
)
def test_sanitize_filename(raw: str, expected: str) -> None:
    assert sanitize_filename(raw) == expected


def test_resolve_type_rejects_disallowed_extensions() -> None:
    assert resolve_type("Prospectus.PDF", ALLOWED)[0] == "pdf"
    for name in ("virus.exe", "noext", "script.pdf.sh"):
        with pytest.raises(UnsupportedMediaTypeError):
            resolve_type(name, ALLOWED)


def test_verify_content_magic_bytes() -> None:
    verify_content("pdf", b"%PDF-1.7\n...")
    verify_content("docx", b"PK\x03\x04rest")
    with pytest.raises(UnsupportedMediaTypeError) as exc:
        verify_content("pdf", b"MZ\x90\x00 this is an exe")
    assert exc.value.code == "file_content_mismatch"


def test_verify_text_files() -> None:
    verify_content("txt", "Fees: रु 1,00,000".encode())
    with pytest.raises(UnsupportedMediaTypeError):
        verify_content("txt", b"binary\x00data")
    with pytest.raises(UnsupportedMediaTypeError):
        verify_content("csv", b"\xff\xfe\xfa not utf8 at all \xff\xff" * 4)
    with pytest.raises(UnsupportedMediaTypeError):
        verify_content("txt", b"")
