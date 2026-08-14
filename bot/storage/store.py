from __future__ import annotations

import asyncio
import json
import logging
import os
import shutil
import time
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

log = logging.getLogger(__name__)

SCHEMA_VERSION = 1


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).isoformat()


def parse_iso(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(value)
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


@dataclass(slots=True)
class VerifiedUser:
    discord_id: str
    minecraft_uuid: str
    minecraft_username: str
    verified: bool
    verified_at: str
    skin_url: str | None = None

    @property
    def verified_dt(self) -> datetime | None:
        return parse_iso(self.verified_at)

    @property
    def head_url(self) -> str:
        return f"https://mc-heads.net/avatar/{self.minecraft_uuid}/128"

    @property
    def body_url(self) -> str:
        return f"https://mc-heads.net/body/{self.minecraft_uuid}/128"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> "VerifiedUser":
        return cls(
            discord_id=str(raw["discord_id"]),
            minecraft_uuid=str(raw["minecraft_uuid"]),
            minecraft_username=str(raw.get("minecraft_username") or "?"),
            verified=bool(raw.get("verified", True)),
            verified_at=str(raw.get("verified_at") or iso(utcnow())),
            skin_url=raw.get("skin_url"),
        )


@dataclass(slots=True)
class VerificationCode:
    code: str
    discord_id: str
    created_at: str
    expires_at: str
    used: bool = False
    used_at: str | None = None

    @property
    def expires_dt(self) -> datetime:
        return parse_iso(self.expires_at) or utcnow()

    def is_expired(self, now: datetime | None = None) -> bool:
        return (now or utcnow()) >= self.expires_dt

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> "VerificationCode":
        return cls(
            code=str(raw["code"]),
            discord_id=str(raw["discord_id"]),
            created_at=str(raw["created_at"]),
            expires_at=str(raw["expires_at"]),
            used=bool(raw.get("used", False)),
            used_at=raw.get("used_at"),
        )


class Store:
    def __init__(self, path: Path) -> None:
        self._path = Path(path)
        self._lock = asyncio.Lock()
        self._users: dict[str, VerifiedUser] = {}
        self._uuid_index: dict[str, str] = {}
        self._codes: dict[str, VerificationCode] = {}
        self._rate: dict[str, list[float]] = {}
        self._dirty = False

    async def load(self) -> None:
        async with self._lock:
            self._path.parent.mkdir(parents=True, exist_ok=True)

            if not self._path.exists():
                log.info("Kein Datenspeicher gefunden - lege %s neu an.", self._path)
                self._persist_unlocked()
                return

            try:
                raw = json.loads(self._path.read_text(encoding="utf-8") or "{}")
            except (json.JSONDecodeError, OSError) as exc:
                backup = self._path.with_suffix(
                    f".corrupt-{int(time.time())}.json"
                )
                log.error(
                    "Datenspeicher %s ist beschädigt (%s). Sichere nach %s und "
                    "starte mit leerem Speicher.", self._path, exc, backup,
                )
                try:
                    shutil.copy2(self._path, backup)
                except OSError:
                    pass
                raw = {}

            for key, value in (raw.get("users") or {}).items():
                try:
                    self._users[str(key)] = VerifiedUser.from_dict(value)
                except (KeyError, TypeError) as exc:
                    log.warning("Überspringe defekten User-Eintrag %s: %s", key, exc)

            self._uuid_index = {
                u.minecraft_uuid.lower(): did for did, u in self._users.items()
            }

            for key, value in (raw.get("codes") or {}).items():
                try:
                    self._codes[str(key)] = VerificationCode.from_dict(value)
                except (KeyError, TypeError) as exc:
                    log.warning("Überspringe defekten Code-Eintrag: %s", exc)

            log.info(
                "Datenspeicher geladen: %d verifizierte User, %d Codes.",
                len(self._users), len(self._codes),
            )

    def _serialise(self) -> dict[str, Any]:
        return {
            "version": SCHEMA_VERSION,
            "users": {k: v.to_dict() for k, v in self._users.items()},
            "uuid_index": dict(self._uuid_index),
            "codes": {k: v.to_dict() for k, v in self._codes.items()},
        }

    def _persist_unlocked(self) -> None:
        tmp = self._path.with_suffix(".tmp")
        try:
            tmp.write_text(
                json.dumps(self._serialise(), indent=2, ensure_ascii=False),
                encoding="utf-8",
            )
            os.replace(tmp, self._path)
            self._dirty = False
        except OSError as exc:
            log.exception("Konnte Datenspeicher nicht schreiben: %s", exc)
            raise
        finally:
            if tmp.exists():
                try:
                    tmp.unlink()
                except OSError:
                    pass

    async def save(self) -> None:
        async with self._lock:
            self._persist_unlocked()

    async def get_user(self, discord_id: int | str) -> VerifiedUser | None:
        async with self._lock:
            return self._users.get(str(discord_id))

    async def get_user_by_uuid(self, uuid: str) -> VerifiedUser | None:
        async with self._lock:
            discord_id = self._uuid_index.get(uuid.lower())
            return self._users.get(discord_id) if discord_id else None

    async def all_users(self) -> list[VerifiedUser]:
        async with self._lock:
            return sorted(
                self._users.values(),
                key=lambda u: u.verified_at,
                reverse=True,
            )

    async def count_users(self) -> int:
        async with self._lock:
            return len(self._users)

    async def link(
        self,
        discord_id: int | str,
        minecraft_uuid: str,
        minecraft_username: str,
        skin_url: str | None = None,
    ) -> VerifiedUser:
        did = str(discord_id)
        uuid_l = minecraft_uuid.lower()

        async with self._lock:
            owner = self._uuid_index.get(uuid_l)
            if owner and owner != did:
                raise UUIDAlreadyLinked(owner)

            user = VerifiedUser(
                discord_id=did,
                minecraft_uuid=minecraft_uuid,
                minecraft_username=minecraft_username,
                verified=True,
                verified_at=iso(utcnow()),
                skin_url=skin_url,
            )
            self._users[did] = user
            self._uuid_index[uuid_l] = did
            self._persist_unlocked()
            return user

    async def unlink(self, discord_id: int | str) -> VerifiedUser | None:
        did = str(discord_id)
        async with self._lock:
            user = self._users.pop(did, None)
            if user:
                self._uuid_index.pop(user.minecraft_uuid.lower(), None)
            for code in [c for c, v in self._codes.items() if v.discord_id == did]:
                self._codes.pop(code, None)
            self._rate.pop(did, None)
            self._persist_unlocked()
            return user

    async def code_exists(self, code: str) -> bool:
        async with self._lock:
            return code.upper() in self._codes

    async def put_code(self, entry: VerificationCode) -> None:
        async with self._lock:
            for key in [
                c for c, v in self._codes.items()
                if v.discord_id == entry.discord_id and not v.used
            ]:
                self._codes.pop(key, None)

            self._codes[entry.code.upper()] = entry
            self._persist_unlocked()

    async def get_code(self, code: str) -> VerificationCode | None:
        async with self._lock:
            return self._codes.get(code.upper())

    async def consume_code(self, code: str) -> VerificationCode | None:
        async with self._lock:
            entry = self._codes.get(code.upper())
            if entry is None or entry.used:
                return None
            entry.used = True
            entry.used_at = iso(utcnow())
            self._persist_unlocked()
            return entry

    async def active_code_for(self, discord_id: int | str) -> VerificationCode | None:
        did = str(discord_id)
        now = utcnow()
        async with self._lock:
            for entry in self._codes.values():
                if entry.discord_id == did and not entry.used and not entry.is_expired(now):
                    return entry
            return None

    async def purge_expired_codes(self, keep_used_hours: int = 24) -> int:
        now = utcnow()
        cutoff = now - timedelta(hours=keep_used_hours)
        removed = 0
        async with self._lock:
            for key, entry in list(self._codes.items()):
                expired = entry.is_expired(now)
                used_old = entry.used and (parse_iso(entry.used_at) or now) < cutoff
                if expired or used_old:
                    self._codes.pop(key, None)
                    removed += 1
            if removed:
                self._persist_unlocked()
        return removed

    async def hit_rate_limit(
        self, discord_id: int | str, limit: int, window_seconds: int = 3600
    ) -> tuple[bool, int]:
        did = str(discord_id)
        now = time.monotonic()
        async with self._lock:
            hits = [t for t in self._rate.get(did, []) if now - t < window_seconds]
            if len(hits) >= limit:
                retry_in = int(window_seconds - (now - hits[0])) + 1
                self._rate[did] = hits
                return False, max(retry_in, 1)
            hits.append(now)
            self._rate[did] = hits
            return True, 0

    async def stats(self) -> dict[str, int]:
        now = utcnow()
        async with self._lock:
            active = sum(
                1 for c in self._codes.values() if not c.used and not c.is_expired(now)
            )
            return {
                "users": len(self._users),
                "codes_total": len(self._codes),
                "codes_active": active,
            }


class UUIDAlreadyLinked(Exception):
    def __init__(self, owner_discord_id: str) -> None:
        super().__init__(f"UUID bereits verknüpft mit {owner_discord_id}")
        self.owner_discord_id = owner_discord_id
