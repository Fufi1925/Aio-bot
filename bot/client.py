from __future__ import annotations

import logging

import discord
from discord.ext import commands

from bot.config import Config
from bot.services.codes import CodeService
from bot.services.mojang import MojangService
from bot.services.verification import VerificationService
from bot.storage.store import Store
from bot.theme import emoji_report, validate_emojis

log = logging.getLogger(__name__)

INITIAL_COGS = (
    "bot.cogs.verification",
    "bot.cogs.admin",
)


class MCVerifyBot(commands.Bot):
    def __init__(self, config: Config) -> None:
        intents = discord.Intents.default()
        intents.members = True
        intents.message_content = False

        super().__init__(
            command_prefix=commands.when_mentioned,
            intents=intents,
            help_command=None,
            allowed_mentions=discord.AllowedMentions(
                everyone=False, roles=False, users=True
            ),
        )

        self.config = config
        self.store = Store(config.data_file)
        self.codes = CodeService(self.store, ttl_minutes=config.code_ttl_minutes)
        self.mojang = MojangService()
        self.verification = VerificationService(
            bot=self,
            config=config,
            store=self.store,
            codes=self.codes,
            mojang=self.mojang,
        )
        self._synced = False

    async def setup_hook(self) -> None:
        await self.store.load()

        for extension in INITIAL_COGS:
            try:
                await self.load_extension(extension)
                log.info("Cog geladen: %s", extension)
            except Exception:
                log.exception("Cog '%s' konnte nicht geladen werden.", extension)
                raise

        await self._sync_commands()

    async def _sync_commands(self) -> None:
        try:
            if self.config.guild_id:
                guild = discord.Object(id=self.config.guild_id)
                self.tree.copy_global_to(guild=guild)
                synced = await self.tree.sync(guild=guild)
                log.info(
                    "%d Slash-Commands für Guild %s synchronisiert: %s",
                    len(synced), self.config.guild_id,
                    ", ".join(f"/{c.name}" for c in synced),
                )
            else:
                synced = await self.tree.sync()
                log.info(
                    "%d globale Slash-Commands synchronisiert "
                    "(Propagation kann bis zu 1 Stunde dauern): %s",
                    len(synced), ", ".join(f"/{c.name}" for c in synced),
                )
            self._synced = True
        except discord.HTTPException as exc:
            log.error("Slash-Commands konnten nicht synchronisiert werden: %s", exc)

    async def on_ready(self) -> None:
        assert self.user is not None
        log.info("=" * 62)
        log.info("Eingeloggt als %s (ID: %s)", self.user, self.user.id)
        log.info("Server: %d | Konfiguration: %s",
                 len(self.guilds), self.config.safe_summary())

        log.info("Emojis: %s", emoji_report())
        for problem in validate_emojis():
            log.warning("Emoji-Problem: %s", problem)
        await self._check_custom_emojis()

        if not self.config.admin_user_ids:
            log.warning(
                "!! Es ist KEIN Admin konfiguriert. /panel, /reset und /list "
                "sind damit für niemanden nutzbar. Trage deine Discord-User-ID "
                "in bot/config.py (ADMIN_USER_IDS_HARDCODED) oder in der .env "
                "(ADMIN_USER_IDS) ein."
            )

        self._warn_about_missing_ids()
        log.info("=" * 62)

        try:
            await self.change_presence(
                activity=discord.Activity(
                    type=discord.ActivityType.watching,
                    name="Minecraft-Verifizierungen",
                ),
                status=discord.Status.online,
            )
        except discord.HTTPException:
            pass

    async def _check_custom_emojis(self) -> None:
        from bot import theme

        available = {emoji.id for emoji in self.emojis}
        try:
            app_emojis = await self.fetch_application_emojis()
            available |= {emoji.id for emoji in app_emojis}
        except (discord.HTTPException, AttributeError):
            pass

        missing: list[str] = []
        for name, value in vars(theme).items():
            if not name.startswith("E_") or not isinstance(value, str):
                continue
            match = theme.CUSTOM_EMOJI_RE.match(value)
            if match and int(match.group(3)) not in available:
                missing.append(f"{name} (:{match.group(2)}:)")

        if missing:
            log.warning(
                "%d Custom-Emoji(s) sind für den Bot nicht erreichbar: %s",
                len(missing), ", ".join(missing),
            )
            log.warning(
                "Discord zeigt sie dann nur als Text an. Lösung: den Bot auf "
                "den Server einladen, auf dem die Emojis liegen - oder die "
                "Emojis im Developer Portal unter 'Emojis' hochladen."
            )
        else:
            log.info("Alle Custom-Emojis sind erreichbar.")

    def _warn_about_missing_ids(self) -> None:
        guild = (
            self.get_guild(self.config.guild_id) if self.config.guild_id else None
        )
        if self.config.guild_id and guild is None:
            log.warning(
                "GUILD_ID %s gefunden? Nein - der Bot ist auf diesem Server nicht.",
                self.config.guild_id,
            )
            return
        if guild is None:
            return

        if self.config.verified_role_id and not guild.get_role(
            self.config.verified_role_id
        ):
            log.warning("VERIFIED_ROLE_ID %s existiert nicht auf %s.",
                        self.config.verified_role_id, guild.name)
        if self.config.log_channel_id and not guild.get_channel(
            self.config.log_channel_id
        ):
            log.warning("LOG_CHANNEL_ID %s existiert nicht.",
                        self.config.log_channel_id)

        if self.config.verified_role_id:
            role = guild.get_role(self.config.verified_role_id)
            if role and guild.me.top_role <= role:
                log.warning(
                    "Rollen-Hierarchie: Die Bot-Rolle steht NICHT über '%s'. "
                    "Der Bot kann diese Rolle deshalb nicht vergeben.",
                    role.name,
                )

    async def on_app_command_error(
        self, interaction: discord.Interaction, error: Exception
    ) -> None:
        log.exception("Fehler in Slash-Command: %s", error)

    async def close(self) -> None:
        log.info("Bot wird beendet - speichere Daten ...")
        try:
            await self.store.save()
        except Exception:
            log.exception("Daten konnten beim Beenden nicht gespeichert werden.")
        try:
            await self.mojang.close()
        except Exception:
            pass
        await super().close()
        log.info("Beendet.")
