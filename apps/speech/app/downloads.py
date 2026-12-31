"""Model file download helper (first-use download into MODELS_DIR)."""

from __future__ import annotations

import os
from pathlib import Path

import httpx
import structlog

logger = structlog.get_logger(__name__)


def ensure_file(url: str, target: Path) -> Path:
    if target.exists() and target.stat().st_size > 0:
        return target
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_suffix(target.suffix + ".part")
    logger.info("model_download_started", url=url, target=str(target))
    with httpx.stream("GET", url, follow_redirects=True, timeout=httpx.Timeout(60.0)) as resp:
        resp.raise_for_status()
        with open(tmp, "wb") as fh:
            for chunk in resp.iter_bytes(1024 * 1024):
                fh.write(chunk)
    os.replace(tmp, target)
    logger.info("model_download_finished", target=str(target), bytes=target.stat().st_size)
    return target
