#!/usr/bin/env python3
from __future__ import annotations

import asyncio
import html
import sys
from datetime import timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from bot.storage.store import (
    VerificationCode,
    VerifiedUser,
    iso,
    utcnow,
)
from bot.ui.views import (
    AlreadyVerifiedView,
    CodeDMView,
    DMFailedView,
    ErrorView,
    LogView,
    LoadingView,
    NoticeView,
    PanelView,
    StatusView,
    SuccessView,
    VerifiedListView,
)


class FakeUser:
    id = 123456789012345678
    name = "TestUser"
    mention = "@TestUser"
    display_avatar = type(
        "A", (), {"url": "https://cdn.discordapp.com/embed/avatars/0.png"}
    )()

    def __str__(self) -> str:
        return self.name


def md(source: str) -> str:
    import re

    out = html.escape(source)
    out = re.sub(
        r"&lt;(a)?:([A-Za-z0-9_]+):(\d+)&gt;",
        lambda m: f'<span class="ce{" anim" if m.group(1) else ""}" '
                  f'title=":{m.group(2)}:">{"GIF" if m.group(1) else "IMG"}</span>',
        out,
    )
    out = re.sub(r"```\n?(.*?)\n?```", r"<pre>\1</pre>", out, flags=re.S)
    out = re.sub(r"^### (.+)$", r'<div class="h3">\1</div>', out, flags=re.M)
    out = re.sub(r"^## (.+)$", r'<div class="h2">\1</div>', out, flags=re.M)
    out = re.sub(r"^# (.+)$", r'<div class="h1">\1</div>', out, flags=re.M)
    out = re.sub(r"^-# (.+)$", r'<div class="small">\1</div>', out, flags=re.M)
    out = re.sub(r"^&gt;&gt;&gt; (.+)$", r'<div class="quote">\1</div>',
                 out, flags=re.M | re.S)
    lines_out = []
    buf = []
    for ln in out.split("\n"):
        if ln.startswith("&gt;"):
            buf.append(ln[4:].lstrip() if ln.startswith("&gt; ") else ln[4:])
        else:
            if buf:
                lines_out.append('<div class="quote">' + "<br>".join(buf) + "</div>")
                buf = []
            lines_out.append(ln)
    if buf:
        lines_out.append('<div class="quote">' + "<br>".join(buf) + "</div>")
    out = "\n".join(lines_out)
    out = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", out)
    out = re.sub(r"`([^`]+)`", r"<code>\1</code>", out)
    out = re.sub(r"&lt;t:(\d+):[a-zA-Z]&gt;", r'<span class="ts">Zeitstempel</span>', out)
    out = re.sub(r"&lt;@(\d+)&gt;", r'<span class="men">@User</span>', out)
    out = re.sub(r"&lt;#(\d+)&gt;", r'<span class="men">#kanal</span>', out)
    return out.replace("\n", "<br>")


BTN_STYLE = {1: "primary", 2: "secondary", 3: "success", 4: "danger", 5: "link"}


