from __future__ import annotations

import logging

import aiomysql
import discord
from discord import app_commands
from discord.ext import commands, tasks

from bot.theme import (
    COLOR_SUCCESS,
    E_FAIL,
    E_MAIL,
    E_OK,
    E_TIMER,
    E_WARN,
)
from bot.ui.modals import RedeemModal
from bot.ui.views import (
    CID_STATUS_BUTTON,
    CID_VERIFY_BUTTON,
    AlreadyVerifiedView,
    CodeDMView,
    DMFailedView,
    ErrorView,
    LoadingView,
    LogView,
    NoticeView,
    PanelView,
    StatusView,
    SuccessView,
)

log = logging.getLogger(__name__)


class VerificationCog(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        self.config = bot.config
        self.store = bot.store
        self.codes = bot.codes
        self.service = bot.verification

    async def cog_load(self) -> None:
        self.cleanup_codes.start()

    async def cog_unload(self) -> None:
        self.cleanup_codes.cancel()

    @tasks.loop(minutes=5)
    async def cleanup_codes(self) -> None:
        try:
            removed = await self.codes.purge()
            if removed:
                log.debug("Aufräumen: %d abgelaufene/alte Codes entfernt.", removed)
        except (RuntimeError, aiomysql.Error) as exc:
            log.warning("Aufräumen übersprungen, Datenbank nicht erreichbar: %s", exc)
        except Exception:
            log.exception("Fehler beim Aufräumen der Codes.")

    @cleanup_codes.before_loop
    async def _before_cleanup(self) -> None:
        try:
            await self.bot.wait_until_ready()
        except RuntimeError:
            pass

    @commands.Cog.listener()
    async def on_interaction(self, interaction: discord.Interaction) -> None:
        if interaction.type is not discord.InteractionType.component:
            return

        custom_id = (interaction.data or {}).get("custom_id", "")
        try:
            if custom_id == CID_VERIFY_BUTTON:
                await self.handle_verify_click(interaction)
            elif custom_id == CID_STATUS_BUTTON:
                await self.handle_status_click(interaction)
        except discord.NotFound:
            log.debug("Interaktion %s abgelaufen.", custom_id)
        except Exception:
            log.exception("Fehler bei Button-Interaktion %s.", custom_id)
            await self._safe_error(interaction)

    async def _safe_error(self, interaction: discord.Interaction) -> None:
        view = ErrorView(
            f"{E_WARN} Fehler",
            "Bitte gleich noch einmal versuchen",
        )
        try:
            if interaction.response.is_done():
                await interaction.followup.send(view=view, ephemeral=True)
            else:
                await interaction.response.send_message(view=view, ephemeral=True)
        except discord.HTTPException:
            pass

    async def handle_verify_click(self, interaction: discord.Interaction) -> None:
        user_id = interaction.user.id

        existing = await self.service.get_link(user_id)
        if existing is not None:
            await interaction.response.send_message(
                view=AlreadyVerifiedView(existing),
                ephemeral=True,
            )
            return

        allowed, retry_in = await self.store.hit_rate_limit(
            user_id, self.config.code_requests_per_hour
        )
        if not allowed:
            minutes = max(1, retry_in // 60)
            await interaction.response.send_message(
                view=ErrorView(
                    f"{E_TIMER} Zu viele Anfragen",
                    f"Warte noch **{minutes} Minute(n)**",
                    colour=discord.Colour(0xFAA61A),
                ),
                ephemeral=True,
            )
            return

        await interaction.response.defer(ephemeral=True, thinking=True)

        entry = await self.store.active_code_for(user_id)
        reused = entry is not None
        if entry is None:
            entry = await self.codes.create_for(user_id)

        try:
            await interaction.user.send(
                view=CodeDMView(entry, self.config.code_ttl_minutes)
            )
        except discord.Forbidden:
            await interaction.followup.send(view=DMFailedView(), ephemeral=True)
            return
        except discord.HTTPException as exc:
            log.warning("DM an %s fehlgeschlagen: %s", user_id, exc)
            await interaction.followup.send(view=DMFailedView(), ephemeral=True)
            return

        await interaction.followup.send(
            view=NoticeView(
                f"{E_MAIL} Code verschickt",
                "Dein bestehender Code gilt weiter" if reused
                else "Schau in deine Direktnachrichten",
                colour=COLOR_SUCCESS,
                footer=f"{E_TIMER} {self.config.code_ttl_minutes} Minuten gültig",
            ),
            ephemeral=True,
        )

    async def handle_status_click(self, interaction: discord.Interaction) -> None:
        link = await self.service.get_link(interaction.user.id)
        await interaction.response.send_message(
            view=StatusView(link, interaction.user), ephemeral=True
        )


    @app_commands.command(
        name="panel",
        description="Sendet das Minecraft-Verifizierungspanel in diesen Channel.",
    )
    @app_commands.describe(
        channel="Zielkanal (Standard: der aktuelle Kanal)",
    )
    async def panel(
        self,
        interaction: discord.Interaction,
        channel: discord.TextChannel | None = None,
    ) -> None:
        if not self.config.is_admin(interaction.user.id):
            await interaction.response.send_message(
                view=ErrorView(
                    f"{E_FAIL} Keine Berechtigung",
                    "Nur für hinterlegte Admins",
                ),
                ephemeral=True,
            )
            return

        target = channel or interaction.channel
        if not isinstance(target, discord.TextChannel):
            await interaction.response.send_message(
                view=ErrorView(
                    f"{E_FAIL} Ungültiger Kanal",
                    "Nur normale Textkanäle möglich",
                ),
                ephemeral=True,
            )
            return

        perms = target.permissions_for(target.guild.me)
        if not (perms.send_messages and perms.view_channel):
            await interaction.response.send_message(
                view=ErrorView(
                    f"{E_FAIL} Fehlende Rechte",
                    f"Ich darf in {target.mention} nicht schreiben\n"
                    "Benötigt: Kanal ansehen + Nachrichten senden",
                ),
                ephemeral=True,
            )
            return

        await interaction.response.defer(ephemeral=True, thinking=True)

        try:
            await target.send(
                view=PanelView()
            )
        except discord.HTTPException as exc:
            log.error("Panel konnte nicht gesendet werden: %s", exc)
            await interaction.followup.send(
                view=ErrorView(
                    f"{E_FAIL} Panel fehlgeschlagen",
                    f"Discord meldete `{exc.status}` - Rechte prüfen",
                ),
                ephemeral=True,
            )
            return

        await interaction.followup.send(
            view=NoticeView(
                f"{E_OK} Panel gesendet",
                f"{target.mention}",
                colour=COLOR_SUCCESS,
                footer="Die Buttons funktionieren dauerhaft.",
            ),
            ephemeral=True,
        )
        await self._log(
            "Panel gesendet",
            [
                f"**Von:** {interaction.user.mention} (`{interaction.user.id}`)",
                f"**Kanal:** {target.mention}",
            ],
        )

    @app_commands.command(
        name="verify",
        description="Löse deinen Verifizierungscode direkt hier in Discord ein.",
    )
    @app_commands.describe(
        code="Dein Code aus der DM, z. B. MC-583921",
        minecraft_name="Dein Minecraft-Benutzername",
    )
    async def verify(
        self,
        interaction: discord.Interaction,
        code: str | None = None,
        minecraft_name: str | None = None,
    ) -> None:
        existing = await self.service.get_link(interaction.user.id)
        if existing is not None:
            await interaction.response.send_message(
                view=AlreadyVerifiedView(existing),
                ephemeral=True,
            )
            return

        if not code or not minecraft_name:
            await interaction.response.send_modal(
                RedeemModal(self.service, prefill_code=code or "")
            )
            return

        await interaction.response.send_message(
            view=LoadingView("Prüfe deinen Code und Minecraft-Account ..."),
            ephemeral=True,
        )
        result = await self.service.redeem(
            raw_code=code, minecraft_username=minecraft_name
        )

        if result.ok and result.user:
            await interaction.edit_original_response(
                view=SuccessView(result.user)
            )
            await self._log(
                f"{E_OK} Verifizierung erfolgreich",
                [
                    f"**Discord:** {interaction.user.mention} "
                    f"(`{interaction.user.id}`)",
                    f"**Minecraft:** `{result.user.minecraft_username}`",
                    f"**UUID:** `{result.user.minecraft_uuid}`",
                    "**Weg:** Slash-Command",
                ],
                colour=COLOR_SUCCESS,
                thumbnail=result.user.head_url,
            )
            return


        title, body = result.error_texts
        await interaction.edit_original_response(
            view=ErrorView(title, body)
        )

    @app_commands.command(
        name="status", description="Zeigt deinen eigenen Verifizierungsstatus."
    )
    async def status(self, interaction: discord.Interaction) -> None:
        link = await self.service.get_link(interaction.user.id)
        await interaction.response.send_message(
            view=StatusView(link, interaction.user), ephemeral=True
        )

    async def _log(
        self,
        title: str,
        lines: list[str],
        colour: discord.Colour | None = None,
        thumbnail: str | None = None,
    ) -> None:
        channel_id = self.config.log_channel_id
        if not channel_id:
            return
        channel = self.bot.get_channel(channel_id)
        if not isinstance(channel, discord.TextChannel):
            return
        try:
            await channel.send(
                view=LogView(
                    title,
                    lines,
                    colour=colour or discord.Colour(0x5D6570),
                    thumbnail=thumbnail,
                )
            )
        except discord.HTTPException as exc:
            log.warning("Log-Nachricht fehlgeschlagen: %s", exc)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(VerificationCog(bot))
