from __future__ import annotations

import logging
from dataclasses import dataclass
from enum import Enum

import discord

from bot.config import Config
from bot.services.codes import CodeError, CodeService
from bot.services.mojang import MojangService, dash_uuid, is_valid_username
from bot.storage.store import Store, UUIDAlreadyLinked, VerifiedUser
from bot.theme import E_FAIL, E_OK, E_TIMER, E_WARN

log = logging.getLogger(__name__)


class LinkError(str, Enum):
    CODE_INVALID = "code_invalid"
    CODE_EXPIRED = "code_expired"
    CODE_USED = "code_used"
    BAD_USERNAME = "bad_username"
    UNKNOWN_PROFILE = "unknown_profile"
    MC_ALREADY_LINKED = "mc_already_linked"
    DISCORD_ALREADY_LINKED = "discord_already_linked"
    INTERNAL = "internal"


CODE_ERROR_MAP = {
    CodeError.INVALID: LinkError.CODE_INVALID,
    CodeError.EXPIRED: LinkError.CODE_EXPIRED,
    CodeError.USED: LinkError.CODE_USED,
    CodeError.RATE_LIMITED: LinkError.INTERNAL,
}

LINK_ERROR_TEXTS: dict[LinkError, tuple[str, str]] = {
    LinkError.CODE_INVALID: (
        f"{E_FAIL} Code ungültig",
        "Beispiel: `MC-583921`",
    ),
    LinkError.CODE_EXPIRED: (
        f"{E_TIMER} Code abgelaufen",
        "Fordere einen neuen an",
    ),
    LinkError.CODE_USED: (
        f"{E_FAIL} Code bereits verwendet",
        "Jeder Code gilt nur einmal",
    ),
    LinkError.BAD_USERNAME: (
        f"{E_FAIL} Ungültiger Name",
        "3-16 Zeichen: A-Z, a-z, 0-9, _",
    ),
    LinkError.UNKNOWN_PROFILE: (
        f"{E_FAIL} Account nicht gefunden",
        "Kein Mojang-Profil mit diesem Namen",
    ),
    LinkError.MC_ALREADY_LINKED: (
        f"{E_FAIL} Account bereits vergeben",
        "Gehört zu einem anderen Discord-Account",
    ),
    LinkError.DISCORD_ALREADY_LINKED: (
        f"{E_OK} Bereits verifiziert",
        "Du bist schon verknüpft",
    ),
    LinkError.INTERNAL: (
        f"{E_WARN} Interner Fehler",
        "Bitte später erneut versuchen",
    ),
}


@dataclass(slots=True)
class LinkResult:
    ok: bool
    user: VerifiedUser | None = None
    error: LinkError | None = None
    detail: str | None = None

    @property
    def error_texts(self) -> tuple[str, str]:
        return LINK_ERROR_TEXTS.get(
            self.error or LinkError.INTERNAL, LINK_ERROR_TEXTS[LinkError.INTERNAL]
        )


