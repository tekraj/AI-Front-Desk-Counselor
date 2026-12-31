"""File storage abstraction. Local filesystem now; S3/MinIO can be added later
by implementing the same interface."""

from __future__ import annotations

import hashlib
import os
import uuid
from abc import ABC, abstractmethod
from collections.abc import AsyncIterator
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import aiofiles
import aiofiles.os

from app.core.config import get_settings
from app.core.exceptions import PayloadTooLargeError

CHUNK_SIZE = 1024 * 1024


@dataclass(slots=True)
class StoredFile:
    key: str
    size: int
    sha256: str
    head: bytes  # first bytes, used for content sniffing


class StorageBackend(ABC):
    @staticmethod
    def new_key(extension: str, prefix: str = "documents") -> str:
        now = datetime.now(UTC)
        return f"{prefix}/{now:%Y/%m}/{uuid.uuid4().hex}.{extension}"

    @abstractmethod
    async def save_stream(
        self, stream: AsyncIterator[bytes], *, key: str, max_bytes: int
    ) -> StoredFile: ...

    @abstractmethod
    async def delete(self, key: str) -> None: ...

    @abstractmethod
    def local_path(self, key: str) -> Path: ...

    @abstractmethod
    async def exists(self, key: str) -> bool: ...


class LocalStorage(StorageBackend):
    def __init__(self, root: Path) -> None:
        self.root = root.resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def local_path(self, key: str) -> Path:
        path = (self.root / key).resolve()
        if not path.is_relative_to(self.root):  # path traversal guard
            raise ValueError("Invalid storage key")
        return path

    async def save_stream(
        self, stream: AsyncIterator[bytes], *, key: str, max_bytes: int
    ) -> StoredFile:
        path = self.local_path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(path.suffix + ".part")
        digest = hashlib.sha256()
        size = 0
        head = b""
        try:
            async with aiofiles.open(tmp, "wb") as fh:
                async for chunk in stream:
                    size += len(chunk)
                    if size > max_bytes:
                        raise PayloadTooLargeError(
                            f"File exceeds the maximum size of {max_bytes // (1024 * 1024)} MB"
                        )
                    if len(head) < 8192:
                        head += chunk[: 8192 - len(head)]
                    digest.update(chunk)
                    await fh.write(chunk)
            os.replace(tmp, path)
        except BaseException:
            if tmp.exists():
                tmp.unlink()
            raise
        return StoredFile(key=key, size=size, sha256=digest.hexdigest(), head=head)

    async def delete(self, key: str) -> None:
        path = self.local_path(key)
        if await aiofiles.os.path.exists(path):
            await aiofiles.os.remove(path)

    async def exists(self, key: str) -> bool:
        return await aiofiles.os.path.exists(self.local_path(key))


_storage: StorageBackend | None = None


def get_storage() -> StorageBackend:
    global _storage
    if _storage is None:
        _storage = LocalStorage(get_settings().storage_dir)
    return _storage


def set_storage(storage: StorageBackend | None) -> None:
    global _storage
    _storage = storage
