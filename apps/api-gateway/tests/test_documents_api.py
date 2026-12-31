"""Integration: document upload validation, metadata, search, download, delete."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from app.core.config import get_settings
from tests.conftest import login, make_user, requires_db

pytestmark = requires_db

PDF = b"%PDF-1.7\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"


async def upload(
    client: Any, headers: dict[str, str], name: str, content: bytes, **form: str
) -> Any:
    return await client.post(
        "/api/v1/documents",
        headers=headers,
        files={"file": (name, content, "application/octet-stream")},
        data=form,
    )


async def test_upload_pdf_stores_file_and_metadata(
    client: Any, admin_headers: dict[str, str]
) -> None:
    resp = await upload(
        client, admin_headers, "../BSc CSIT Fees.pdf", PDF, category="Fees", tags="2027, BSc ,fees"
    )
    assert resp.status_code == 201, resp.text
    doc = resp.json()
    assert doc["original_filename"] == "BSc CSIT Fees.pdf"  # path stripped
    assert doc["status"] == "uploaded" and doc["mime_type"] == "application/pdf"
    assert doc["category"] == "fees" and doc["tags"] == ["2027", "bsc", "fees"]
    assert len(doc["checksum_sha256"]) == 64
    files = [p for p in Path(get_settings().storage_dir).rglob("*") if p.is_file()]
    assert any(p.read_bytes() == PDF for p in files)

    dl = await client.get(f"/api/v1/documents/{doc['id']}/download", headers=admin_headers)
    assert dl.status_code == 200 and dl.content == PDF


def stored_files() -> set[Path]:
    return {p for p in Path(get_settings().storage_dir).rglob("*") if p.is_file()}


async def test_spoofed_and_disallowed_files_rejected(
    client: Any, admin_headers: dict[str, str]
) -> None:
    before = stored_files()
    spoof = await upload(client, admin_headers, "brochure.pdf", b"MZ\x90\x00 definitely an exe")
    assert spoof.status_code == 415 and spoof.json()["error"]["code"] == "file_content_mismatch"
    exe = await upload(client, admin_headers, "setup.exe", b"MZ\x90\x00")
    assert exe.status_code == 415 and exe.json()["error"]["code"] == "file_type_not_allowed"
    empty = await upload(client, admin_headers, "empty.txt", b"")
    assert empty.status_code in (415, 422)
    # Rejections are kept as an audit trail (status "failed" + reason), but no
    # bytes are left in storage.
    listing = (await client.get("/api/v1/documents", headers=admin_headers)).json()
    assert {d["status"] for d in listing["items"]} == {"failed"}
    assert all(d["error_message"] for d in listing["items"])
    assert stored_files() == before


async def test_oversized_upload_rejected(client: Any, admin_headers: dict[str, str]) -> None:
    big = b"a" * (get_settings().max_upload_size_bytes + 1)
    resp = await upload(client, admin_headers, "huge.txt", big)
    assert resp.status_code == 413


async def test_search_filter_update_and_delete(client: Any, admin_headers: dict[str, str]) -> None:
    a = (await upload(client, admin_headers, "fees.pdf", PDF, title="Fee structure 2027")).json()
    await upload(client, admin_headers, "notes.txt", b"Hostel rules", category="policies")

    found = (
        await client.get(
            "/api/v1/documents", params={"search": "fee structure"}, headers=admin_headers
        )
    ).json()
    assert [d["id"] for d in found["items"]] == [a["id"]]
    by_cat = (
        await client.get(
            "/api/v1/documents", params={"category": "policies"}, headers=admin_headers
        )
    ).json()
    assert by_cat["total"] == 1

    upd = await client.patch(
        f"/api/v1/documents/{a['id']}",
        json={"description": "Updated", "tags": ["Fees"]},
        headers=admin_headers,
    )
    assert upd.status_code == 200 and upd.json()["description"] == "Updated"

    assert (
        await client.delete(f"/api/v1/documents/{a['id']}", headers=admin_headers)
    ).status_code == 200
    assert (
        await client.get(f"/api/v1/documents/{a['id']}", headers=admin_headers)
    ).status_code == 404


async def test_viewer_can_read_but_not_write(client: Any, admin_headers: dict[str, str]) -> None:
    doc = (await upload(client, admin_headers, "fees.pdf", PDF)).json()
    await make_user("viewer")
    viewer = await login(client, "viewer@example.com")
    assert (await client.get("/api/v1/documents", headers=viewer)).status_code == 200
    assert (await upload(client, viewer, "x.pdf", PDF)).status_code == 403
    assert (
        await client.delete(f"/api/v1/documents/{doc['id']}", headers=viewer)
    ).status_code == 403
