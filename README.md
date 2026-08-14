# 🎮 Discord Minecraft Verifizierungs-Bot

Ein produktionsnaher Discord-Bot, der Discord-Accounts sicher mit Minecraft-Accounts verknüpft.

**Komplett auf Components V2** — es wird kein einziges klassisches Embed und kein `content=`-Text verwendet. Jede Nachricht des Bots ist eine `discord.ui.LayoutView` mit `Container`, `TextDisplay`, `Section`, `Separator`, `ActionRow` und `Thumbnail`.

---

## Inhaltsverzeichnis

1. [Was der Bot kann](#1-was-der-bot-kann)
2. [Voraussetzungen](#2-voraussetzungen)
3. [Installation](#3-installation)
4. [Discord-Bot erstellen](#4-discord-bot-erstellen)
5. [Token & Konfiguration](#5-token--konfiguration)
6. [Admin-IDs eintragen](#6-admin-ids-eintragen)
7. [Datenbank (MariaDB)](#7-datenbank-mariadb)
8. [Bot starten](#8-bot-starten)
9. [Befehle](#9-befehle)
10. [Projektstruktur](#10-projektstruktur)
11. [Sicherheit](#11-sicherheit)
12. [Components V2 im Detail](#12-components-v2-im-detail)
13. [Troubleshooting](#13-troubleshooting)
14. [Vollständiger Ablauf](#14-vollständiger-ablauf)

---

## 1. Was der Bot kann

| Funktion | Beschreibung |
|---|---|
| **Verifizierungspanel** | `/panel` postet ein Panel mit dauerhaft funktionierenden Buttons — überlebt Neustarts |
| **Code per DM** | Sicherer 6-stelliger Code (`MC-583921`), 10 Min. gültig, nur einmal verwendbar |
| **Einlösen** | Direkt in Discord (Modal mit Code + Minecraft-Name) — UUID wird über die Mojang-API aufgelöst |
| **UUID-basiert** | Die Minecraft-UUID ist die primäre Identifikation, nicht der Name |
| **Skin-Anzeige** | Minecraft-Kopf als `Thumbnail`, Ganzkörper-Render als `MediaGallery` |
| **Bereits verifiziert** | Erneuter Klick erzeugt keinen neuen Code, sondern zeigt den Status |
| **Verified-Rolle** | Wird automatisch vergeben — und nicht erneut, wenn sie schon vorhanden ist |
| **`/reset`** | Nur für Admin-IDs: hebt eine Verknüpfung auf, User kann neu verifizieren |
| **`/list`** | Nur für Admin-IDs: alle verifizierten User, paginiert und durchsuchbar |
| **Logging** | Optionaler Log-Channel; Tokens und Codes erscheinen nie im Klartext |

---

## 2. Voraussetzungen

* **Python 3.11 oder neuer** (getestet mit 3.11, 3.12, 3.13)
* **MariaDB 10.5 oder neuer** (getestet mit 11.8) — alternativ MySQL 8
* Ein Discord-Server, auf dem du Administrator bist
* Internetzugang (Discord-API + Mojang-API für UUID-Lookups)

Python prüfen:

```bash
python3 --version
```

> **Wichtig:** `discord.py` **2.6 oder neuer** ist Pflicht. Erst ab dieser Version gibt es Components V2 (`LayoutView`). Ältere Versionen brechen beim Start ab.

---

## 3. Installation

```bash
# 1. In den Projektordner wechseln
cd mcverify-bot

# 2. Virtuelle Umgebung anlegen (empfohlen)
python3 -m venv .venv

# 3. Aktivieren
source .venv/bin/activate        # Linux / macOS
.venv\Scripts\activate           # Windows

# 4. Abhängigkeiten installieren
pip install -r requirements.txt
```

Installation prüfen — die Smoke-Tests laufen ohne Discord-Verbindung:

```bash
python tests/test_smoke.py
```

Erwartete Ausgabe: `Ergebnis: 63 bestanden, 0 fehlgeschlagen`

Design ansehen, ohne den Bot zu starten:

```bash
python tools/preview.py    # erzeugt preview.html — im Browser öffnen
```

---

## 4. Discord-Bot erstellen

### 4.1 Application anlegen

1. Öffne das [Discord Developer Portal](https://discord.com/developers/applications)
2. **New Application** → Namen vergeben (z. B. `MC Verify`) → **Create**

### 4.2 Bot-Token erzeugen

1. Links auf **Bot**
2. **Reset Token** → **Yes, do it!** → Token **kopieren**
3. Der Token wird nur **einmal** angezeigt — sofort in die `.env` eintragen

> ⚠️ Der Token ist wie ein Passwort. Niemals in Git, Screenshots oder Discord-Chats posten. Falls er doch einmal öffentlich wird: **sofort** „Reset Token" klicken.

### 4.3 Privileged Intent aktivieren

Weiterhin auf der **Bot**-Seite, unter **Privileged Gateway Intents**:

| Intent | Status | Warum |
|---|---|---|
| **SERVER MEMBERS INTENT** | ✅ **an** | Damit der Bot die Verified-Rolle vergeben kann |
| PRESENCE INTENT | ❌ aus | nicht nötig |
| MESSAGE CONTENT INTENT | ❌ aus | Der Bot liest **keine** Nachrichten |

**Save Changes** nicht vergessen.

### 4.4 Bot einladen

1. Links auf **OAuth2** → **URL Generator**
2. **Scopes:** `bot` und `applications.commands`
3. **Bot Permissions:**

   | Recht | Wofür |
   |---|---|
   | View Channels | Panel-Kanal sehen |
   | Send Messages | Panel & Logs posten |
   | Embed Links | Skin-Bilder anzeigen |
   | Manage Roles | Verified-Rolle vergeben |

4. Die erzeugte URL kopieren, im Browser öffnen, Server auswählen, **Autorisieren**

### 4.5 Rollen-Hierarchie ⚠️

Wenn du die Verified-Rolle nutzt: In den **Servereinstellungen → Rollen** muss die Rolle des Bots **über** der Verified-Rolle stehen. Discord erlaubt keinem Bot, Rollen zu vergeben, die gleich hoch oder höher sind als seine eigene.

```
  ┌─────────────────┐
  │  Admin          │
  │  MC Verify  ←── │  Bot-Rolle muss HIER oben sein
  │  Verified   ←── │  diese Rolle wird vergeben
  │  @everyone      │
  └─────────────────┘
```

Der Bot warnt beim Start im Log, falls die Hierarchie falsch ist.

---

## 5. Token & Konfiguration

```bash
cp .env.example .env
nano .env     # oder ein beliebiger Editor
```

### Pflichtwert

```env
DISCORD_TOKEN=MTIzNDU2Nzg5.GxYzAb.dein-echter-token-hier
```

### Empfohlen

```env
# Slash-Commands erscheinen dann SOFORT (statt bis zu 1 Std. Wartezeit)
GUILD_ID=123456789012345678

# Wer /panel, /reset und /list benutzen darf
ADMIN_USER_IDS=deine_user_id,zweite_admin_id
```

### Optional

```env
VERIFIED_ROLE_ID=      # Rolle nach erfolgreicher Verifizierung
LOG_CHANNEL_ID=        # Kanal für Bot-Logs

CODE_TTL_MINUTES=10        # Gültigkeit der Codes
CODE_REQUESTS_PER_HOUR=5   # Rate-Limit pro User
LOG_LEVEL=INFO             # DEBUG für mehr Details
```

### IDs herausfinden

1. Discord → **Einstellungen** → **Erweitert** → **Entwicklermodus** aktivieren
2. Rechtsklick auf **Server / Kanal / Rolle / User** → **ID kopieren**

---

## 6. Admin-IDs eintragen

`/panel`, `/reset`, `/list`, `/lookup` und `/stats` sind **ausschließlich** für die hinterlegten User-IDs freigeschaltet. Discord-Berechtigungen spielen keine Rolle — selbst ein Server-Administrator ohne Eintrag bekommt eine Fehlermeldung.

Es gibt zwei Wege — beide funktionieren gleichzeitig:

### Weg A: fest im Code (`bot/config.py`)

```python
ADMIN_USER_IDS_HARDCODED: set[int] = {
    123456789012345678,   # dein Account
    987654321098765432,   # zweiter Admin
}
```

### Weg B: über die `.env`

```env
ADMIN_USER_IDS=123456789012345678,987654321098765432
```

> Steht **kein** Admin drin, warnt der Bot beim Start deutlich — die Admin-Befehle wären dann für niemanden nutzbar.

---

## 7. Datenbank (MariaDB)

Der Bot speichert alles in **MariaDB**. Die Tabellen legt er beim ersten Start selbst an — du musst nur Datenbank und Benutzer bereitstellen.

### 7.1 MariaDB installieren

```bash
# Debian / Ubuntu
sudo apt update
sudo apt install mariadb-server

# Arch
sudo pacman -S mariadb

# Status prüfen
sudo systemctl status mariadb
sudo systemctl enable --now mariadb
```

### 7.2 Datenbank und Benutzer anlegen

```bash
sudo mariadb -u root
```

```sql
CREATE DATABASE mcverify CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER 'mcbot'@'localhost' IDENTIFIED BY 'DEIN_SICHERES_PASSWORT';
GRANT ALL PRIVILEGES ON mcverify.* TO 'mcbot'@'localhost';
FLUSH PRIVILEGES;
EXIT;
```

> `utf8mb4` ist wichtig — sonst gibt es Probleme mit Umlauten und Emojis.

### 7.3 Zugangsdaten in die `.env`

```env
DB_HOST=127.0.0.1
DB_PORT=3306
DB_USER=mcbot
DB_PASSWORD=DEIN_SICHERES_PASSWORT
DB_NAME=mcverify
DB_POOL_MIN=1
DB_POOL_MAX=10
```

Verbindung testen:

```bash
mariadb -u mcbot -p -h 127.0.0.1 mcverify -e "SELECT 1;"
```

### 7.4 Die Tabellen

Werden automatisch per `CREATE TABLE IF NOT EXISTS` angelegt.

**`users`** — die dauerhaften Verknüpfungen

| Spalte | Typ | Bedeutung |
|---|---|---|
| `discord_id` | `BIGINT UNSIGNED` | Primärschlüssel |
| `minecraft_uuid` | `CHAR(36)` | **UNIQUE** — eine UUID kann nie an zwei Discord-Accounts hängen |
| `minecraft_username` | `VARCHAR(16)` | nur Anzeige, kann sich ändern |
| `verified` | `TINYINT(1)` | Status |
| `verified_at` | `DATETIME` | Zeitpunkt (UTC) |
| `skin_url` | `VARCHAR(255)` | optional |

**`verification_codes`** — die Einmal-Codes

| Spalte | Typ | Bedeutung |
|---|---|---|
| `code` | `VARCHAR(16)` | Primärschlüssel, z. B. `MC-583921` |
| `discord_id` | `BIGINT UNSIGNED` | wem der Code gehört |
| `created_at` / `expires_at` | `DATETIME` | Gültigkeit |
| `used` / `used_at` | `TINYINT(1)` / `DATETIME` | Einmal-Verwendung |

**`rate_limits`** — Sliding-Window gegen Code-Spam

### 7.5 Warum das sicher ist

* **Einmal-Codes:** `UPDATE ... WHERE code = ? AND used = 0` — MariaDB garantiert, dass bei parallelen Anfragen nur **eine** die Zeile ändert. Ein Code kann nie doppelt eingelöst werden.
* **Keine doppelten Accounts:** Der `UNIQUE`-Index auf `minecraft_uuid` wird von der Datenbank durchgesetzt, nicht vom Bot. Zwei gleichzeitige Verifizierungen derselben UUID enden garantiert mit genau einer Verknüpfung.
* **Verbindungspool:** Mehrere gleichzeitige Interaktionen blockieren sich nicht.

### 7.6 Backup

```bash
# Sichern
mariadb-dump -u mcbot -p mcverify > backup_$(date +%F).sql

# Zurückspielen
mariadb -u mcbot -p mcverify < backup_2026-08-14.sql
```

Automatisch per Cron (täglich um 4 Uhr):

```bash
0 4 * * * mariadb-dump -u mcbot -pPASSWORT mcverify > /backups/mcverify_$(date +\%F).sql
```

### 7.7 Direkt in die Daten schauen

```sql
SELECT discord_id, minecraft_username, minecraft_uuid, verified_at FROM users;
SELECT COUNT(*) FROM verification_codes WHERE used = 0 AND expires_at > UTC_TIMESTAMP();
```

## 8. Bot starten

```bash
python main.py
```

Erfolgreicher Start sieht so aus:

```
2026-08-13 21:15:02 INFO     main    Starte Discord-Minecraft-Verifizierungsbot ...
2026-08-13 21:15:02 INFO     store   MariaDB 11.8.6 verbunden (mcbot@127.0.0.1:3306/mcverify).
2026-08-13 21:15:02 INFO     store   Datenbank geladen: 0 verifizierte User, 0 Codes.
2026-08-13 21:15:02 INFO     client  Cog geladen: bot.cogs.verification
2026-08-13 21:15:02 INFO     client  Cog geladen: bot.cogs.admin
2026-08-13 21:15:03 INFO     client  6 Slash-Commands für Guild 1234... synchronisiert
2026-08-13 21:15:04 INFO     client  ==============================================
2026-08-13 21:15:04 INFO     client  Eingeloggt als MC Verify#1234 (ID: 1234...)
```

### Panel posten

Im gewünschten Kanal:

```
/panel
```

oder gezielt:

```
/panel channel:#verifizierung
```

### Dauerhaft laufen lassen (Linux, systemd)

`/etc/systemd/system/mcverify.service`:

```ini
[Unit]
Description=Discord Minecraft Verification Bot
After=network-online.target

[Service]
Type=simple
User=DEIN_USER
WorkingDirectory=/pfad/zu/mcverify-bot
ExecStart=/pfad/zu/mcverify-bot/.venv/bin/python main.py
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now mcverify
sudo journalctl -u mcverify -f    # Logs live ansehen
```

---

## 9. Befehle

### Für alle User

| Befehl | Beschreibung |
|---|---|
| `/verify` | Öffnet ein Eingabefenster für Code + Minecraft-Name |
| `/verify code:MC-583921 minecraft_name:Notch` | Direkt einlösen |
| `/status` | Zeigt den eigenen Verifizierungsstatus inkl. Skin |

### Nur für Admin-IDs

| Befehl | Beschreibung |
|---|---|
| `/panel [channel]` | Postet das Verifizierungspanel |
| `/reset user:@User [grund] [benachrichtigen]` | Hebt die Verknüpfung auf — User kann neu verifizieren |
| `/list [suche] [öffentlich]` | Alle verifizierten User, paginiert |
| `/lookup user:@User` oder `/lookup minecraft:Notch` | Einzelne Verknüpfung nachschlagen |
| `/stats` | Kennzahlen (Anzahl, Quote, offene Codes) |

**`/reset` im Detail:**

```
/reset user:@Max grund:Falscher Account verknüpft
```

Bewirkt:
1. Verknüpfung wird gelöscht → die Minecraft-UUID ist wieder frei
2. Alle offenen Codes des Users werden verworfen
3. Die Verified-Rolle wird entzogen (falls konfiguriert)
4. Der User bekommt eine DM mit dem Grund
5. Log-Eintrag im Log-Channel
6. Der User kann sich sofort neu verifizieren

---

## 10. Projektstruktur

```
mcverify-bot/
├── main.py                     # Einstiegspunkt
├── requirements.txt
├── .env.example                # Konfigurationsvorlage
├── .gitignore                  # schützt .env und data/
├── README.md
│
├── bot/
│   ├── config.py               # Konfiguration + ADMIN_USER_IDS_HARDCODED
│   ├── client.py               # Bot-Klasse, Cog-Laden, Command-Sync
│   ├── theme.py                # Farben, Emojis, Bausteine
│   ├── logging_setup.py        # Logging + Secret-Filter
│   │
│   ├── storage/
│   │   └── store.py            # MariaDB-Zugriff (aiomysql, Pool)
│   │
│   ├── services/
│   │   ├── codes.py            # Code-Generierung & -Prüfung
│   │   ├── mojang.py           # UUID-Lookup über die Mojang-API
│   │   └── verification.py     # Kernlogik: verknüpfen, Rollen, DMs
│   │
│   ├── ui/
│   │   ├── views.py            # ALLE Components-V2-Views
│   │   └── modals.py           # Eingabefenster
│   │
│   └── cogs/
│       ├── verification.py     # /panel /verify /status + Buttons
│       └── admin.py            # /reset /list /lookup /stats
│
├── tools/
│   └── preview.py              # HTML-Vorschau aller Nachrichten
│
├── tests/
│   └── test_smoke.py           # 63 Tests ohne Discord-Verbindung
│
```

---

## 11. Sicherheit

| Maßnahme | Umsetzung |
|---|---|
| **Sichere Code-Generierung** | `secrets.randbelow()` (CSPRNG), nicht `random` |
| **Kollisionsschutz** | Neue Codes werden gegen alle bestehenden geprüft |
| **Ablaufzeit** | 10 Minuten, konfigurierbar |
| **Einmalige Verwendung** | `Store.consume_code()` setzt `used=True` atomar unter Lock |
| **Replay-Schutz** | Ein zweiter Aufruf mit demselben Code schlägt garantiert fehl |
| **Ein Code pro User** | Ein neuer Code entwertet automatisch den alten |
| **Rate-Limiting** | Sliding-Window, Standard 5 Codes/Stunde/User |
| **Input-Validierung** | Code-Format (`MC-\d{6}`), Minecraft-Namen (`[A-Za-z0-9_]{3,16}`), UUID-Regex |
| **Keine Codes öffentlich** | Codes werden ausschließlich per DM verschickt; alle Antworten sind `ephemeral` |
| **Keine Secrets im Code** | Alles über `.env`; `.env` steht in der `.gitignore` |
| **Logging ohne Secrets** | `SecretFilter` entfernt Token und maskiert Codes (`MC-58****`) |
| **UUID-basiert** | Die UUID ist der Schlüssel — Namensänderungen brechen nichts |
| **Kein Account-Diebstahl** | Eine UUID kann nie an zwei Discord-Accounts hängen |
| **Minimale Intents** | `message_content` ist **aus** — der Bot liest keine Nachrichten |
| **Fehlertoleranz** | Mojang-Ausfall, fehlende Rechte, deaktivierte DMs werden sauber abgefangen |

---

## 12. Components V2 im Detail

Der gesamte Bot verwendet **ausschließlich** Components V2. Es gibt im Projekt **kein einziges** `discord.Embed` und **kein einziges** `content=`.

### Regeln, die durchgängig eingehalten werden

```python
# ✅ SO wird gesendet — immer nur view=
await interaction.response.send_message(view=MeineLayoutView(), ephemeral=True)

# ❌ NIEMALS im Projekt
await interaction.response.send_message("Text")
await interaction.response.send_message(embed=discord.Embed(...))
```

### Verwendete Komponenten

| Komponente | Discord-Typ | Einsatz im Bot |
|---|---|---|
| `ui.LayoutView` | — | Wurzel jeder Nachricht |
| `ui.Container` | 17 | Rahmen mit farbigem Balken (ersetzt Embed) |
| `ui.TextDisplay` | 10 | Jeder Text |
| `ui.Section` | 9 | Text + Skin nebeneinander |
| `ui.Thumbnail` | 11 | Minecraft-Kopf als Section-Accessory |
| `ui.Separator` | 14 | Trennlinien |
| `ui.ActionRow` | 1 | Buttons im Container |
| `ui.Button` | 2 | Verifizieren, Status, Blättern |
| `ui.MediaGallery` | 12 | Ganzkörper-Skin in `/status` |

### Beispiel: das Panel

```python
class PanelView(discord.ui.LayoutView):
    def __init__(self) -> None:
        super().__init__(timeout=None)               # persistent!

        container = discord.ui.Container(accent_colour=COLOR_BRAND)
        container.add_item(text("# 🎮 Minecraft-Verifizierung"))
        container.add_item(separator())
        container.add_item(text("Verknüpfe deinen Minecraft-Account …"))
        container.add_item(
            discord.ui.ActionRow(
                discord.ui.Button(
                    label="Mit Minecraft verifizieren",
                    style=discord.ButtonStyle.success,
                    custom_id=CID_VERIFY_BUTTON,     # feste ID = neustartsicher
                )
            )
        )
        self.add_item(container)
```

### Warum die Buttons Neustarts überleben

Statt Views beim Start zu registrieren, wertet der Bot Button-Klicks im `on_interaction`-Listener anhand der **festen `custom_id`** aus:

```python
@commands.Cog.listener()
async def on_interaction(self, interaction: discord.Interaction) -> None:
    if interaction.type is not discord.InteractionType.component:
        return
    custom_id = (interaction.data or {}).get("custom_id", "")
    if custom_id == CID_VERIFY_BUTTON:
        await self.handle_verify_click(interaction)
```

Der Bot muss nach einem Neustart also nichts „wiederfinden" — ein einmal gepostetes Panel funktioniert dauerhaft, auch nach Wochen.

### Design ansehen

```bash
python tools/preview.py     # → preview.html
```

Die Vorschau rendert die **echten** Discord-Payloads (`view.to_components()`) als HTML — du siehst also exakt, was der Bot sendet.

---

## 13. Troubleshooting

<details>
<summary><b>„START FEHLGESCHLAGEN: DISCORD_TOKEN fehlt"</b></summary>

Die `.env` fehlt oder ist leer.

```bash
cp .env.example .env
nano .env       # DISCORD_TOKEN=... eintragen
```
Die `.env` muss im **selben Ordner wie `main.py`** liegen.
</details>

<details>
<summary><b>„Der DISCORD_TOKEN wurde von Discord abgelehnt"</b></summary>

* Token wurde falsch kopiert (Leerzeichen am Anfang/Ende?)
* Du hast versehentlich die **Application-ID** oder den **Client-Secret** statt des Bot-Tokens kopiert
* Der Token wurde zurückgesetzt

→ Developer Portal → **Bot** → **Reset Token** → neuen Wert eintragen
</details>

<details>
<summary><b>„Der SERVER MEMBERS INTENT ist nicht aktiviert"</b></summary>

Developer Portal → dein Bot → **Bot** → **Privileged Gateway Intents** → **SERVER MEMBERS INTENT** anschalten → **Save Changes** → Bot neu starten.
</details>

<details>
<summary><b>Slash-Commands erscheinen nicht in Discord</b></summary>

1. **`GUILD_ID` setzen** — dann sind sie sofort da. Ohne `GUILD_ID` registriert Discord global, was **bis zu 1 Stunde** dauert.
2. Wurde der Bot mit dem Scope `applications.commands` eingeladen? Falls nicht: neue OAuth2-URL erzeugen und erneut autorisieren.
3. Discord-Client neu starten (`Strg`+`R`).
</details>

<details>
<summary><b>„Keine Berechtigung" bei /panel, /reset oder /list</b></summary>

Deine User-ID steht nicht in der Admin-Liste. Trage sie ein — in `bot/config.py` unter `ADMIN_USER_IDS_HARDCODED` oder in der `.env` unter `ADMIN_USER_IDS` — und starte den Bot neu.

ID herausfinden: Entwicklermodus aktivieren → Rechtsklick auf dich selbst → **Nutzer-ID kopieren**.
</details>

<details>
<summary><b>Die Verified-Rolle wird nicht vergeben</b></summary>

Häufigste Ursache: **Rollen-Hierarchie**. Die Bot-Rolle muss in den Servereinstellungen **über** der Verified-Rolle stehen.

Weitere Ursachen:
* Dem Bot fehlt das Recht **Rollen verwalten**
* `VERIFIED_ROLE_ID` ist falsch oder leer
* Der Bot ist nicht auf dem Server mit der `GUILD_ID`

Der Bot schreibt beim Start eine Warnung ins Log, wenn etwas davon zutrifft.
</details>

<details>
<summary><b>User bekommen keine DM mit dem Code</b></summary>

Der User hat DMs von Servermitgliedern deaktiviert. Der Bot zeigt in diesem Fall automatisch eine Anleitung an:

Rechtsklick auf den Servernamen → **Privatsphäre-Einstellungen** → *Direktnachrichten von Servermitgliedern* aktivieren.

Der Code wird **niemals** stattdessen im Kanal angezeigt — das ist Absicht.
</details>

<details>
<summary><b>„Minecraft-Account nicht gefunden"</b></summary>

* Tippfehler im Namen
* Es ist ein Bedrock- oder Cracked-Account (die Mojang-API kennt nur Java-Accounts)
* Die Mojang-API ist gerade nicht erreichbar oder rate-limited → kurz warten

Der Code wurde in diesem Fall bereits verbraucht — der User muss einen neuen anfordern.
</details>

<details>
<summary><b>„Dieser Minecraft-Account ist bereits vergeben"</b></summary>

Die UUID hängt schon an einem anderen Discord-Account. Das ist der Schutz gegen Account-Diebstahl.

Lösung durch einen Admin:
```
/lookup minecraft:Notch          # wem gehört der Account?
/reset user:@AltesKonto          # Verknüpfung lösen
```
Danach kann der neue User sich verifizieren.
</details>

<details>
<summary><b>ImportError: cannot import name 'LayoutView'</b></summary>

Deine `discord.py`-Version ist zu alt.

```bash
pip install -U "discord.py>=2.6.4"
python -c "import discord; print(discord.__version__)"
```
</details>

<details>
<summary><b>„Keine Verbindung zur MariaDB-Datenbank"</b></summary>

Der Bot zeigt beim Start Ziel und Grund an. Häufigste Ursachen:

```bash
# Läuft der Server?
sudo systemctl status mariadb
sudo systemctl start mariadb

# Stimmen die Zugangsdaten?
mariadb -u mcbot -p -h 127.0.0.1 mcverify -e "SELECT 1;"
```

* **„Access denied"** → `DB_USER` / `DB_PASSWORD` in der `.env` prüfen
* **„Unknown database"** → `CREATE DATABASE mcverify CHARACTER SET utf8mb4;`
* **„Can't connect"** → falscher Port, oder MariaDB lauscht nur auf einem Socket. Bei einer entfernten Datenbank muss `bind-address` in der `my.cnf` passen.
</details>

<details>
<summary><b>Umlaute werden falsch dargestellt</b></summary>

Die Datenbank wurde ohne `utf8mb4` angelegt:

```sql
ALTER DATABASE mcverify CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
ALTER TABLE users CONVERT TO CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
```
</details>

---

## 14. Vollständiger Ablauf

```
┌──────────────────────────────────────────────────────────────────────┐
│  SCHRITT 1 — Panel posten (einmalig, Admin)                          │
└──────────────────────────────────────────────────────────────────────┘
   Admin tippt  /panel
        │
        ├─► Prüfung: steht die User-ID in ADMIN_USER_IDS?  ──── nein ──► ❌ Fehler
        │                                                    ja
        ├─► Prüfung: darf der Bot in den Kanal schreiben?  ── nein ──► ❌ Fehler
        │                                                    ja
        └─► PanelView (Container + Section + ActionRow) wird gepostet
            Buttons haben feste custom_ids  →  neustartsicher

┌──────────────────────────────────────────────────────────────────────┐
│  SCHRITT 2 — User klickt "🎮 Mit Minecraft verifizieren"              │
└──────────────────────────────────────────────────────────────────────┘
   on_interaction  →  custom_id == "mcverify:panel:verify"
        │
        ├─► Schon verifiziert?
        │       ja ──► AlreadyVerifiedView (Name, UUID, Skin, Status)
        │              KEIN neuer Code!                        ══► ENDE
        │       nein
        ├─► Rate-Limit (5 Codes/Stunde)?
        │       überschritten ──► ⏱️ Hinweis mit Wartezeit      ══► ENDE
        │       ok
        ├─► Noch ein gültiger Code vorhanden?
        │       ja   ──► diesen erneut senden (kein Spam)
        │       nein ──► secrets.randbelow(1_000_000) → "MC-583921"
        │                • Kollisionsprüfung gegen alle Codes
        │                • expires_at = jetzt + 10 Minuten
        │                • an die Discord-ID gebunden
        │                • alte offene Codes des Users entwertet
        │                • sofort in die Tabelle verification_codes
        │
        └─► CodeDMView per DM  (ausschließlich privat!)
                │
                ├─ DM erfolgreich ──► ✅ ephemere Bestätigung
                └─ DM blockiert   ──► ⚠️ Anleitung zum Freischalten
                                       (Code wird NICHT gezeigt)

┌──────────────────────────────────────────────────────────────────────┐
│  SCHRITT 3 — Code einlösen                                            │
└──────────────────────────────────────────────────────────────────────┘
   Weg A: Button "Code hier einlösen" in der DM
   Weg B: /verify
   Weg C: /verify code:MC-583921 minecraft_name:Notch
        │
        └─► Modal: Code + Minecraft-Name

┌──────────────────────────────────────────────────────────────────────┐
│  SCHRITT 4 — Prüfkette (VerificationService.redeem)                   │
└──────────────────────────────────────────────────────────────────────┘
   1. Format gültig?         "MC-" + 6 Ziffern     nein ──► ❌ ungültig
   2. Code existiert?                              nein ──► ❌ ungültig
   3. Schon benutzt?                               ja   ──► ❌ bereits verwendet
   4. Abgelaufen?            expires_at < jetzt    ja   ──► ⏱️ abgelaufen
   5. ATOMAR entwerten       consume_code()  ← Replay-Schutz unter Lock
   6. Minecraft-Name gültig? [A-Za-z0-9_]{3,16}    nein ──► ❌ ungültiger Name
   7. Mojang-Lookup          Name → offizielle UUID
                             nicht gefunden        ──► ❌ Account unbekannt
   8. Discord schon verknüpft?                     ja   ──► ✅ bereits verifiziert
   9. UUID schon vergeben?   uuid_index-Prüfung    ja   ──► ❌ Account belegt
        │  alle Prüfungen bestanden
        ▼

┌──────────────────────────────────────────────────────────────────────┐
│  SCHRITT 5 — Verknüpfung speichern                                    │
└──────────────────────────────────────────────────────────────────────┘
   Store.link()  →  INSERT INTO users  (UNIQUE-Index schützt die UUID)

        Discord User ID  123456789012345678
              ↕
        Minecraft UUID   069a79f4-44e9-4726-a5be-fca90e38aaf5

   Gespeichert: discord_id · minecraft_uuid · minecraft_username
                verified · verified_at · skin_url
   Der UNIQUE-Index auf minecraft_uuid sperrt die UUID
   Der Code ist ab sofort dauerhaft ungültig

┌──────────────────────────────────────────────────────────────────────┐
│  SCHRITT 6 — Nachbereitung                                            │
└──────────────────────────────────────────────────────────────────────┘
   a) Verified-Rolle vergeben
         hat sie schon? ──► überspringen (kein unnötiger API-Call)
         Hierarchie ok? ──► add_roles()
         sonst          ──► Warnung ins Log (Verknüpfung bleibt bestehen!)

   b) Erfolgs-DM  (SuccessView)
         ✅ Minecraft erfolgreich verifiziert!
         🎮 Minecraft: Notch
         🆔 UUID: 069a79f4-44e9-4726-a5be-fca90e38aaf5
         ✅ Status: Verifiziert
         [Skin-Kopf als Thumbnail]

   c) Log-Eintrag im Log-Channel (Components V2, ohne Code im Klartext)

┌──────────────────────────────────────────────────────────────────────┐
│  SCHRITT 7 — Späterer Klick auf den Button                            │
└──────────────────────────────────────────────────────────────────────┘
   AlreadyVerifiedView:
         ✅ Bereits verifiziert
         🎮 Minecraft: Notch      🆔 UUID: 069a79f4-...
         Status: ✅ Verifiziert   [Skin]
   → Es wird KEIN neuer Code erzeugt.

┌──────────────────────────────────────────────────────────────────────┐
│  SCHRITT 8 — Admin greift ein                                         │
└──────────────────────────────────────────────────────────────────────┘
   /list                    alle Verknüpfungen, paginiert, durchsuchbar
   /lookup minecraft:Notch  wem gehört dieser Account?
   /reset user:@Max grund:… 1. Verknüpfung löschen → UUID wieder frei
                            2. offene Codes verwerfen
                            3. Verified-Rolle entziehen
                            4. DM an den User mit Grund
                            5. Log-Eintrag
                            6. User kann sich NEU verifizieren
                                    │
                                    └──────────► zurück zu SCHRITT 2
```

---

## Lizenz & Hinweise

Dieses Projekt ist eine eigenständige Grundlage für einen privaten Discord-Server. Es steht in keiner Verbindung zu Mojang, Microsoft oder Discord Inc.

**Vor dem Produktivbetrieb prüfen:**

- [ ] `.env` angelegt und `DISCORD_TOKEN` eingetragen
- [ ] `.env` steht in der `.gitignore` (ist voreingestellt)
- [ ] `ADMIN_USER_IDS` gesetzt — sonst sind `/panel`, `/reset`, `/list` unbenutzbar
- [ ] `SERVER MEMBERS INTENT` im Developer Portal aktiviert
- [ ] Bot-Rolle steht **über** der Verified-Rolle
- [ ] `python tests/test_smoke.py` läuft fehlerfrei durch
- [ ] MariaDB läuft und die Zugangsdaten in der `.env` stimmen
- [ ] Regelmäßiges Backup eingerichtet (`mariadb-dump`)
