from __future__ import annotations

import asyncio
import logging
import re
from dataclasses import dataclass

import aiohttp

log = logging.getLogger(__name__)

MOJANG_PROFILE_URL = "https://api.mojang.com/users/profiles/minecraft/{name}"
SESSION_PROFILE_URL = (
    "https://sessionserver.mojang.com/session/minecraft/profile/{uuid}"
)

USERNAME_RE = re.compile(r"^[A-Za-z0-9_]{3,16}$")
UUID_RE = re.compile(r"^[0-9a-fA-F]{8}-?[0-9a-fA-F]{4}-?[0-9a-fA-F]{4}-?"
                     r"[0-9a-fA-F]{4}-?[0-9a-fA-F]{12}$")

REQUEST_TIMEOUT = aiohttp.ClientTimeout(total=8)


def is_valid_username(name: str) -> bool:
    return bool(USERNAME_RE.match(name or ""))


def is_valid_uuid(value: str) -> bool:
    return bool(UUID_RE.match(value or ""))


def dash_uuid(raw: str) -> str:
    clean = raw.replace("-", "").lower()
    if len(clean) != 32:
        return raw.lower()
    return (
        f"{clean[0:8]}-{clean[8:12]}-{clean[12:16]}-{clean[16:20]}-{clean[20:32]}"
    )


@dataclass(slots=True)
class MinecraftProfile:
    uuid: str
    username: str

    @property
    def head_url(self) -> str:
        return f"https://mc-heads.net/avatar/{self.uuid}/128"

    @property
    def body_url(self) -> str:
        return f"https://mc-heads.net/body/{self.uuid}/128"

    @property
    def skin_url(self) -> str:
        return f"https://mc-heads.net/skin/{self.uuid}"


class MojangService:
    def __init__(self) -> None:
        self._session: aiohttp.ClientSession | None = None
        self._cache: dict[str, MinecraftProfile] = {}
        self._lock = asyncio.Lock()

    async def _ensure_session(self) -> aiohttp.ClientSession:
        if self._session is None or self._session.closed:
            self._session = aiohttp.ClientSession(
                timeout=REQUEST_TIMEOUT,
                headers={"User-Agent": "MCVerifyBot/1.0 (Discord verification)"},
            )
        return self._session

    async def close(self) -> None:
        if self._session and not self._session.closed:
            await self._session.close()

    async def profile_by_name(self, username: str) -> MinecraftProfile | None:
        if not is_valid_username(username):
            return None

        key = username.lower()
        async with self._lock:
            cached = self._cache.get(key)
        if cached:
            return cached

        session = await self._ensure_session()
        try:
            async with session.get(MOJANG_PROFILE_URL.format(name=username)) as resp:
                if resp.status == 404:
                    return None
                if resp.status == 429:
                    log.warning("Mojang-API Rate-Limit erreicht (429).")
                    return None
                if resp.status != 200:
                    log.warning("Mojang-API antwortete mit HTTP %s.", resp.status)
                    return None
                data = await resp.json()
        except (aiohttp.ClientError, asyncio.TimeoutError) as exc:
            log.warning("Mojang-API nicht erreichbar: %s", exc)
            return None
        except ValueError as exc:
            log.warning("Mojang-API lieferte ungültiges JSON: %s", exc)
            return None

        raw_id = str(data.get("id") or "")
        name = str(data.get("name") or username)
        if not raw_id:
            return None

        profile = MinecraftProfile(uuid=dash_uuid(raw_id), username=name)
        async with self._lock:
            self._cache[key] = profile
            self._cache[profile.uuid] = profile
        return profile

    async def profile_by_uuid(self, uuid: str) -> MinecraftProfile | None:
        if not is_valid_uuid(uuid):
            return None

        canonical = dash_uuid(uuid)
        async with self._lock:
            cached = self._cache.get(canonical)
        if cached:
            return cached

        session = await self._ensure_session()
        try:
            async with session.get(
                SESSION_PROFILE_URL.format(uuid=canonical.replace("-", ""))
            ) as resp:
                if resp.status != 200:
                    return None
                data = await resp.json()
        except (aiohttp.ClientError, asyncio.TimeoutError, ValueError) as exc:
            log.warning("Mojang-Session-API nicht erreichbar: %s", exc)
            return None

        profile = MinecraftProfile(
            uuid=canonical, username=str(data.get("name") or "?")
        )
        async with self._lock:
            self._cache[canonical] = profile
        return profile
