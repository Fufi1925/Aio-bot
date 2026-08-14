from __future__ import annotations

import logging
import secrets
from datetime import timedelta
from enum import Enum

from bot.storage.store import (
    Store,
    VerificationCode,
    iso,
    utcnow,
)

log = logging.getLogger(__name__)

CODE_PREFIX = "MC-"
CODE_DIGITS = 6
MAX_GENERATION_ATTEMPTS = 25


def mask_code(code: str) -> str:
    if len(code) <= 5:
        return "***"
    return code[:5] + "*" * (len(code) - 5)


def normalise_code(raw: str) -> str:
    cleaned = "".join(ch for ch in raw.strip().upper() if ch.isalnum())
    if cleaned.startswith("MC"):
        cleaned = cleaned[2:]
    return f"{CODE_PREFIX}{cleaned}"


def is_valid_format(code: str) -> bool:
    if not code.startswith(CODE_PREFIX):
        return False
    digits = code[len(CODE_PREFIX):]
    return len(digits) == CODE_DIGITS and digits.isdigit()


class CodeError(str, Enum):
    INVALID = "invalid"
    EXPIRED = "expired"
    USED = "used"
    RATE_LIMITED = "rate"


class CodeService:
    def __init__(self, store: Store, ttl_minutes: int = 10) -> None:
        self._store = store
        self._ttl = timedelta(minutes=ttl_minutes)
        self.ttl_minutes = ttl_minutes

    async def create_for(self, discord_id: int | str) -> VerificationCode:
        code = await self._generate_unique_code()
        now = utcnow()
        entry = VerificationCode(
            code=code,
            discord_id=str(discord_id),
            created_at=iso(now),
            expires_at=iso(now + self._ttl),
            used=False,
        )
        await self._store.put_code(entry)
        log.info(
            "Neuer Verifizierungscode erzeugt (user=%s, code=%s, ttl=%dmin).",
            discord_id, mask_code(code), self.ttl_minutes,
        )
        return entry

    async def _generate_unique_code(self) -> str:
        for _ in range(MAX_GENERATION_ATTEMPTS):
            number = secrets.randbelow(10 ** CODE_DIGITS)
            candidate = f"{CODE_PREFIX}{number:0{CODE_DIGITS}d}"
            if not await self._store.code_exists(candidate):
                return candidate
        raise RuntimeError(
            "Konnte keinen freien Verifizierungscode erzeugen - "
            "bitte abgelaufene Codes aufräumen."
        )

    async def redeem(
        self, raw_code: str
    ) -> tuple[VerificationCode | None, CodeError | None]:
        code = normalise_code(raw_code)

        if not is_valid_format(code):
            return None, CodeError.INVALID

        entry = await self._store.get_code(code)
        if entry is None:
            return None, CodeError.INVALID
        if entry.used:
            return None, CodeError.USED
        if entry.is_expired():
            return None, CodeError.EXPIRED

        consumed = await self._store.consume_code(code)
        if consumed is None:
            return None, CodeError.USED

        log.info(
            "Code eingelöst (user=%s, code=%s).",
            consumed.discord_id, mask_code(consumed.code),
        )
        return consumed, None

    async def purge(self) -> int:
        return await self._store.purge_expired_codes()