class VerificationService:
    def __init__(
        self,
        bot: discord.Client,
        config: Config,
        store: Store,
        codes: CodeService,
        mojang: MojangService,
    ) -> None:
        self.bot = bot
        self.config = config
        self.store = store
        self.codes = codes
        self.mojang = mojang

    async def get_link(self, discord_id: int) -> VerifiedUser | None:
        return await self.store.get_user(discord_id)

    async def is_verified(self, discord_id: int) -> bool:
        return await self.store.get_user(discord_id) is not None

    async def redeem(
        self,
        raw_code: str,
        minecraft_username: str | None = None,
        minecraft_uuid: str | None = None,
    ) -> LinkResult:
        entry, code_error = await self.codes.redeem(raw_code)
        if entry is None:
            return LinkResult(
                ok=False,
                error=CODE_ERROR_MAP.get(code_error or CodeError.INVALID,
                                         LinkError.CODE_INVALID),
            )

        discord_id = int(entry.discord_id)

        if minecraft_uuid:
            uuid = dash_uuid(minecraft_uuid)
            username = minecraft_username or "?"
            if username == "?":
                profile = await self.mojang.profile_by_uuid(uuid)
                if profile:
                    username = profile.username
            skin_url = f"https://mc-heads.net/skin/{uuid}"
        else:
            name = (minecraft_username or "").strip()
            if not is_valid_username(name):
                return LinkResult(ok=False, error=LinkError.BAD_USERNAME)

            profile = await self.mojang.profile_by_name(name)
            if profile is None:
                return LinkResult(ok=False, error=LinkError.UNKNOWN_PROFILE)

            uuid = profile.uuid
            username = profile.username
            skin_url = profile.skin_url

        existing = await self.store.get_user(discord_id)
        if existing is not None:
            return LinkResult(
                ok=False, error=LinkError.DISCORD_ALREADY_LINKED, user=existing
            )

        try:
            user = await self.store.link(
                discord_id=discord_id,
                minecraft_uuid=uuid,
                minecraft_username=username,
                skin_url=skin_url,
            )
        except UUIDAlreadyLinked as exc:
            log.warning(
                "Verknüpfung abgelehnt: UUID %s gehört bereits zu Discord-ID %s.",
                uuid, exc.owner_discord_id,
            )
            return LinkResult(
                ok=False,
                error=LinkError.MC_ALREADY_LINKED,
                detail=exc.owner_discord_id,
            )
        except Exception:
            log.exception("Unerwarteter Fehler beim Verknüpfen.")
            return LinkResult(ok=False, error=LinkError.INTERNAL)

        log.info(
            "Verifiziert: discord=%s <-> minecraft=%s (%s)",
            discord_id, username, uuid,
        )

        await self.grant_role(discord_id)
        await self.send_success_dm(discord_id, user)

        return LinkResult(ok=True, user=user)

    async def unlink(self, discord_id: int) -> VerifiedUser | None:
        user = await self.store.unlink(discord_id)
        if user:
            log.info(
                "Verifizierung aufgehoben: discord=%s (war %s / %s)",
                discord_id, user.minecraft_username, user.minecraft_uuid,
            )
            await self.revoke_role(discord_id)
        return user

    def _guild(self) -> discord.Guild | None:
        if self.config.guild_id:
            return self.bot.get_guild(self.config.guild_id)
        guilds = getattr(self.bot, "guilds", [])
        return guilds[0] if guilds else None

    async def grant_role(self, discord_id: int) -> bool:
        role_id = self.config.verified_role_id
        if not role_id:
            return False

        guild = self._guild()
        if guild is None:
            log.warning("Rolle nicht vergeben: Guild nicht gefunden.")
            return False

        role = guild.get_role(role_id)
        if role is None:
            log.warning("Rolle nicht vergeben: Rolle %s existiert nicht.", role_id)
            return False

        member = guild.get_member(discord_id)
        if member is None:
            try:
                member = await guild.fetch_member(discord_id)
            except (discord.NotFound, discord.HTTPException):
                log.warning("Rolle nicht vergeben: Member %s nicht auf dem Server.",
                            discord_id)
                return False

        if role in member.roles:
            return True

        try:
            await member.add_roles(role, reason="Minecraft-Verifizierung erfolgreich")
            log.info("Rolle '%s' an %s vergeben.", role.name, discord_id)
            return True
        except discord.Forbidden:
            log.error(
                "Keine Berechtigung, Rolle '%s' zu vergeben. Prüfe die "
                "Rollen-Hierarchie: die Bot-Rolle muss ÜBER '%s' stehen.",
                role.name, role.name,
            )
        except discord.HTTPException as exc:
            log.error("Rollenvergabe fehlgeschlagen: %s", exc)
        return False

    async def revoke_role(self, discord_id: int) -> bool:
        role_id = self.config.verified_role_id
        if not role_id:
            return False

        guild = self._guild()
        if guild is None:
            return False
        role = guild.get_role(role_id)
        if role is None:
            return False

        member = guild.get_member(discord_id)
        if member is None:
            try:
                member = await guild.fetch_member(discord_id)
            except (discord.NotFound, discord.HTTPException):
                return False

        if role not in member.roles:
            return True

        try:
            await member.remove_roles(role, reason="Verifizierung zurückgesetzt")
            return True
        except (discord.Forbidden, discord.HTTPException) as exc:
            log.error("Rolle konnte nicht entfernt werden: %s", exc)
            return False

    async def send_success_dm(self, discord_id: int, user: VerifiedUser) -> bool:
        from bot.ui.views import SuccessView

        try:
            target = self.bot.get_user(discord_id) or await self.bot.fetch_user(
                discord_id
            )
        except discord.HTTPException:
            log.warning("Erfolgs-DM: User %s nicht auffindbar.", discord_id)
            return False

        try:
            await target.send(view=SuccessView(user))
            return True
        except discord.Forbidden:
            log.info("Erfolgs-DM an %s nicht möglich (DMs deaktiviert).", discord_id)
        except discord.HTTPException as exc:
            log.warning("Erfolgs-DM fehlgeschlagen: %s", exc)
        return False
