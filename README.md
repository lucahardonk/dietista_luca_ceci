# Dietista Luca & Cecilia

Piani alimentari stagionali di **Luca (~2000 kcal)** e **Cecilia (~1600 kcal)**, consultabili da una
**webapp** e da un **bot Telegram**, entrambi in Docker e sullo stesso file di dati.

> Bozza non clinica: da validare con un dietista.

```
                 ┌──────────────────────────┐
  browser  ───▶  │ webapp  (React + Vite)   │ ──┐
  :5173          └──────────────────────────┘   │  leggono/scrivono
                 ┌──────────────────────────┐   ├──▶  data/plans.json
  Telegram ───▶  │ bot Telegram (no LLM)    │ ──┘    (unica fonte di verità)
                 └──────────────────────────┘
  (opzionale, archiviato)  mcp_server/ · chat_cli/ · llm_archivio/  →  LLM locale
```

## Indice

1. [Struttura della repo](#struttura-della-repo)
2. [Avvio rapido (Docker)](#avvio-rapido-docker)
3. [Bot Telegram](#bot-telegram)
4. [Webapp](#webapp)
5. [Dati: `data/plans.json`](#dati-dataplansjson)
6. [Note dal bot alla webapp](#note-dal-bot-alla-webapp)
7. [Aggiornare il server](#aggiornare-il-server)
8. [Sicurezza](#sicurezza)
9. [Parte LLM (archiviata)](#parte-llm-archiviata)
10. [Risoluzione problemi](#risoluzione-problemi)

## Struttura della repo

| Percorso | Contenuto |
|---|---|
| `data/plans.json` | **Unica fonte di verità**: profili, menu per mese/settimana/giorno, spesa, stagionalità, note, ricette |
| `webapp/` | Webapp React (Vite): menu, vista "insieme", spesa, note — [webapp/README.md](webapp/README.md) |
| `telegram_agent/` | **Bot Telegram principale**, senza LLM né MCP — [telegram_agent/README.md](telegram_agent/README.md) |
| `telegram_agent/dieta_core.py` | Logica dei piani (lettura, calcolo giorno/settimana, kcal, spesa, note), solo libreria standard |
| `docker-compose.yml` | Avvia `webapp` + `telegram-agent` — dettagli in [DOCKER.md](DOCKER.md) |
| `.env.example` | Modello delle variabili del bot (da copiare in `.env`, mai committato) |
| `mcp_server/` | *(opzionale)* Server MCP con 10 tool per un assistente AI; riusa `dieta_core.py` |
| `chat_cli/` | *(opzionale)* Chat da terminale: LLM locale + tool MCP |
| `llm_archivio/` | *(archiviato)* La vecchia versione del bot Telegram basata su LLM |

## Avvio rapido (Docker)

Requisiti: Docker con il plugin compose (testato su Fedora).

```bash
git clone https://github.com/lucahardonk/dietista_luca_ceci.git
cd dietista_luca_ceci
cp .env.example .env
nano .env                       # TELEGRAM_TOKEN, ALLOWED_CHAT_IDS (e opzionale CHAT_PROFILI)
docker compose up -d --build
docker compose ps
docker compose logs -f telegram-agent
```

- Webapp: `http://IP-DEL-SERVER:5173`
- Bot: appena parte manda a ogni utente autorizzato il messaggio **"🟢 Bot online!"** con l'elenco completo
  di bottoni, frasi e comandi.

### Variabili `.env`

| Variabile | Obbligatoria | Esempio | Note |
|---|---|---|---|
| `TELEGRAM_TOKEN` | sì | `123456:ABC...` | da @BotFather |
| `ALLOWED_CHAT_IDS` | sì | `111111111,222222222` | user ID numerici (da @userinfobot), separati da virgola o spazio |
| `CHAT_PROFILI` | no | `111111111:luca,222222222:cecilia` | profilo mostrato di default e autore delle note; chi manca vede entrambi |

Dopo aver modificato `.env` usa `docker compose up -d`: un semplice `restart` non rilegge il file.

## Bot Telegram

Bot "classico" in Python (`python-telegram-bot`): **nessun LLM, nessun MCP**, risposte immediate e
deterministiche. Legge lo stesso `data/plans.json` della webapp e ci scrive solo la sezione `note`.

### Messaggio di avvio e `/help`

A ogni avvio (`docker compose up`, restart, riavvio del server) il bot manda il riepilogo di tutto
ciò che sa fare. Lo stesso messaggio si ottiene con `/help`, `/start`, il bottone **❓ Aiuto** o scrivendo
*"cosa sai fare?"*. Telegram non permette al bot di scrivere per primo: il messaggio arriva solo a chi ha
già premuto **Avvia** sul bot almeno una volta.

### Bottoni rapidi (sempre sotto la chat)

| | | |
|---|---|---|
| 🍽 Oggi | 📅 Domani | 📆 Dopodomani |
| ☕ Colazione | 🍝 Pranzo | 🌙 Cena |
| 🔥 Kcal | 🗓 Prossimi 3 giorni | |
| 🛒 Spesa domani | 🛒 Spesa 3 giorni | 🛒 Spesa settimana |
| 📝 Nota | 📋 Note | ❓ Aiuto |

### Frasi libere (riconosciute per parole chiave)

| Scrivi… | Risposta |
|---|---|
| *cosa mangio oggi?* · *menu di lunedì* · *fra 3 giorni cosa mangio* | menu completo del giorno |
| *cosa mangio stasera?* · *pranzo di domani ceci* · *colazione martedì* · *merenda* | uno o più pasti |
| *quante calorie a cena* · *kcal domani luca* | kcal per pasto e totale |
| *cosa devo comprare dopodomani* · *spesa per domani* | spesa di un giorno |
| *spesa 5 giorni* · *spesa* | spesa dei prossimi N giorni (default 3) |
| *spesa per la settimana* · *spesa settimana prossima* | spesa lunedì–sabato |
| *prossimi 5 giorni* | pranzo e cena dei prossimi giorni |
| *nota: meno pane a colazione* · *le note* | salva una nota / mostra le note |
| *ciao* · *grazie* · *chi sei* | risposta di cortesia o riepilogo |

Parole riconosciute: `oggi`, `domani`, `dopodomani`, `stasera`, `stamattina`, i giorni della settimana,
`fra/tra N giorni`, date `AAAA-MM-GG`, i nomi `luca`, `ceci`/`cecilia`, `entrambi`/`noi`.
Nei log la riga `🧭 interpretato: {...}` mostra cosa ha capito il bot.

### Comandi

| Comando | Cosa fa |
|---|---|
| `/oggi` `/domani` `/dopodomani` | menu completo con grammi e kcal |
| `/colazione` `/pranzo` `/cena` | un pasto (es. `/cena domani`, `/pranzo ceci`) |
| `/prossimi [N]` | pranzo e cena dei prossimi N giorni (default 3, max 7) |
| `/kcal [giorno]` | kcal per pasto e totale rispetto all'obiettivo |
| `/spesa_oggi` `/spesa_domani` `/spesa_dopodomani` | spesa di un giorno |
| `/spesa3` | spesa oggi + domani + dopodomani |
| `/spesa N` | spesa dei prossimi N giorni |
| `/spesa_settimana` `/spesa_prossima` | spesa lunedì–sabato di questa settimana / della prossima |
| `/note testo` | salva una nota (senza testo: la scrivi nel messaggio successivo; `/annulla` per annullare) |
| `/note_lista` | ultime note salvate |
| `/profilo luca\|cecilia\|entrambi` | profilo mostrato di default (fino al riavvio) |
| `/help` | riepilogo completo |

### Come calcola giorni e spesa

- Ogni data usa **il proprio mese** e la **propria settimana A/B** (stesso calcolo della webapp): se un
  periodo attraversa un cambio di settimana o di mese, l'intestazione lo mostra, es.
  `novembre sett. B (sab 28) → novembre sett. A (lun 30)`.
- La **domenica è libera**: niente menu e niente spesa.
- Con entrambi i profili la spesa mostra il totale e la ripartizione `(L 150 + C 100)`.
- Le quantità sono pesi netti (parte edibile, legumi cotti scolati).
- Fuso orario: `Europe/Rome`.

### Eseguirlo senza Docker (sviluppo)

```bash
cd telegram_agent
TELEGRAM_TOKEN=... ALLOWED_CHAT_IDS=111,222 \
  uv run --no-project --with "python-telegram-bot>=20.7" --with tzdata python bot.py
```

## Webapp

React + Vite, porta `5173`. Schede: **Menu** (profilo, mese, settimana A/B, giorno, 5 pasti con grammi e
kcal), **Insieme** (i due profili affiancati con le quantità totali da cucinare), **Spesa** (lista con
caselle salvate nel browser), **Ricette** (da `data/plans.json` → `note.ricette`, con ricerca), **Note** (note dal bot, stagionalità, esclusioni, avvertenze).

- **⬇ Scarica**: backup del piano attuale (`plans_backup_AAAA-MM-GG.json`).
- **⬆ Carica**: sovrascrive `data/plans.json` con un file JSON valido (scrittura atomica).
  ⚠️ Sostituisce **tutto** il file, note comprese: prima fai **Scarica**.
- Le modifiche a `plans.json` (anche le note dal bot) compaiono senza ricostruire l'immagine.
- In Docker gira con il dev server di Vite apposta (serve per "Carica" e per l'aggiornamento automatico):
  vedi [DOCKER.md](DOCKER.md#7-perché-la-webapp-gira-con-il-dev-server-di-vite).
- Senza Docker: `cd webapp && npm install && npm run dev`.

## Dati: `data/plans.json`

```
version
note
  _commento        istruzioni per chi aggiorna il piano (non cancellarlo)
  elenco           [{data, autore, testo}]   l'ultima nota è in fondo
  ricette          [{titolo, ingredienti: [{nome, quantita_g, kcal}]}]
profili.<luca|cecilia>
  nome, kcal_target, note, esclusioni
  info             titolo, sintesi, sezioni, valori_energetici_kcal_100g
  piani.<mese>.<A|B>.<lunedi…sabato>
      colazione | spuntino_mattina | pranzo | spuntino_pomeriggio | cena: [{nome, quantita, kcal}]
      totale_kcal
      note (facoltativo): {<pasto>: [{data, testo}]}
  spesa.<mese>.<A|B>: ["Alimento (quantità)", …]
  stagionalita.<mese>: {frutta: […], verdura: […]}
```

- Mesi in minuscolo senza accenti (`gennaio` … `dicembre`), giorni senza accenti (`lunedi` … `sabato`).
- Se cambi un pasto a mano aggiorna anche `totale_kcal`.
- Dopo una modifica manuale conviene fare commit: `git add data/plans.json && git commit -m "piano: ..."`.

## Ricette: `data/plans.json` → `note.ricette`

```
note.ricette: [
  { titolo,
    ingredienti: [{nome, quantita_g, kcal}],
    descrizione }          facoltativa
]
```

- Le kcal totali sono la somma degli ingredienti; il numero di una ricetta è la sua posizione
  nell'elenco (1, 2, …), uguale nella webapp e nel bot (`/ricetta 1`).
- Le due ricette presenti sono segnaposto: sostituiscile con le tue.
- Le modifiche compaiono nella webapp e nel bot senza ricostruire le immagini (cartella `data` montata).

## Note dal bot alla webapp

1. Dal telefono: `/note troppo pane a colazione`, oppure *nota: troppo pane a colazione*.
2. La nota viene aggiunta in fondo a `note.elenco` con data, ora e autore (da `CHAT_PROFILI`, altrimenti
   il nome Telegram).
3. Compare subito nella webapp, scheda **📝 Note**.
4. Chi aggiorna il piano (a mano o con un AI) legge le note, applica le modifiche e poi svuota
   `elenco` (`[]`), **lasciando il `_commento`**.

## Aggiornare il server

```bash
cd ~/Documents/dietista_luca_ceci
cp data/plans.json ~/plans.backup.$(date +%F-%H%M).json   # backup (contiene le note)
git status --short                                        # modifiche locali?
git stash push -m "locale"                                # solo se ce ne sono
git pull origin main
docker compose up -d --build
docker compose logs -f telegram-agent
```

Se `git status` mostrava `data/plans.json` con modifiche da tenere (per esempio note salvate dal bot),
riapplicale con `git stash pop` oppure ripristina il backup e fai commit.

## Sicurezza

- Token solo in `.env`, che è escluso da git e dalle immagini Docker.
- Whitelist per **user ID numerico**, risposta **solo in chat private**; agli sconosciuti il bot non
  risponde (l'accesso negato compare solo nei log con `🚫`).
- Polling (nessuna porta in ingresso), messaggi arretrati scartati all'avvio.
- Su @BotFather: `/setjoingroups` → **Disable**. Se il token finisce online: `/revoke`, nuovo token in `.env`,
  `docker compose up -d`.
- La webapp non ha autenticazione: esponila solo in LAN/VPN.

Checklist completa in [DOCKER.md](DOCKER.md#4-checklist-di-sicurezza-telegram).

## Parte LLM (archiviata)

Non è usata dal deploy Docker, ma resta nella repo per un eventuale riuso futuro.

| Percorso | Cosa contiene | Avvio |
|---|---|---|
| `mcp_server/` | Server MCP (10 tool in italiano: `cosa_mangio_oggi`, `lista_spesa`, `modifica_pasto`, …) che usa `telegram_agent/dieta_core.py` | `uv run --no-project --with mcp --with pydantic python mcp_server/server.py` — [README](mcp_server/README.md) |
| `chat_cli/` | Chat da terminale: LLM OpenAI-compatibile (default Qwen su llama-server `http://192.168.1.35:8082/v1`) + tool MCP | `uv run --no-project --with "mcp>=1.0.0" --with httpx python chat_cli/chat.py` — [README](chat_cli/README.md) |
| `llm_archivio/` | La vecchia versione del bot Telegram con LLM + MCP (reset del contesto all'80%, `/think`, retry) | [llm_archivio/README.md](llm_archivio/README.md) |

## Risoluzione problemi

| Sintomo | Causa / soluzione |
|---|---|
| Nei log ci sono `LLM:` o `MCP server` | Sta girando il codice vecchio: `git pull` non è riuscito (modifiche locali). Vedi [Aggiornare il server](#aggiornare-il-server) |
| Non arriva "🟢 Bot online!" | Premi **Avvia** sul bot da quell'account, poi `docker compose restart telegram-agent`. Nei log: `📨 Impossibile inviare il riepilogo` |
| Il bot non risponde a un telefono | Il suo ID non è in `ALLOWED_CHAT_IDS`: nei log compare `🚫 Accesso negato: user_id=…` |
| Il bot si ferma subito | Manca `TELEGRAM_TOKEN` o `ALLOWED_CHAT_IDS` nel `.env` (log: `❌ … obbligatori`) |
| `Permission denied` su `data/` (Fedora) | SELinux: i volumi devono avere `:Z` (già presente in `docker-compose.yml`) |
| La webapp non vede le modifiche al JSON | Imposta `VITE_USE_POLLING: "1"` nel servizio `webapp` |
| Note sparite | Un "Carica" dalla webapp ha sovrascritto il file: ripristina il backup |

## Licenza

Vedi [LICENSE](LICENSE).
