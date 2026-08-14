from __future__ import annotations

import asyncio
import os
import sys
from datetime import timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import discord

from bot.services.codes import (
    CodeError,
    CodeService,
    is_valid_format,
    mask_code,
    normalise_code,
)
from bot.storage.store import (
    Store,
    UUIDAlreadyLinked,
    VerificationCode,
    iso,
    utcnow,
)
from bot.ui.views import (
    AlreadyVerifiedView,
    CodeDMView,
    DMFailedView,
    ErrorView,
    LogView,
    NoticeView,
    PanelView,
    StatusView,
    SuccessView,
    VerifiedListView,
)

PASSED = 0
FAILED = 0

DB = {
    "host": os.getenv("DB_HOST", "127.0.0.1"),
    "port": int(os.getenv("DB_PORT", "3306")),
    "user": os.getenv("DB_USER", "mcbot"),
    "password": os.getenv("DB_PASSWORD", ""),
    "database": os.getenv("DB_NAME", "mcverify_test"),
}


async def fresh_store() -> Store:
    store = Store(**DB)
    await store.load()
    await store._execute("DELETE FROM users")
    await store._execute("DELETE FROM verification_codes")
    await store._execute("DELETE FROM rate_limits")
    return store


def check(label: str, condition: bool) -> None:
    global PASSED, FAILED
    if condition:
        PASSED += 1
        print(f"  \033[32mOK\033[0m   {label}")
    else:
        FAILED += 1
        print(f"  \033[31mFAIL\033[0m {label}")


class FakeUser:
    def __init__(self, uid: int = 42) -> None:
        self.id = uid
        self.name = "TestUser"
        self.mention = f"<@{uid}>"
        self.display_avatar = type(
            "A", (), {"url": "https://cdn.discordapp.com/embed/avatars/0.png"}
        )()

    def __str__(self) -> str:
        return self.name


async def test_store() -> None:
    print("\n[1] Datenbank")
    store = await fresh_store()
    try:
        check("Verbindung steht", store._pool is not None)
        check("Leerer Start", await store.count_users() == 0)

        user = await store.link(111, "069a79f4-44e9-4726-a5be-fca90e38aaf5", "Notch")
        check("Verknüpfung angelegt", user.minecraft_username == "Notch")
        check("verified=True", user.verified is True)

        found = await store.get_user(111)
        check("Lesen per Discord-ID", found is not None and found.discord_id == "111")

        by_uuid = await store.get_user_by_uuid("069A79F4-44E9-4726-A5BE-FCA90E38AAF5")
        check("Lesen per UUID (case-insensitive)", by_uuid is not None)

        duplicate_blocked = False
        try:
            await store.link(222, "069a79f4-44e9-4726-a5be-fca90e38aaf5", "Notch")
        except UUIDAlreadyLinked:
            duplicate_blocked = True
        check("Doppelte UUID wird abgelehnt", duplicate_blocked)

        store2 = Store(**DB)
        await store2.load()
        check("Daten überleben Neustart", await store2.count_users() == 1)

        removed = await store2.unlink(111)
        check("Reset entfernt Verknüpfung", removed is not None)
        check("Danach leer", await store2.count_users() == 0)

        await store2.link(222, "069a79f4-44e9-4726-a5be-fca90e38aaf5", "Notch")
        check("UUID nach Reset wieder verwendbar", await store2.count_users() == 1)
        await store2.close()
    finally:
        await store.close()


async def test_codes() -> None:
    print("\n[2] Verifizierungscodes")
    store = await fresh_store()
    try:
        codes = CodeService(store, ttl_minutes=10)

        entry = await codes.create_for(999)
        check("Format MC-######", is_valid_format(entry.code))
        check("Länge 9", len(entry.code) == 9)
        check("Maskierung im Log", mask_code(entry.code).endswith("****"))
        check(
            "Normalisierung tolerant",
            normalise_code(" mc 583921 ") == "MC-583921"
            and normalise_code("583921") == "MC-583921",
        )

        generated = {(await codes.create_for(1000 + i)).code for i in range(200)}
        check("200 Codes eindeutig", len(generated) == 200)

        fresh = await codes.create_for(999)
        used, err = await codes.redeem(fresh.code)
        check("Einlösen funktioniert", used is not None and err is None)

        again, err2 = await codes.redeem(fresh.code)
        check("Zweite Verwendung blockiert", again is None and err2 is CodeError.USED)

        _, err3 = await codes.redeem("MC-000000")
        check("Unbekannter Code -> INVALID", err3 is CodeError.INVALID)

        _, err4 = await codes.redeem("HALLO")
        check("Müll -> INVALID", err4 is CodeError.INVALID)

        past = utcnow() - timedelta(minutes=1)
        expired = VerificationCode(
            code="MC-111111",
            discord_id="999",
            created_at=iso(past - timedelta(minutes=10)),
            expires_at=iso(past),
        )
        await store.put_code(expired)
        _, err5 = await codes.redeem("MC-111111")
        check("Abgelaufener Code -> EXPIRED", err5 is CodeError.EXPIRED)

        a = await codes.create_for(777)
        b = await codes.create_for(777)
        _, err6 = await codes.redeem(a.code)
        check("Alter Code wird entwertet", err6 is CodeError.INVALID)
        ok_b, err7 = await codes.redeem(b.code)
        check("Neuester Code gilt", ok_b is not None and err7 is None)

        removed = await codes.purge()
        check("Purge läuft durch", removed >= 0)

        allowed_count = 0
        for _ in range(7):
            allowed, _retry = await store.hit_rate_limit(555, limit=5)
            allowed_count += int(allowed)
        check("Rate-Limit greift bei 5", allowed_count == 5)
    finally:
        await store.close()


