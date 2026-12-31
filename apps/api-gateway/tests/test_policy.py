"""Unit tests: outbound dialling guardrails."""

from __future__ import annotations

import pytest

from app.core.config import get_settings
from app.core.exceptions import ForbiddenError, UnprocessableError
from app.services.telephony.policy import check_destination, normalise_number


def test_normalise_strips_formatting() -> None:
    assert normalise_number("+977 (98) 4123-4567") == "+9779841234567"


@pytest.mark.parametrize("bad", ["", "abc", "98+41", "++977"])
def test_normalise_rejects_garbage(bad: str) -> None:
    with pytest.raises(UnprocessableError):
        normalise_number(bad)


@pytest.mark.parametrize("number", ["100", "112", "911", "0044123456"])
def test_emergency_and_international_prefixes_blocked(number: str) -> None:
    with pytest.raises(ForbiddenError) as exc:
        check_destination(number, internal=False)
    assert exc.value.code == "number_blocked"


def test_internal_extensions_skip_external_rules() -> None:
    assert check_destination("100", internal=True) == "100"


def test_length_bounds() -> None:
    with pytest.raises(UnprocessableError):
        check_destination("12", internal=False)
    with pytest.raises(UnprocessableError):
        check_destination("1" * 16, internal=False)
    assert check_destination("9841234567", internal=False) == "9841234567"


def test_allowlist_enforced_when_enabled() -> None:
    settings = get_settings().model_copy(
        update={"telephony_allowlist_enabled": True, "telephony_allowlist": ["+9779841234567"]}
    )
    assert check_destination("9779841234567", internal=False, settings=settings)
    with pytest.raises(ForbiddenError) as exc:
        check_destination("9779800000000", internal=False, settings=settings)
    assert exc.value.code == "number_not_allowlisted"
