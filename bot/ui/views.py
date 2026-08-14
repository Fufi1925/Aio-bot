from __future__ import annotations

import logging
from datetime import datetime, timezone

import discord

from bot.storage.store import VerificationCode, VerifiedUser, parse_iso
from bot.theme import (
    COLOR_BRAND,
    COLOR_ERROR,
    COLOR_INFO,
    COLOR_SUCCESS,
    COLOR_WARNING,
    E_CONFETTI,
    E_FAIL,
    E_GAME,
    E_ID,
    E_LIST,
    E_LOADING,
    E_LOCK,
    E_NEXT,
    E_OK,
    E_PREV,
    E_TIMER,
    E_WARN,
    as_partial,
    quote,
    separator,
    subtext,
    text,
)

log = logging.getLogger(__name__)

CID_VERIFY_BUTTON = "mcverify:panel:verify"
CID_STATUS_BUTTON = "mcverify:panel:status"
CID_REDEEM_MODAL = "mcverify:modal:redeem"


def ts(dt: datetime | str | None, style: str = "f") -> str:
    if isinstance(dt, str):
        dt = parse_iso(dt)
    if dt is None:
        return "unbekannt"
    return f"<t:{int(dt.replace(tzinfo=dt.tzinfo or timezone.utc).timestamp())}:{style}>"


def account_quote(
    user: VerifiedUser, *, with_date: bool = False
) -> discord.ui.TextDisplay:
    lines = [
        f"{E_GAME} `{user.minecraft_username}`",
        f"{E_ID} `{user.minecraft_uuid}`",
    ]
    if with_date:
        lines.append(f"{E_OK} {ts(user.verified_at, 'D')}")
    return quote(*lines)


def button(
    label: str,
    emoji: str,
    custom_id: str,
    style: discord.ButtonStyle = discord.ButtonStyle.secondary,
) -> discord.ui.Button:
    return discord.ui.Button(
        label=label,
        emoji=as_partial(emoji),
        style=style,
        custom_id=custom_id,
    )


def verify_button() -> discord.ui.Button:
    return button(
        "Verifizieren", E_GAME, CID_VERIFY_BUTTON, discord.ButtonStyle.success
    )


class PanelView(discord.ui.LayoutView):
    def __init__(self) -> None:
        super().__init__(timeout=None)

        container = discord.ui.Container(accent_colour=COLOR_BRAND)
        container.add_item(text(f"## {E_GAME} Minecraft-Verifizierung"))
        container.add_item(
            quote(
                f"{E_LOCK} Button klicken - Code kommt per DM",
                f"{E_GAME} Code einlösen",
                f"{E_OK} Fertig - Account verknüpft",
            )
        )

        container.add_item(
            discord.ui.ActionRow(
                verify_button(),
                button("Status", E_LIST, CID_STATUS_BUTTON),
            )
        )

        container.add_item(separator())
        container.add_item(subtext(f"{E_TIMER} Code: 10 Minuten gültig, einmalig"))
        self.add_item(container)


class CodeDMView(discord.ui.LayoutView):
    def __init__(self, entry: VerificationCode, ttl_minutes: int) -> None:
        super().__init__(timeout=None)

        container = discord.ui.Container(accent_colour=COLOR_BRAND)
        container.add_item(text(f"## {E_LOCK} Dein Verifizierungscode"))
        container.add_item(text(f"```\n{entry.code}\n```"))
        container.add_item(
            quote(
                f"Im Minecraft-Server: `/verify {entry.code}`",
                "Oder im Discord: `/verify`",
            )
        )
        container.add_item(separator())
        container.add_item(
            subtext(
                f"{E_TIMER} Läuft {ts(entry.expires_at, 'R')} ab  ·  "
                f"{E_WARN} niemals weitergeben"
            )
        )
        self.add_item(container)