def render(component: dict) -> str:
    t = component.get("type")

    if t == 17:
        colour = component.get("accent_color")
        bar = f"#{colour:06x}" if isinstance(colour, int) else "#4f545c"
        inner = "".join(render(c) for c in component.get("components", []))
        return f'<div class="container" style="border-left-color:{bar}">{inner}</div>'

    if t == 10:
        return f'<div class="text">{md(component.get("content", ""))}</div>'

    if t == 14:
        visible = component.get("divider", True)
        big = component.get("spacing", 1) == 2
        cls = "sep" + (" big" if big else "") + ("" if visible else " invisible")
        return f'<div class="{cls}"></div>'

    if t == 9:
        body = "".join(render(c) for c in component.get("components", []))
        acc = component.get("accessory") or {}
        if acc.get("type") == 11:
            url = html.escape(acc.get("media", {}).get("url", ""))
            side = f'<img class="thumb" src="{url}" alt="">'
        elif acc.get("type") == 2:
            side = render(acc)
        else:
            side = ""
        return (
            f'<div class="section"><div class="sec-body">{body}</div>'
            f'<div class="sec-acc">{side}</div></div>'
        )

    if t == 1:
        return (
            '<div class="row">'
            + "".join(render(c) for c in component.get("components", []))
            + "</div>"
        )

    if t == 2:
        style = BTN_STYLE.get(component.get("style", 2), "secondary")
        raw_emoji = component.get("emoji") or {}
        if raw_emoji.get("id"):
            kind = "GIF" if raw_emoji.get("animated") else "IMG"
            emoji = (f'<span class="ce{" anim" if raw_emoji.get("animated") else ""}"'
                     f' title=":{raw_emoji.get("name")}:">{kind}</span>')
        else:
            emoji = html.escape(raw_emoji.get("name", "") or "")
        label = html.escape(component.get("label", ""))
        dis = " disabled" if component.get("disabled") else ""
        return f'<span class="btn {style}{dis}">{emoji} {label}</span>'

    if t == 12:
        imgs = "".join(
            f'<img class="gal" src="{html.escape(i.get("media", {}).get("url", ""))}" alt="">'
            for i in component.get("items", [])
        )
        return f'<div class="gallery">{imgs}</div>'

    if t == 11:
        url = html.escape(component.get("media", {}).get("url", ""))
        return f'<img class="thumb" src="{url}" alt="">'

    return ""


CSS = """
*{box-sizing:border-box}
body{margin:0;padding:32px;background:#1e1f22;color:#dbdee1;
     font-family:"gg sans","Segoe UI",system-ui,sans-serif;font-size:15px;line-height:1.45}
h1.page{color:#fff;font-size:26px;margin:0 0 6px}
p.lead{color:#949ba4;margin:0 0 32px}
.case{max-width:640px;margin:0 0 34px}
.case > .label{color:#f2f3f5;font-weight:600;font-size:13px;letter-spacing:.4px;
     text-transform:uppercase;margin-bottom:10px;padding-bottom:6px;border-bottom:1px solid #2e3035}
.msg{background:#313338;border-radius:8px;padding:2px}
.container{background:#2b2d31;border-left:4px solid #4f545c;border-radius:6px;
     padding:14px 16px;margin:4px 0}
.text{margin:3px 0;white-space:normal;word-wrap:break-word}
.h1{font-size:22px;font-weight:700;color:#fff;margin:6px 0}
.h2{font-size:19px;font-weight:700;color:#fff;margin:5px 0}
.h3{font-size:16px;font-weight:600;color:#fff;margin:4px 0}
.small{font-size:12.5px;color:#949ba4;margin:2px 0}
.quote{border-left:4px solid #4f545c;padding:2px 0 2px 12px;margin:6px 0;color:#dbdee1}
b{color:#fff;font-weight:600}
code{background:#1e1f22;border-radius:3px;padding:1px 5px;font-size:13px;
     font-family:Consolas,Monaco,monospace;color:#e6e6e6}
pre{background:#1e1f22;border:1px solid #2b2d31;border-radius:5px;padding:10px 12px;
     margin:6px 0;font-family:Consolas,Monaco,monospace;font-size:16px;color:#fff;
     letter-spacing:1px}
.sep{height:1px;background:#3f4147;margin:10px 0}
.sep.big{margin:16px 0}
.sep.invisible{background:transparent}
.section{display:flex;gap:14px;align-items:flex-start;margin:4px 0}
.sec-body{flex:1;min-width:0}
.sec-acc{flex:0 0 auto}
.thumb{width:76px;height:76px;border-radius:8px;object-fit:cover;background:#1e1f22}
.gallery{display:flex;gap:8px;margin:8px 0}
.gal{max-height:170px;border-radius:8px;background:#1e1f22}
.row{display:flex;gap:8px;flex-wrap:wrap;margin:10px 0 2px}
.btn{display:inline-block;padding:8px 16px;border-radius:4px;font-size:14px;
     font-weight:500;color:#fff;cursor:pointer;user-select:none}
.btn.primary{background:#5865f2}.btn.secondary{background:#4e5058}
.btn.success{background:#248046}.btn.danger{background:#da373c}
.btn.link{background:#4e5058}.btn.disabled{opacity:.5}
.ts{background:rgba(88,101,242,.3);border-radius:3px;padding:0 2px}
.ce{display:inline-block;min-width:20px;height:20px;line-height:20px;padding:0 4px;
    border-radius:4px;background:#5865f2;color:#fff;font-size:9px;font-weight:700;
    text-align:center;vertical-align:-4px;letter-spacing:.3px}
.ce.anim{background:#eb459e}
.men{background:rgba(88,101,242,.3);color:#c9cdfb;border-radius:3px;padding:0 2px}
"""


