from __future__ import annotations

import logging

import discord

from bot.services.verification import LinkError, VerificationService
from bot.theme import E_FAIL, E_WARN
from bot.ui.views import (
    CID_REDEEM_MODAL,
    AlreadyVerifiedView,
    ErrorView,
    LoadingView,
    SuccessView,
)

log = logging.getLogger(__name__)


class RedeemModal(discord.ui.Modal):
    def __init__(self, service: VerificationService, prefill_code: str = "") -> None:
        super().__init__(title="Minecraft-Verifizierung", custom_id=CID_REDEEM_MODAL)
        self.service = service

        self.code_input = discord.ui.TextInput(
            label="Code",
            placeholder="MC-583921",
            default=prefill_code or None,
            min_length=6,
            max_length=16,
            required=True,
        )
        self.name_input = discord.ui.TextInput(
            label="Minecraft-Name",
            placeholder="z. B. Notch",
            min_length=3,
            max_length=16,
            required=True,
        )
        self.add_item(self.code_input)
        self.add_item(self.name_input)

    async def on_submit(self, interaction: discord.Interaction) -> None:
        await interaction.response.send_message(
            view=LoadingView("Prüfe deinen Code und Minecraft-Account ..."),
            ephemeral=True,
        )

        result = await self.service.redeem(
            raw_code=self.code_input.value,
            minecraft_username=self.name_input.value,
        )


        if result.ok and result.user:
            view: discord.ui.LayoutView = SuccessView(result.user)
        elif result.error is LinkError.DISCORD_ALREADY_LINKED and result.user:
            view = AlreadyVerifiedView(result.user)
        else:
            title, body = result.error_texts
            view = ErrorView(
                title,
                body,
            )

        await interaction.edit_original_response(view=view)

    async def on_error(
        self, interaction: discord.Interaction, error: Exception
    ) -> None:
        log.exception("Fehler im RedeemModal: %s", error)
        view = ErrorView(
            f"{E_WARN} Fehler",
            "Bitte erneut versuchen",
        )
        if interaction.response.is_done():
            await interaction.followup.send(view=view, ephemeral=True)
        else:
            await interaction.response.send_message(view=view, ephemeral=True)


class ConfirmResetModal(discord.ui.Modal):
    def __init__(self, expected: str, on_confirm) -> None:
        super().__init__(title="Verifizierung zurücksetzen")
        self.expected = expected.lower()
        self._callback = on_confirm

        self.confirm_input = discord.ui.TextInput(
            label=f"Tippe zur Bestätigung: {expected}",
            placeholder=expected,
            max_length=64,
            required=True,
        )
        self.add_item(self.confirm_input)

    async def on_submit(self, interaction: discord.Interaction) -> None:
        if self.confirm_input.value.strip().lower() != self.expected:
            await interaction.response.send_message(
                view=ErrorView(
                    f"{E_FAIL} Abgebrochen",
                    "Eingabe stimmte nicht überein",
                ),
                ephemeral=True,
            )
            return
        await self._callback(interaction)