class SuccessView(discord.ui.LayoutView):
    def __init__(self, user: VerifiedUser) -> None:
        super().__init__(timeout=None)

        container = discord.ui.Container(accent_colour=COLOR_SUCCESS)
        container.add_item(text(f"## {E_CONFETTI} Verifiziert!"))
        container.add_item(
            discord.ui.Section(
                account_quote(user),
                accessory=discord.ui.Thumbnail(
                    user.head_url, description="Minecraft-Skin"
                ),
            )
        )
        container.add_item(separator())
        container.add_item(
            subtext("Dein Minecraft-Account ist jetzt mit Discord verknüpft.")
        )
        self.add_item(container)


class AlreadyVerifiedView(discord.ui.LayoutView):
    def __init__(self, user: VerifiedUser) -> None:
        super().__init__(timeout=None)

        container = discord.ui.Container(accent_colour=COLOR_SUCCESS)
        container.add_item(text(f"## {E_OK} Bereits verifiziert"))
        container.add_item(
            discord.ui.Section(
                account_quote(user, with_date=True),
                accessory=discord.ui.Thumbnail(
                    user.head_url, description="Minecraft-Skin"
                ),
            )
        )

        self.add_item(container)


class ErrorView(discord.ui.LayoutView):
    def __init__(
        self,
        title: str,
        body: str = "",
        *,
        colour: discord.Colour = COLOR_ERROR,
        footer: str | None = None,
    ) -> None:
        super().__init__(timeout=None)

        container = discord.ui.Container(accent_colour=colour)
        container.add_item(text(f"## {title}"))
        if body:
            container.add_item(quote(*body.split("\n")))
        if footer:
            container.add_item(subtext(footer))
        self.add_item(container)


class NoticeView(discord.ui.LayoutView):
    def __init__(
        self,
        title: str,
        body: str = "",
        *,
        colour: discord.Colour = COLOR_INFO,
        footer: str | None = None,
        as_quote: bool = True,
    ) -> None:
        super().__init__(timeout=None)

        container = discord.ui.Container(accent_colour=colour)
        container.add_item(text(f"## {title}"))
        if body:
            container.add_item(
                quote(*body.split("\n")) if as_quote else text(body)
            )
        if footer:
            container.add_item(subtext(footer))
        self.add_item(container)


class LoadingView(discord.ui.LayoutView):
    def __init__(self, message: str = "Einen Moment ...") -> None:
        super().__init__(timeout=None)
        container = discord.ui.Container(accent_colour=COLOR_BRAND)
        container.add_item(text(f"{E_LOADING} {message}"))
        self.add_item(container)


class DMFailedView(discord.ui.LayoutView):
    def __init__(self) -> None:
        super().__init__(timeout=None)

        container = discord.ui.Container(accent_colour=COLOR_WARNING)
        container.add_item(text(f"## {E_WARN} Keine DM möglich"))
        container.add_item(text("Aktiviere Direktnachrichten:"))
        container.add_item(
            quote(
                "Rechtsklick auf den Server",
                "Privatsphäre-Einstellungen",
                "Direktnachrichten aktivieren",
            )
        )
        container.add_item(separator())
        container.add_item(subtext("Danach erneut auf den Button klicken."))
        self.add_item(container)


class StatusView(discord.ui.LayoutView):
    def __init__(self, user: VerifiedUser | None, member: discord.abc.User) -> None:
        super().__init__(timeout=None)

        if user is None:
            container = discord.ui.Container(accent_colour=COLOR_WARNING)
            container.add_item(text(f"## {E_WARN} Nicht verifiziert"))
            container.add_item(quote("Noch kein Minecraft-Account verknüpft"))
            container.add_item(discord.ui.ActionRow(verify_button()))
            self.add_item(container)
            return

        container = discord.ui.Container(accent_colour=COLOR_SUCCESS)
        container.add_item(text(f"## {E_LIST} Dein Status"))
        container.add_item(
            discord.ui.Section(
                quote(
                    f"{E_GAME} `{user.minecraft_username}`",
                    f"{E_ID} `{user.minecraft_uuid}`",
                    f"{E_OK} Verifiziert {ts(user.verified_at, 'R')}",
                ),
                accessory=discord.ui.Thumbnail(
                    user.body_url, description="Minecraft-Skin"
                ),
            )
        )
        self.add_item(container)