async def build() -> str:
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

    cases = [
        ("1 - /panel: Verifizierungspanel (öffentlichen Channel)", PanelView()),
        ("2 - DM mit Verifizierungscode", CodeDMView(code, 10)),
        ("3 - DM: erfolgreich verifiziert", SuccessView(user)),
        ("4 - Button erneut gedrückt: bereits verifiziert",
         AlreadyVerifiedView(user)),
        ("5 - Fehler: Code abgelaufen",
         ErrorView(
             "\u23f1\ufe0f Dieser Code ist abgelaufen.",
             "Codes sind nur 10 Minuten gültig. Fordere einfach einen neuen an.",
         )),
        ("6 - Fehler: Minecraft-Account bereits vergeben",
         ErrorView(
             "\u274c Dieser Minecraft-Account ist bereits vergeben.",
             "Er ist mit einem anderen Discord-Account verknüpft.",
         )),
        ("7 - DM konnte nicht zugestellt werden", DMFailedView()),
        ("8 - Button 'Mein Status'", StatusView(user, fake)),
        ("9 - Noch nicht verifiziert", StatusView(None, fake)),
        ("10 - /list: Admin-Übersicht",
         VerifiedListView([user] * 12, owner_id=1)),
        ("11 - /reset: Bestätigung für den Admin",
         NoticeView(
             f"{__import__('bot.theme', fromlist=['x']).E_TRASH} Zurückgesetzt",
             "@TestUser · `123456789012345678`\n"
             f"{__import__('bot.theme', fromlist=['x']).E_GAME} `Notch`\n"
             f"{__import__('bot.theme', fromlist=['x']).E_ID} "
             "`069a79f4-44e9-4726-a5be-fca90e38aaf5`",
             colour=__import__("discord").Colour(0x3BA55D),
             footer="Kann sich neu verifizieren · Rolle entfernt",
         )),
        ("12 - Ladeanzeige (während Mojang-Lookup)",
         LoadingView("Prüfe deinen Code und Minecraft-Account ...")),
        ("13 - Log-Channel Eintrag", LogView(
            "\u2705 Verifizierung erfolgreich",
            [
                "**Discord:** @TestUser (`123456789012345678`)",
                "**Minecraft:** `Notch`",
                "**UUID:** `069a79f4-44e9-4726-a5be-fca90e38aaf5`",
            ],
            colour=__import__("discord").Colour(0x3BA55D),
            thumbnail=user.head_url,
        )),
    ]

    blocks = []
    for label, view in cases:
        payload = view.to_components()
        body = "".join(render(c) for c in payload)
        blocks.append(
            f'<div class="case"><div class="label">{html.escape(label)}</div>'
            f'<div class="msg">{body}</div></div>'
        )

    return (
        "<!doctype html><html lang='de'><head><meta charset='utf-8'>"
        "<title>Components V2 - Vorschau</title>"
        f"<style>{CSS}</style></head><body>"
        "<h1 class='page'>Minecraft-Verifizierung &ndash; Components V2</h1>"
        "<p class='lead'>Alle Nachrichten des Bots. Gerendert aus den echten "
        "Discord-Payloads (<code>view.to_components()</code>) &ndash; "
        "kein einziges klassisches Embed.</p>"
        + "".join(blocks)
        + "</body></html>"
    )


async def main() -> None:
    out = Path(__file__).resolve().parent.parent / "preview.html"
    out.write_text(await build(), encoding="utf-8")
    print(f"Vorschau geschrieben: {out}")


if __name__ == "__main__":
    asyncio.run(main())