def test_views() -> None:
    print("\n[3] Components-V2-Views")

    from bot.storage.store import VerifiedUser

    user = VerifiedUser(
        discord_id="123456789012345678",
        minecraft_uuid="069a79f4-44e9-4726-a5be-fca90e38aaf5",
        minecraft_username="Notch",
        verified=True,
        verified_at=iso(utcnow()),
        skin_url="https://mc-heads.net/skin/069a79f4-44e9-4726-a5be-fca90e38aaf5",
    )
    code = VerificationCode(
        code="MC-583921",
        discord_id="123456789012345678",
        created_at=iso(utcnow()),
        expires_at=iso(utcnow() + timedelta(minutes=10)),
    )
    fake = FakeUser()

    cases: list[tuple[str, discord.ui.LayoutView]] = [
        ("PanelView", PanelView()),
        ("CodeDMView", CodeDMView(code, 10)),
        ("SuccessView", SuccessView(user)),
        ("AlreadyVerifiedView", AlreadyVerifiedView(user)),
        ("DMFailedView", DMFailedView()),
        ("ErrorView", ErrorView("Fehler", "Text")),
        ("NoticeView", NoticeView("Info", "Text", footer="Fuß")),
        ("StatusView (verifiziert)", StatusView(user, fake)),
        ("StatusView (nicht verifiziert)", StatusView(None, fake)),
        ("VerifiedListView (leer)", VerifiedListView([], owner_id=1)),
        ("VerifiedListView (1 Eintrag)", VerifiedListView([user], owner_id=1)),
        ("VerifiedListView (25 -> Pagination)",
         VerifiedListView([user] * 25, owner_id=1)),
        ("LogView", LogView("Titel", ["Zeile 1", "Zeile 2"],
                            thumbnail=user.head_url)),
    ]

    for label, view in cases:
        try:
            payload = view.to_components()
            has_container = any(c.get("type") == 17 for c in payload)
            check(f"{label} -> gültiges Payload", bool(payload) and has_container)
        except Exception as exc:
            check(f"{label} -> {type(exc).__name__}: {exc}", False)

    panel_payload = PanelView().to_components()
    check("Panel benutzt Container (type 17)", panel_payload[0]["type"] == 17)

    types_found: set[int] = set()

    def walk(items):
        for item in items:
            types_found.add(item.get("type"))
            walk(item.get("components", []) or [])

    walk(panel_payload)
    check("TextDisplay (10) vorhanden", 10 in types_found)
    check("ActionRow (1) vorhanden", 1 in types_found)
    check("Separator (14) vorhanden", 14 in types_found)

    success_types: set[int] = set()

    def walk2(items):
        for item in items:
            success_types.add(item.get("type"))
            if item.get("accessory"):
                success_types.add(item["accessory"].get("type"))
            walk2(item.get("components", []) or [])

    walk2(SuccessView(user).to_components())
    check("Section (9) in SuccessView", 9 in success_types)
    check("Thumbnail (11) in SuccessView", 11 in success_types)

    check("PanelView ist persistent", PanelView().timeout is None)


def test_imports() -> None:
    print("\n[4] Imports")
    modules = [
        "bot.config",
        "bot.client",
        "bot.theme",
        "bot.logging_setup",
        "bot.storage.store",
        "bot.services.codes",
        "bot.services.mojang",
        "bot.services.verification",
        "bot.ui.views",
        "bot.ui.modals",
        "bot.cogs.verification",
        "bot.cogs.admin",
    ]
    import importlib

    for name in modules:
        try:
            importlib.import_module(name)
            check(name, True)
        except Exception as exc:
            check(f"{name} -> {type(exc).__name__}: {exc}", False)


