from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent

load_dotenv(BASE_DIR / ".env", override=False)


ADMIN_USER_IDS_HARDCODED: set[int] = {
}


def _env_str(key: str, default: str = "") -> str:
    return (os.getenv(key) or default).strip()


def _env_int(key: str, default: int) -> int:
    raw = _env_str(key)
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError:
        raise ConfigError(f"Umgebungsvariable {key}='{raw}' ist keine gültige Zahl.")


def _env_opt_int(key: str) -> int | None:
    raw = _env_str(key).lower()
    if raw in ("", "0", "none", "null", "-"):
        return None
    try:
        return int(raw)
    except ValueError:
        raise ConfigError(f"Umgebungsvariable {key}='{raw}' ist keine gültige ID.")


def _env_bool(key: str, default: bool = False) -> bool:
    raw = _env_str(key).lower()
    if not raw:
        return default
    return raw in ("1", "true", "yes", "y", "on", "ja")


def _env_id_set(key: str) -> set[int]:
    raw = _env_str(key)
    out: set[int] = set()
    for part in raw.replace(";", ",").split(","):
        part = part.strip()
        if not part:
            continue
        try:
            out.add(int(part))
        except ValueError:
            raise ConfigError(f"'{part}' in {key} ist keine gültige Discord-ID.")
    return out


class ConfigError(RuntimeError):
    pass


@dataclass(slots=True)
class Config:
    token: str

    guild_id: int | None = None
    verified_role_id: int | None = None
    log_channel_id: int | None = None

    admin_user_ids: set[int] = field(default_factory=set)

    code_ttl_minutes: int = 10
    code_requests_per_hour: int = 5

    db_host: str = "127.0.0.1"
    db_port: int = 3306
    db_user: str = "mcbot"
    db_password: str = ""
    db_name: str = "mcverify"
    db_pool_min: int = 1
    db_pool_max: int = 10

    log_level: str = "INFO"

    http_api_enabled: bool = False
    http_api_host: str = "127.0.0.1"
    http_api_port: int = 8080
    http_api_key: str = ""

    @classmethod
    def load(cls) -> "Config":
        token = _env_str("DISCORD_TOKEN")
        if not token:
            raise ConfigError(
                "DISCORD_TOKEN fehlt.\n"
                "  -> Lege eine .env-Datei an (cp .env.example .env)\n"
                "  -> und trage dort DISCORD_TOKEN=... ein."
            )
        if token.lower().startswith("dein_") or token == "DEIN_BOT_TOKEN_HIER":
            raise ConfigError("DISCORD_TOKEN ist noch der Platzhalter aus .env.example.")

        admins = set(ADMIN_USER_IDS_HARDCODED) | _env_id_set("ADMIN_USER_IDS")

        db_password = _env_str("DB_PASSWORD")
        if not db_password:
            raise ConfigError(
                "DB_PASSWORD fehlt.\n"
                "  -> Trage in der .env die Zugangsdaten deiner MariaDB ein.\n"
                "     Siehe .env.example und den Abschnitt 'Datenbank' in der README."
            )

        cfg = cls(
            token=token,
            guild_id=_env_opt_int("GUILD_ID"),
            verified_role_id=_env_opt_int("VERIFIED_ROLE_ID"),
            log_channel_id=_env_opt_int("LOG_CHANNEL_ID"),
            admin_user_ids=admins,
            code_ttl_minutes=max(1, _env_int("CODE_TTL_MINUTES", 10)),
            code_requests_per_hour=max(1, _env_int("CODE_REQUESTS_PER_HOUR", 5)),
            db_host=_env_str("DB_HOST", "127.0.0.1"),
            db_port=_env_int("DB_PORT", 3306),
            db_user=_env_str("DB_USER", "mcbot"),
            db_password=db_password,
            db_name=_env_str("DB_NAME", "mcverify"),
            db_pool_min=max(1, _env_int("DB_POOL_MIN", 1)),
            db_pool_max=max(2, _env_int("DB_POOL_MAX", 10)),
            log_level=_env_str("LOG_LEVEL", "INFO").upper(),
            http_api_enabled=_env_bool("HTTP_API_ENABLED", False),
            http_api_host=_env_str("HTTP_API_HOST", "127.0.0.1"),
            http_api_port=_env_int("HTTP_API_PORT", 8080),
            http_api_key=_env_str("HTTP_API_KEY"),
        )

        if cfg.http_api_enabled and len(cfg.http_api_key) < 24:
            raise ConfigError(
                "HTTP_API_ENABLED=true, aber HTTP_API_KEY fehlt oder ist zu kurz "
                "(mindestens 24 Zeichen). Erzeugen mit:\n"
                '  python -c "import secrets;print(secrets.token_urlsafe(48))"'
            )

        return cfg

    def is_admin(self, user_id: int) -> bool:
        return user_id in self.admin_user_ids

    def safe_summary(self) -> str:
        return (
            f"guild_id={self.guild_id} "
            f"verified_role={self.verified_role_id} "
            f"log_channel={self.log_channel_id} "
            f"admins={len(self.admin_user_ids)} "
            f"code_ttl={self.code_ttl_minutes}min "
            f"http_api={'on' if self.http_api_enabled else 'off'} "
            f"db={self.db_user}@{self.db_host}:{self.db_port}/{self.db_name}"
        )