class VerifiedListView(discord.ui.LayoutView):
    PAGE_SIZE = 10

    def __init__(
        self,
        users: list[VerifiedUser],
        page: int = 0,
        *,
        owner_id: int | None = None,
        query: str | None = None,
    ) -> None:
        super().__init__(timeout=300)
        self.users = users
        self.page = page
        self.owner_id = owner_id
        self.query = query
        self._build()

    def _build(self) -> None:
        self.clear_items()

        total = len(self.users)
        pages = max(1, (total + self.PAGE_SIZE - 1) // self.PAGE_SIZE)
        self.page = max(0, min(self.page, pages - 1))
        start = self.page * self.PAGE_SIZE
        chunk = self.users[start:start + self.PAGE_SIZE]

        container = discord.ui.Container(accent_colour=COLOR_INFO)

        if total == 0:
            container.add_item(text(f"## {E_LIST} Verifizierte Accounts"))
            container.add_item(
                quote(
                    "Keine Treffer" if self.query else "Noch niemand verifiziert"
                )
            )
            self.add_item(container)
            return

        header = f"## {E_LIST} Verifiziert  ·  {total}"
        if pages > 1:
            header += f"  ·  Seite {self.page + 1}/{pages}"
        container.add_item(text(header))
        if self.query:
            container.add_item(subtext(f"Suche: `{self.query}`"))

        lines: list[str] = []
        for index, user in enumerate(chunk, start=start + 1):
            lines.append(
                f"**{index}.** <@{user.discord_id}> · "
                f"{E_GAME} `{user.minecraft_username}`"
            )
            lines.append(f"\u2003`{user.minecraft_uuid}`")
        container.add_item(quote(*lines))

        if pages > 1:
            container.add_item(
                discord.ui.ActionRow(
                    _PageButton("Zurück", -1, emoji=E_PREV,
                                disabled=self.page == 0),
                    _PageButton("Weiter", +1, emoji=E_NEXT,
                                disabled=self.page >= pages - 1),
                )
            )

        container.add_item(separator())
        container.add_item(subtext("Aufheben mit `/reset user:<@User>`"))
        self.add_item(container)

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if self.owner_id is None or interaction.user.id == self.owner_id:
            return True
        await interaction.response.send_message(
            view=ErrorView(
                f"{E_FAIL} Nicht deine Liste", "Nutze selbst `/list`."
            ),
            ephemeral=True,
        )
        return False


class _PageButton(discord.ui.Button):
    def __init__(
        self,
        label: str,
        delta: int,
        *,
        emoji: str | None = None,
        disabled: bool = False,
    ) -> None:
        super().__init__(
            label=label,
            emoji=as_partial(emoji) if emoji else None,
            style=discord.ButtonStyle.secondary,
            disabled=disabled,
        )
        self.delta = delta

    async def callback(self, interaction: discord.Interaction) -> None:
        view: VerifiedListView = self.view
        view.page += self.delta
        view._build()
        await interaction.response.edit_message(view=view)


class LogView(discord.ui.LayoutView):
    def __init__(
        self,
        title: str,
        lines: list[str],
        *,
        colour: discord.Colour = COLOR_INFO,
        thumbnail: str | None = None,
    ) -> None:
        super().__init__(timeout=None)

        container = discord.ui.Container(accent_colour=colour)
        container.add_item(text(f"### {title}"))

        body = quote(*lines)
        if thumbnail:
            container.add_item(
                discord.ui.Section(
                    body, accessory=discord.ui.Thumbnail(thumbnail)
                )
            )
        else:
            container.add_item(body)

        container.add_item(subtext(ts(datetime.now(timezone.utc), "f")))
        self.add_item(container)
