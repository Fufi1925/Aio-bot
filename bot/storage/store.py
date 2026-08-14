from __future__ import annotations

import asyncio
import logging
import warnings
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

import aiomysql

log = logging.getLogger(__name__)

DUPLICATE_ENTRY = 1062


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).isoformat()


def parse_iso(value: str | datetime | None) -> datetime | None:
    if not value:
        return None
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    try:
        dt = datetime.fromisoformat(value)
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def to_db(dt: datetime) -> datetime:
    return dt.astimezone(timezone.utc).replace(tzinfo=None, microsecond=0)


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

    @classmethod
    def from_row(cls, row: dict[str, Any]) -> "VerifiedUser":
        verified_at = row.get("verified_at")
        return cls(
            discord_id=str(row["discord_id"]),
            minecraft_uuid=str(row["minecraft_uuid"]),
            minecraft_username=str(row.get("minecraft_username") or "?"),
            verified=bool(row.get("verified", True)),
            verified_at=iso(parse_iso(verified_at) or utcnow()),
            skin_url=row.get("skin_url"),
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

    @classmethod
    def from_row(cls, row: dict[str, Any]) -> "VerificationCode":
        used_at = parse_iso(row.get("used_at"))
        return cls(
            code=str(row["code"]),
            discord_id=str(row["discord_id"]),
            created_at=iso(parse_iso(row.get("created_at")) or utcnow()),
            expires_at=iso(parse_iso(row.get("expires_at")) or utcnow()),
            used=bool(row.get("used", False)),
            used_at=iso(used_at) if used_at else None,
        )


SCHEMA = (
    """
    CREATE TABLE IF NOT EXISTS users (
        discord_id         BIGINT UNSIGNED NOT NULL,
        minecraft_uuid     CHAR(36)        NOT NULL,
        minecraft_username VARCHAR(16)     NOT NULL,
        verified           TINYINT(1)      NOT NULL DEFAULT 1,
        verified_at        DATETIME        NOT NULL,
        skin_url           VARCHAR(255)             DEFAULT NULL,
        PRIMARY KEY (discord_id),
        UNIQUE KEY uq_users_uuid (minecraft_uuid),
        KEY ix_users_username (minecraft_username)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
    """,
    """
    CREATE TABLE IF NOT EXISTS verification_codes (
        code       VARCHAR(16)     NOT NULL,
        discord_id BIGINT UNSIGNED NOT NULL,
        created_at DATETIME        NOT NULL,
        expires_at DATETIME        NOT NULL,
        used       TINYINT(1)      NOT NULL DEFAULT 0,
        used_at    DATETIME                 DEFAULT NULL,
        PRIMARY KEY (code),
        KEY ix_codes_discord (discord_id),
        KEY ix_codes_expires (expires_at),
        KEY ix_codes_open (discord_id, used, expires_at)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
    """,
    """
    CREATE TABLE IF NOT EXISTS rate_limits (
        discord_id BIGINT UNSIGNED NOT NULL,
        hit_at     DATETIME        NOT NULL,
        KEY ix_rate (discord_id, hit_at)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
    """,
)


class Store:
    def __init__(
        self,
        host: str = "127.0.0.1",
        port: int = 3306,
        user: str = "mcbot",
        password: str = "",
        database: str = "mcverify",
        pool_min: int = 1,
        pool_max: int = 10,
    ) -> None:
        self._host = host
        self._port = port
        self._user = user
        self._password = password
        self._database = database
        self._pool_min = pool_min
        self._pool_max = pool_max
        self._pool: aiomysql.Pool | None = None
        self._lock = asyncio.Lock()

    @classmethod
    def from_config(cls, config: Any) -> "Store":
        return cls(
            host=config.db_host,
            port=config.db_port,
            user=config.db_user,
            password=config.db_password,
            database=config.db_name,
            pool_min=config.db_pool_min,
            pool_max=config.db_pool_max,
        )

    async def load(self) -> None:
        self._pool = await aiomysql.create_pool(
            host=self._host,
            port=self._port,
            user=self._user,
            password=self._password,
            db=self._database,
            minsize=self._pool_min,
            maxsize=self._pool_max,
            autocommit=True,
            charset="utf8mb4",
            connect_timeout=10,
            pool_recycle=3600,
        )

        async with self._pool.acquire() as conn:
            async with conn.cursor() as cur:
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore")
                    for statement in SCHEMA:
                        await cur.execute(statement)
                await cur.execute("SELECT VERSION()")
                version = (await cur.fetchone())[0]
                await cur.execute("SELECT COUNT(*) FROM users")
                users = (await cur.fetchone())[0]
                await cur.execute("SELECT COUNT(*) FROM verification_codes")
                codes = (await cur.fetchone())[0]

        log.info("MariaDB %s verbunden (%s@%s:%s/%s).",
                 version, self._user, self._host, self._port, self._database)
        log.info("Datenbank geladen: %d verifizierte User, %d Codes.", users, codes)

    async def close(self) -> None:
        if self._pool is not None:
            self._pool.close()
            await self._pool.wait_closed()
            self._pool = None

    async def save(self) -> None:
        return None

    def _require_pool(self) -> aiomysql.Pool:
        if self._pool is None:
            raise RuntimeError("Store.load() wurde nicht aufgerufen.")
        return self._pool

    async def _fetchone(self, sql: str, args: tuple = ()) -> dict[str, Any] | None:
        pool = self._require_pool()
        async with pool.acquire() as conn:
            async with conn.cursor(aiomysql.DictCursor) as cur:
                await cur.execute(sql, args)
                return await cur.fetchone()

    async def _fetchall(self, sql: str, args: tuple = ()) -> list[dict[str, Any]]:
        pool = self._require_pool()
        async with pool.acquire() as conn:
            async with conn.cursor(aiomysql.DictCursor) as cur:
                await cur.execute(sql, args)
                return list(await cur.fetchall())

    async def _execute(self, sql: str, args: tuple = ()) -> int:
        pool = self._require_pool()
        async with pool.acquire() as conn:
            async with conn.cursor() as cur:
                await cur.execute(sql, args)
                return cur.rowcount

    async def get_user(self, discord_id: int | str) -> VerifiedUser | None:
        row = await self._fetchone(
            "SELECT * FROM users WHERE discord_id = %s", (int(discord_id),)
        )
        return VerifiedUser.from_row(row) if row else None

    async def get_user_by_uuid(self, uuid: str) -> VerifiedUser | None:
        row = await self._fetchone(
            "SELECT * FROM users WHERE minecraft_uuid = %s", (uuid.lower(),)
        )
        return VerifiedUser.from_row(row) if row else None

    async def all_users(self) -> list[VerifiedUser]:
        rows = await self._fetchall("SELECT * FROM users ORDER BY verified_at DESC")
        return [VerifiedUser.from_row(row) for row in rows]

    async def count_users(self) -> int:
        row = await self._fetchone("SELECT COUNT(*) AS n FROM users")
        return int(row["n"]) if row else 0

    async def link(
        self,
        discord_id: int | str,
        minecraft_uuid: str,
        minecraft_username: str,
        skin_url: str | None = None,
    ) -> VerifiedUser:
        did = int(discord_id)
        uuid = minecraft_uuid.lower()
        now = utcnow()

        pool = self._require_pool()
        async with pool.acquire() as conn:
            async with conn.cursor(aiomysql.DictCursor) as cur:
                try:
                    await cur.execute(
                        "INSERT INTO users (discord_id, minecraft_uuid, "
                        "minecraft_username, verified, verified_at, skin_url) "
                        "VALUES (%s, %s, %s, 1, %s, %s)",
                        (did, uuid, minecraft_username, to_db(now), skin_url),
                    )
                except aiomysql.IntegrityError as exc:
                    if exc.args[0] != DUPLICATE_ENTRY:
                        raise

                    await cur.execute(
                        "SELECT discord_id FROM users WHERE minecraft_uuid = %s",
                        (uuid,),
                    )
                    owner = await cur.fetchone()
                    if owner and int(owner["discord_id"]) != did:
                        raise UUIDAlreadyLinked(str(owner["discord_id"])) from None

                    await cur.execute(
                        "UPDATE users SET minecraft_uuid = %s, "
                        "minecraft_username = %s, verified = 1, "
                        "verified_at = %s, skin_url = %s "
                        "WHERE discord_id = %s",
                        (uuid, minecraft_username, to_db(now), skin_url, did),
                    )

        return VerifiedUser(
            discord_id=str(did),
            minecraft_uuid=uuid,
            minecraft_username=minecraft_username,
            verified=True,
            verified_at=iso(now),
            skin_url=skin_url,
        )

    async def unlink(self, discord_id: int | str) -> VerifiedUser | None:
        did = int(discord_id)
        user = await self.get_user(did)
        if user is None:
            return None

        pool = self._require_pool()
        async with pool.acquire() as conn:
            await conn.begin()
            try:
                async with conn.cursor() as cur:
                    await cur.execute("DELETE FROM users WHERE discord_id = %s", (did,))
                    await cur.execute(
                        "DELETE FROM verification_codes WHERE discord_id = %s", (did,)
                    )
                    await cur.execute(
                        "DELETE FROM rate_limits WHERE discord_id = %s", (did,)
                    )
                await conn.commit()
            except Exception:
                await conn.rollback()
                raise
        return user

    async def code_exists(self, code: str) -> bool:
        row = await self._fetchone(
            "SELECT 1 AS n FROM verification_codes WHERE code = %s", (code.upper(),)
        )
        return row is not None

    async def put_code(self, entry: VerificationCode) -> None:
        did = int(entry.discord_id)
        pool = self._require_pool()
        async with pool.acquire() as conn:
            await conn.begin()
            try:
                async with conn.cursor() as cur:
                    await cur.execute(
                        "DELETE FROM verification_codes "
                        "WHERE discord_id = %s AND used = 0",
                        (did,),
                    )
                    await cur.execute(
                        "INSERT INTO verification_codes "
                        "(code, discord_id, created_at, expires_at, used) "
                        "VALUES (%s, %s, %s, %s, 0)",
                        (
                            entry.code.upper(),
                            did,
                            to_db(parse_iso(entry.created_at) or utcnow()),
                            to_db(parse_iso(entry.expires_at) or utcnow()),
                        ),
                    )
                await conn.commit()
            except Exception:
                await conn.rollback()
                raise

    async def get_code(self, code: str) -> VerificationCode | None:
        row = await self._fetchone(
            "SELECT * FROM verification_codes WHERE code = %s", (code.upper(),)
        )
        return VerificationCode.from_row(row) if row else None

    async def consume_code(self, code: str) -> VerificationCode | None:
        upper = code.upper()
        now = utcnow()

        pool = self._require_pool()
        async with pool.acquire() as conn:
            async with conn.cursor() as cur:
                affected = await cur.execute(
                    "UPDATE verification_codes SET used = 1, used_at = %s "
                    "WHERE code = %s AND used = 0",
                    (to_db(now), upper),
                )
        if not affected:
            return None
        return await self.get_code(upper)

    async def active_code_for(self, discord_id: int | str) -> VerificationCode | None:
        row = await self._fetchone(
            "SELECT * FROM verification_codes "
            "WHERE discord_id = %s AND used = 0 AND expires_at > %s "
            "ORDER BY created_at DESC LIMIT 1",
            (int(discord_id), to_db(utcnow())),
        )
        return VerificationCode.from_row(row) if row else None

    async def purge_expired_codes(self, keep_used_hours: int = 24) -> int:
        now = utcnow()
        cutoff = to_db(now - timedelta(hours=keep_used_hours))
        removed = await self._execute(
            "DELETE FROM verification_codes "
            "WHERE (used = 0 AND expires_at <= %s) "
            "   OR (used = 1 AND used_at IS NOT NULL AND used_at < %s)",
            (to_db(now), cutoff),
        )
        await self._execute(
            "DELETE FROM rate_limits WHERE hit_at < %s",
            (to_db(now - timedelta(hours=2)),),
        )
        return removed

    async def hit_rate_limit(
        self, discord_id: int | str, limit: int, window_seconds: int = 3600
    ) -> tuple[bool, int]:
        did = int(discord_id)
        now = utcnow()
        since = to_db(now - timedelta(seconds=window_seconds))

        async with self._lock:
            pool = self._require_pool()
            async with pool.acquire() as conn:
                async with conn.cursor(aiomysql.DictCursor) as cur:
                    await cur.execute(
                        "DELETE FROM rate_limits WHERE discord_id = %s AND hit_at < %s",
                        (did, since),
                    )
                    await cur.execute(
                        "SELECT COUNT(*) AS n, MIN(hit_at) AS oldest "
                        "FROM rate_limits WHERE discord_id = %s",
                        (did,),
                    )
                    row = await cur.fetchone()
                    hits = int(row["n"]) if row else 0

                    if hits >= limit:
                        oldest = parse_iso(row["oldest"]) or now
                        retry = int(
                            window_seconds - (now - oldest).total_seconds()
                        ) + 1
                        return False, max(retry, 1)

                    await cur.execute(
                        "INSERT INTO rate_limits (discord_id, hit_at) VALUES (%s, %s)",
                        (did, to_db(now)),
                    )
        return True, 0

    async def stats(self) -> dict[str, int]:
        row = await self._fetchone(
            "SELECT "
            "(SELECT COUNT(*) FROM users) AS users, "
            "(SELECT COUNT(*) FROM verification_codes) AS codes_total, "
            "(SELECT COUNT(*) FROM verification_codes "
            " WHERE used = 0 AND expires_at > %s) AS codes_active",
            (to_db(utcnow()),),
        )
        if not row:
            return {"users": 0, "codes_total": 0, "codes_active": 0}
        return {
            "users": int(row["users"]),
            "codes_total": int(row["codes_total"]),
            "codes_active": int(row["codes_active"]),
        }


class UUIDAlreadyLinked(Exception):
    def __init__(self, owner_discord_id: str) -> None:
        super().__init__(f"UUID bereits verknüpft mit {owner_discord_id}")
        self.owner_discord_id = owner_discord_id