def test_emojis() -> None:
    print("\n[6] Emojis")

    from bot import theme
    from bot.theme import as_partial, emoji_report, validate_emojis

    problems = validate_emojis()
    check(f"Alle Emoji-Definitionen gültig ({emoji_report()})", not problems)
    for problem in problems:
        print(f"       {problem}")

    names = [n for n in dir(theme) if n.startswith("E_")]
    check(f"{len(names)} Emoji-Konstanten gefunden", len(names) >= 18)
    check(
        "Keine leeren Emojis",
        all(isinstance(getattr(theme, n), str) and getattr(theme, n)
            for n in names),
    )

    custom = [n for n in names if theme.is_custom(getattr(theme, n))]
    ok_parse = True
    animated = 0
    for name in custom:
        parsed = as_partial(getattr(theme, name))
        if not isinstance(parsed, discord.PartialEmoji) or parsed.id is None:
            ok_parse = False
            print(f"       {name} ließ sich nicht umwandeln")
        elif parsed.animated:
            animated += 1
    check(f"{len(custom)} Custom-Emojis -> PartialEmoji", ok_parse)
    check(f"{animated} animierte Emojis erkannt", animated >= 1)

    for name in custom:
        value = getattr(theme, name)
        parsed = as_partial(value)
        if isinstance(parsed, discord.PartialEmoji):
            expected = value.startswith("<a:")
            if parsed.animated != expected:
                check(f"{name}: animated-Flag stimmt nicht", False)

    payload = PanelView().to_components()
    buttons: list[dict] = []

    def collect(items):
        for item in items:
            if item.get("type") == 2:
                buttons.append(item)
            collect(item.get("components", []) or [])
            if item.get("accessory"):
                collect([item["accessory"]])

    collect(payload)
    check(f"Panel hat {len(buttons)} Buttons", len(buttons) == 2)

    with_emoji = [b for b in buttons if b.get("emoji")]
    check("Alle Panel-Buttons haben ein Emoji", len(with_emoji) == len(buttons))
    check(
        "Button-Emojis sind Objekte mit ID (kein roher Text)",
        all(b["emoji"].get("id") for b in with_emoji),
    )
    check(
        "Kein Button-Label enthält rohen Emoji-Text",
        not any("<:" in (b.get("label") or "") for b in buttons),
    )

    from bot.storage.store import VerifiedUser

    demo = VerifiedUser(
        discord_id="1", minecraft_uuid="069a79f4-44e9-4726-a5be-fca90e38aaf5",
        minecraft_username="Notch", verified=True, verified_at=iso(utcnow()),
    )
    success_text = str(SuccessView(demo).to_components())
    check("Konfetti-Emoji in der Erfolgs-DM", theme.E_CONFETTI in success_text)

    from bot.ui.views import LoadingView

    loading_text = str(LoadingView("Test").to_components())
    check("Lade-Emoji in der LoadingView", theme.E_LOADING in loading_text)

    list_payload = str(VerifiedListView([demo] * 25, owner_id=1).to_components())
    check("Blätter-Buttons nutzen E_PREV/E_NEXT",
          str(as_partial(theme.E_PREV).id) in list_payload
          and str(as_partial(theme.E_NEXT).id) in list_payload)


def test_logging_filter() -> None:
    print("\n[5] Secret-Filter im Logging")
    import logging

    from bot.logging_setup import SecretFilter

    f = SecretFilter(["SUPER_GEHEIMER_TOKEN_WERT"])
    record = logging.LogRecord(
        "t", logging.INFO, "f", 1,
        "Token=SUPER_GEHEIMER_TOKEN_WERT Code=MC-583921", None, None,
    )
    f.filter(record)
    msg = record.getMessage()
    check("Token wird entfernt", "SUPER_GEHEIMER_TOKEN_WERT" not in msg)
    check("Code wird maskiert", "MC-583921" not in msg and "MC-58" in msg)


async def main() -> None:
    print("=" * 62)
    print("  SMOKE-TESTS - Discord Minecraft Verification Bot")
    print("=" * 62)

    test_imports()
    await test_store()
    await test_codes()
    test_views()
    test_emojis()
    test_logging_filter()

    print("\n" + "=" * 62)
    print(f"  Ergebnis: {PASSED} bestanden, {FAILED} fehlgeschlagen")
    print("=" * 62)
    sys.exit(1 if FAILED else 0)


if __name__ == "__main__":
    asyncio.run(main())
