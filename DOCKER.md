# Deploy con Docker (server Fedora)

Due container, definiti in `docker-compose.yml`:

| Servizio | Container | Cosa fa | Porta |
|---|---|---|---|
| `webapp` | `dietista-webapp` | Webapp React servita dal dev server di Vite | `5173` → http://IP-SERVER:5173 |
| `telegram-agent` | `dietista-telegram-agent` | Bot Telegram a comandi (nessun LLM): menu, kcal, spesa, note | nessuna (polling) |

Entrambi montano la cartella `./data` della repo: quando dal bot salvi una nota con `/note`,
`data/plans.json` cambia e la webapp (scheda 📝 Note) si aggiorna da sola.

## 1. Scaricare il progetto

```bash
git clone https://github.com/lucahardonk/dietista_luca_ceci.git   # oppure, se già clonato:
git checkout main && git pull origin main
```

## 2. Configurazione

```bash
cp .env.example .env
nano .env        # inserisci TELEGRAM_TOKEN e ALLOWED_CHAT_IDS
```

| Variabile | Obbligatoria | Default | Note |
|---|---|---|---|
| `TELEGRAM_TOKEN` | sì | — | token del bot esistente (@BotFather) |
| `ALLOWED_CHAT_IDS` | sì | — | user ID numerici dei 2 telefoni, separati da virgola |
| `CHAT_PROFILI` | no | — | profilo di default per utente, es. `123456789:luca,987654321:cecilia` (chi manca vede entrambi) |

### Come ottenere gli user ID numerici

1. Da ciascuno dei due telefoni apri Telegram e scrivi a **@userinfobot** (basta `/start`).
2. Il bot risponde con `Id: 123456789`: quello è lo user ID.
3. Mettili entrambi in `.env`: `ALLOWED_CHAT_IDS=123456789,987654321`.

In alternativa: avvia il bot, scrivigli da un telefono non ancora autorizzato e leggi l'ID
nella riga `🚫 Accesso negato: user_id=...` dei log.

## 3. Avvio

```bash
docker compose up -d --build
docker compose ps
docker compose logs -f telegram-agent     # log del bot in tempo reale
docker compose logs -f webapp
```

Esempio di log del bot:

```
2026-11-07 10:00:00 [INFO] 🤖 Dieta Bot (comandi, senza LLM) — avvio
2026-11-07 10:00:00 [INFO] 🔒 User ID autorizzati (solo chat private): [123456789, 987654321]
2026-11-07 10:00:00 [INFO] 👤 Profili di default: {123456789: 'luca', 987654321: 'cecilia'}
2026-11-07 10:00:00 [INFO] ✅ Bot in ascolto. Ctrl+C / docker stop per fermare.
2026-11-07 10:01:12 [INFO] [123456789] tu › /cena domani
2026-11-07 10:01:12 [INFO] [123456789] bot › 245 caratteri
2026-11-07 10:02:30 [INFO] [123456789] 📝 nota salvata (3 totali)
2026-11-07 10:05:00 [WARNING] 🚫 Accesso negato: user_id=555 username=sconosciuto
```

Altri comandi utili:

```bash
docker compose restart telegram-agent     # dopo aver cambiato .env
docker compose up -d --build              # dopo un git pull
docker compose down                       # ferma e rimuove i container
```

I log sono ruotati automaticamente (json-file, 3 file da 10 MB per container).
Con `restart: unless-stopped` i container ripartono da soli al riavvio del server
(serve il servizio Docker abilitato: `sudo systemctl enable --now docker`).

Comandi del bot: vedi [telegram_agent/README.md](telegram_agent/README.md) (oppure `/help` su Telegram).

## 4. Checklist di sicurezza Telegram

- [x] **Token solo in `.env`**: `.env` è in `.gitignore` e `.dockerignore`, non finisce né su GitHub né dentro le immagini.
- [x] **Whitelist per user ID numerico**, non per username (lo username si può cambiare e riassegnare, l'ID no).
- [x] **Solo chat private**: messaggi da gruppi, supergruppi e canali vengono ignorati, anche se un utente autorizzato aggiunge il bot a un gruppo.
- [x] **Nessuna risposta agli sconosciuti**: il bot non rivela di essere attivo; l'accesso negato compare solo nei log.
- [x] **Polling, non webhook**: nessuna porta in ingresso da aprire sul router/firewall per il bot.
- [x] **Drop dei pending updates**: all'avvio vengono scartati i messaggi arrivati mentre il bot era spento.
- [x] **Solo update di tipo `message`**: niente callback, inline query, messaggi modificati ecc.
- [ ] **Da fare su @BotFather**: `/setjoingroups` → scegli il bot → **Disable** (nessuno può aggiungerlo ai gruppi).
- [ ] Facoltativo su @BotFather: `/setprivacy` → **Enable**.
- [ ] **Se il token viene esposto** (commit, screenshot, chat): @BotFather → `/revoke` → scegli il bot, metti il nuovo token in `.env` e `docker compose restart telegram-agent`.

Nota: chi è in whitelist può aggiungere note a `data/plans.json` (sezione `note`).
Il bottone "Carica" della webapp sovrascrive tutto il file: prima scarica il file aggiornato,
altrimenti perdi le note salvate nel frattempo.

## 5. Rete e firewall

Il bot usa il polling verso `api.telegram.org`: serve solo l'accesso a Internet in uscita.

Firewall di Fedora: per accedere alla webapp da altri dispositivi apri la porta:

```bash
sudo firewall-cmd --add-port=5173/tcp --permanent && sudo firewall-cmd --reload
```

## 6. SELinux (Fedora)

Fedora ha SELinux attivo: senza etichetta corretta il container non può leggere/scrivere `./data`
(errori `Permission denied`). Per questo i volumi sono dichiarati con il suffisso **`:Z`**, che
rietichetta la cartella per l'uso da parte dei container. Su sistemi senza SELinux è ignorato.

Viene montata l'**intera cartella** `./data` e non il solo `plans.json`: sia il bot (note) sia il
bottone "Carica" scrivono in modo atomico (file temporaneo + rename), operazione che con il bind
mount di un singolo file fallirebbe o non verrebbe vista dagli altri container.

## 7. Perché la webapp gira con il dev server di Vite

- il bottone **Carica** usa l'endpoint `POST /api/upload-plans`, che esiste solo nel dev server
  (plugin in `webapp/vite.config.js`);
- le note salvate dal bot Telegram in `data/plans.json` compaiono subito (hot reload), senza
  ricostruire l'immagine.

Una build statica con nginx perderebbe entrambe le cose, quindi non è inclusa. Se il watcher non
rileva le modifiche sul volume, imposta `VITE_USE_POLLING: "1"` nel servizio `webapp`.
La webapp non ha autenticazione: esponila solo in LAN/VPN, non su Internet.
