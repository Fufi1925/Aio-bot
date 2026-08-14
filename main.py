#!/usr/bin/env python3
from __future__ import annotations

import asyncio
import logging
import sys

import aiomysql
import discord

from bot.client import MCVerifyBot
from bot.config import BASE_DIR, Config, ConfigError
from bot.logging_setup import setup_logging

log = logging.getLogger("main")


def abort(message: str) -> None:
    print("\n" + "=" * 62, file=sys.stderr)
    print("  START FEHLGESCHLAGEN", file=sys.stderr)
    print("=" * 62, file=sys.stderr)
    print(message, file=sys.stderr)
    print("=" * 62 + "\n", file=sys.stderr)
    sys.exit(1)


async def run() -> None:
    try:
        config = Config.load()
    except ConfigError as exc:
        abort(str(exc))
        return

    setup_logging(
        level=config.log_level,
        log_dir=BASE_DIR / "logs",
        secrets=[config.token, config.http_api_key],
    )

    log.info("Starte Discord-Minecraft-Verifizierungsbot ...")

    bot = MCVerifyBot(config)
    try:
        await bot.start(config.token)
    except (aiomysql.Error, OSError) as exc:
        abort(
            f"Keine Verbindung zur MariaDB-Datenbank.\n\n"
            f"  {exc}\n\n"
            f"  Ziel: {config.db_user}@{config.db_host}:{config.db_port}"
            f"/{config.db_name}\n\n"
            "  -> Laeuft der Datenbank-Server?    systemctl status mariadb\n"
            "  -> Stimmen DB_USER und DB_PASSWORD in der .env?\n"
            "  -> Existiert die Datenbank und hat der User Rechte darauf?\n"
            "     CREATE DATABASE mcverify CHARACTER SET utf8mb4;\n"
            "     GRANT ALL ON mcverify.* TO 'mcbot'@'localhost';"
        )
    except discord.LoginFailure:
        abort(
            "Der DISCORD_TOKEN wurde von Discord abgelehnt.\n\n"
            "  -> Token im Developer Portal neu erzeugen:\n"
            "     https://discord.com/developers/applications\n"
            "     Bot -> Reset Token -> Wert in die .env eintragen."
        )
    except discord.PrivilegedIntentsRequired:
        abort(
            "Der 'SERVER MEMBERS INTENT' ist nicht aktiviert.\n\n"
            "  -> https://discord.com/developers/applications\n"
            "     Dein Bot -> Bot -> Privileged Gateway Intents\n"
            "     -> 'SERVER MEMBERS INTENT' einschalten und speichern."
        )
    except KeyboardInterrupt:
        pass
    finally:
        if not bot.is_closed():
            await bot.close()


def main() -> None:
    if sys.version_info < (3, 11):
        abort(
            f"Python 3.11 oder neuer wird benötigt "
            f"(gefunden: {sys.version.split()[0]})."
        )
    try:
        asyncio.run(run())
    except KeyboardInterrupt:
        print("\nBot durch Benutzer beendet.")


if __name__ == "__main__":
    main()
