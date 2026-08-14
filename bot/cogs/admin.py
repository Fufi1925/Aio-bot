from __future__ import annotations

import logging

import discord
from discord import app_commands
from discord.ext import commands

from bot.services.mojang import dash_uuid, is_valid_uuid
from bot.theme import (
    COLOR_INFO,
    COLOR_SUCCESS,
    COLOR_WARNING,
    E_FAIL,
    E_FILES,
    E_GAME,
    E_ID,
    E_LIST,
    E_LOCK,
    E_OK,
    E_ROLE,
    E_STATS,
    E_TRASH,
    E_USERS,
    E_WARN,
)
from bot.ui.views import (
    ErrorView,
    LogView,
    NoticeView,
    StatusView,
    VerifiedListView,
)

log = logging.getLogger(__name__)


class AdminCog(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        self.config = bot.config
        self.store = bot.store
        self.service = bot.verification

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if self.config.is_admin(interaction.user.id):
            return True

        log.warning(
            "Zugriff verweigert: %s (%s) versuchte '%s'.",
            interaction.user, interaction.user.id,
            getattr(interaction.command, "name", "?"),
        )
        await interaction.response.send_message(
            view=ErrorView(
                f"{E_FAIL} Keine Berechtigung",
                "Nur für hinterlegte Admin-IDs",
                footer="Eintragen in bot/config.py oder .env",
            ),
            ephemeral=True,
        )
        return False

    @app_commands.command(
        name="reset",
        description="Hebt die Minecraft-Verknüpfung eines Discord-Users auf.",
    )
    @app_commands.describe(
        user="Der Discord-User, dessen Verknüpfung entfernt werden soll",
        grund="Optionaler Grund für das Log",
        benachrichtigen="Den User per DM informieren (Standard: ja)",
    )
    async def reset(
        self,
        interaction: discord.Interaction,
        user: discord.User,
        grund: str | None = None,
        benachrichtigen: bool = True,
    ) -> None:
        await interaction.response.defer(ephemeral=True, thinking=True)

        link = await self.service.get_link(user.id)
        if link is None:
            await interaction.followup.send(
                view=NoticeView(
                    f"{E_WARN} Nichts zu tun",
                    f"{user.mention} ist nicht verifiziert",
                    colour=COLOR_WARNING,
                ),
                ephemeral=True,
            )
            return

        removed = await self.service.unlink(user.id)
        if removed is None:
            await interaction.followup.send(
                view=ErrorView(
                    f"{E_FAIL} Fehlgeschlagen",
                    "Bitte Bot-Logs prüfen",
                ),
                ephemeral=True,
            )
            return


        await interaction.followup.send(
            view=NoticeView(
                f"{E_TRASH} Zurückgesetzt",
                f"{user.mention} · `{user.id}`\n"
                f"{E_GAME} `{removed.minecraft_username}`\n"
                f"{E_ID} `{removed.minecraft_uuid}`"
                + (f"\n{E_LIST} {grund}" if grund else ""),
                colour=COLOR_SUCCESS,
                footer=(
                    "Kann sich neu verifizieren · Rolle entfernt"
                    if self.config.verified_role_id
                    else "Kann sich neu verifizieren"
                ),
            ),
            ephemeral=True,
        )


        if benachrichtigen:
            try:
                await user.send(
                    view=NoticeView(
                        f"{E_WARN} Verifizierung zurückgesetzt",
                        f"{E_GAME} `{removed.minecraft_username}` wurde "
                        "vom Team getrennt"
                        + (f"\n{E_LIST} {grund}" if grund else ""),
                        colour=COLOR_WARNING,
                        footer="Du kannst dich jederzeit neu verifizieren.",
                    )
                )
            except discord.HTTPException:
                log.info("Reset-DM an %s nicht zustellbar.", user.id)

        await self._log(
            f"{E_TRASH} Verifizierung zurückgesetzt",
            [
                f"**Admin:** {interaction.user.mention} (`{interaction.user.id}`)",
                f"**Betroffen:** {user.mention} (`{user.id}`)",
                f"**Minecraft:** `{removed.minecraft_username}`",
                f"**UUID:** `{removed.minecraft_uuid}`",
                f"**Grund:** {grund or '_kein Grund angegeben_'}",
            ],
            colour=COLOR_WARNING,
            thumbnail=removed.head_url,
        )

    @app_commands.command(
        name="list",
        description="Zeigt alle verifizierten User (Discord <-> Minecraft).",
    )
    @app_commands.describe(
        suche="Optional filtern nach Minecraft-Name, UUID oder Discord-ID",
        oeffentlich="Antwort für alle sichtbar posten (Standard: nur für dich)",
    )
    async def list_verified(
        self,
        interaction: discord.Interaction,
        suche: str | None = None,
        oeffentlich: bool = False,
    ) -> None:
        await interaction.response.defer(ephemeral=not oeffentlich, thinking=True)

        users = await self.store.all_users()

        if suche:
            needle = suche.strip().lower().lstrip("<@!").rstrip(">")
            users = [
                u
                for u in users
                if needle in u.minecraft_username.lower()
                or needle in u.minecraft_uuid.lower()
                or needle in u.discord_id
            ]

        view = VerifiedListView(
            users, page=0, owner_id=interaction.user.id, query=suche
        )
        await interaction.followup.send(view=view, ephemeral=not oeffentlich)

    @app_commands.command(
        name="lookup",
        description="Schlägt eine Verknüpfung nach (Discord-User, MC-Name oder UUID).",
    )
    @app_commands.describe(
        user="Discord-User",
        minecraft="Minecraft-Name oder UUID",
    )
    async def lookup(
        self,
        interaction: discord.Interaction,
        user: discord.User | None = None,
        minecraft: str | None = None,
    ) -> None:
        if user is None and not minecraft:
            await interaction.response.send_message(
                view=ErrorView(
                    f"{E_FAIL} Keine Angabe",
                    "Gib `user` oder `minecraft` an",
                ),
                ephemeral=True,
            )
            return

        await interaction.response.defer(ephemeral=True, thinking=True)

        link = None
        target: discord.abc.User | None = user

        if user is not None:
            link = await self.store.get_user(user.id)
        elif minecraft:
            value = minecraft.strip()
            if is_valid_uuid(value):
                link = await self.store.get_user_by_uuid(dash_uuid(value))
            else:
                for candidate in await self.store.all_users():
                    if candidate.minecraft_username.lower() == value.lower():
                        link = candidate
                        break
            if link:
                try:
                    target = self.bot.get_user(
                        int(link.discord_id)
                    ) or await self.bot.fetch_user(int(link.discord_id))
                except (discord.HTTPException, ValueError):
                    target = None

        if link is None:
            await interaction.followup.send(
                view=NoticeView(
                    f"{E_WARN} Kein Treffer",
                    "Keine Verknüpfung gefunden",
                    colour=COLOR_WARNING,
                ),
                ephemeral=True,
            )
            return

        await interaction.followup.send(
            view=StatusView(link, target or interaction.user), ephemeral=True
        )

    @app_commands.command(
        name="stats", description="Zeigt Kennzahlen des Verifizierungssystems."
    )
    async def stats(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer(ephemeral=True, thinking=True)
        data = await self.store.stats()

        guild = interaction.guild
        members = guild.member_count if guild else 0
        quote = f"{(data['users'] / members * 100):.1f} %" if members else "-"

        role = (
            guild.get_role(self.config.verified_role_id)
            if guild and self.config.verified_role_id
            else None
        )

        await interaction.followup.send(
            view=NoticeView(
                f"{E_LIST} Statistik",
                f"{E_OK} Verifiziert · `{data['users']}`\n"
                f"{E_USERS} Mitglieder · `{members}`\n"
                f"{E_STATS} Quote · `{quote}`\n"
                f"{E_LOCK} Offene Codes · `{data['codes_active']}`\n"
                f"{E_FILES} Codes gesamt · `{data['codes_total']}`\n"
                f"{E_ROLE} Rolle · "
                + (role.mention if role else "`keine`")
                + "\n"
                f"{E_ID} Admins · `{len(self.config.admin_user_ids)}`",
                colour=COLOR_INFO,
            ),
            ephemeral=True,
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
                    title, lines, colour=colour or COLOR_INFO, thumbnail=thumbnail
                )
            )
        except discord.HTTPException as exc:
            log.warning("Log-Nachricht fehlgeschlagen: %s", exc)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(AdminCog(bot))
