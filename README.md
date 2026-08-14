#  Discord Minecra Verifizierungs-Bot


## Projektstruktur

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
│   │   └── store.py            # JSON-Speicher (atomar, asyncio-sicher)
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
└── data/                       # wird automatisch angelegt
    └── store.json
```
