#  Discord Minecra Verifizierungs-Bot


## Projektstruktur

```
Aio-bot/
├── main.py                     
├── requirements.txt
├── .env.example                
├── README.md
│
├── bot/
│   ├── config.py               
│   ├── client.py              
│   ├── theme.py                
│   ├── logging_setup.py        
│   │
│   ├── storage/
│   │   └── store.py            
│   │
│   ├── services/
│   │   ├── codes.py             
│   │   ├── mojang.py            
│   │   └── verification.py     
│   │
│   ├── ui/
│   │   ├── views.py           
│   │   └── modals.py           
│   │
│   └── cogs/
│       ├── verification.py     
│       └── admin.py            
│
│
└── data/                       
    └── store.json
```
