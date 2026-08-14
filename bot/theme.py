from __future__ import annotations

import logging
import re

import discord

log = logging.getLogger(__name__)

COLOR_BRAND = discord.Colour(0x5865F2)
COLOR_SUCCESS = discord.Colour(0x3BA55D)
COLOR_WARNING = discord.Colour(0xFAA61A)
COLOR_ERROR = discord.Colour(0xED4245)
COLOR_INFO = discord.Colour(0x5D6570)

E_GAME = "<:2470:1537583781672910878>"
E_OK = "<:2465:1537583786387050527>"
E_FAIL = "<:2469:1537583779743539211>"
E_WARN = "<:2481:1537585139205541988>"
E_ID = "<a:2477:1537585143865147455>"

E_LOCK = "<:2479:1537585140539072653>"
E_TIMER = "<a:2473:1537585148114112552>"
E_MAIL = "<:2490:1537588752921264129>"

E_LIST = "<:2491:1537588755198771403>"
E_TRASH = "<:2482:1537587622065606746>"
E_STATS = "\N{BAR CHART}"
E_USERS = "<:2483:1537587619351896094>"
E_FILES = "<:2484:1537587617917444257>"
E_ROLE = "<:2488:1537588758965260358>"

E_LOADING = "<a:2466:1537583787951661158>"
E_CONFETTI = "<a:2468:1537583783161888888>"

E_PREV = "<:2471:1537585151268233437>"
E_NEXT = "<:2472:1537585149418545164>"

CUSTOM_EMOJI_RE = re.compile(r"^<(a)?:([A-Za-z0-9_]{2,32}):(\d{15,22})>$")


def is_custom(emoji: str) -> bool:
    return bool(CUSTOM_EMOJI_RE.match(emoji))


def as_partial(emoji: str) -> discord.PartialEmoji | str:
    if is_custom(emoji):
        try:
            return discord.PartialEmoji.from_str(emoji)
        except (ValueError, TypeError):
            log.warning("Emoji '%s' konnte nicht gelesen werden.", emoji)
    return emoji


def validate_emojis() -> list[str]:
    problems = []
    for name, value in sorted(globals().items()):
        if not name.startswith("E_") or not isinstance(value, str):
            continue
        if value.startswith("<") and not CUSTOM_EMOJI_RE.match(value):
            problems.append(
                f"{name} = {value!r} ist kein gültiges Custom-Emoji. "
                f"Erwartet wird <:name:id> oder <a:name:id>."
            )
    return problems


def emoji_report() -> str:
    total = custom = animated = 0
    for name, value in globals().items():
        if not name.startswith("E_") or not isinstance(value, str):
            continue
        total += 1
        match = CUSTOM_EMOJI_RE.match(value)
        if match:
            custom += 1
            if match.group(1):
                animated += 1
    return f"{total} Emojis konfiguriert ({custom} eigene, davon {animated} animiert)"


def separator(large: bool = False, divider: bool = True) -> discord.ui.Separator:
    return discord.ui.Separator(
        visible=divider,
        spacing=(
            discord.SeparatorSpacing.large if large else discord.SeparatorSpacing.small
        ),
    )


def text(content: str) -> discord.ui.TextDisplay:
    return discord.ui.TextDisplay(content)


def quote(*lines: str) -> discord.ui.TextDisplay:
    body = "\n".join(f"> {line}" if line else ">" for line in lines)
    return discord.ui.TextDisplay(body)


def subtext(content: str) -> discord.ui.TextDisplay:
    return discord.ui.TextDisplay(f"-# {content}")
