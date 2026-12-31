"""Outbound dialing policy enforced before any call is originated.

These are platform-level guardrails (emergency / premium / international
prefix blocks, optional opt-in allowlist, per-user rate caps). Future AI
agents must add their own allowlists on top; the platform blocks apply to
every caller, human or agent.
"""

from __future__ import annotations

from app.core.config import Settings, get_settings
from app.core.exceptions import ForbiddenError, UnprocessableError


def normalise_number(number: str) -> str:
    cleaned = "".join(ch for ch in number if ch.isdigit() or ch == "+")
    if not cleaned or cleaned.count("+") > 1 or ("+" in cleaned and not cleaned.startswith("+")):
        raise UnprocessableError("Invalid phone number", code="invalid_number")
    return cleaned


def check_destination(number: str, *, internal: bool, settings: Settings | None = None) -> str:
    settings = settings or get_settings()
    number = normalise_number(number)
    if internal:
        return number
    digits = number.lstrip("+")
    if not 3 <= len(digits) <= 15:
        raise UnprocessableError("Phone number length is invalid", code="invalid_number")
    for prefix in settings.telephony_blocked_prefixes:
        if prefix and (digits.startswith(prefix.lstrip("+")) or number.startswith(prefix)):
            raise ForbiddenError(
                "Calls to this number are blocked by platform policy", code="number_blocked"
            )
    if settings.telephony_allowlist_enabled:
        allowed = {normalise_number(n) for n in settings.telephony_allowlist}
        if number not in allowed and digits not in {a.lstrip("+") for a in allowed}:
            raise ForbiddenError(
                "Number is not on the outbound allowlist", code="number_not_allowlisted"
            )
    return number
