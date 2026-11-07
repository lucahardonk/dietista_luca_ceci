# Deploy con Docker (server Fedora)

Due container, definiti in `docker-compose.yml`:

| Servizio | Container | Cosa fa | Porta |
|---|---|---|---|
| `webapp` | `dietista-webapp` | Webapp React servita dal dev server di Vite | `5173` → http://IP-SERVER:5173 |
| `telegram-agent` | `dietista-telegram-agent` | Bot Telegram + server MCP + client LLM (Qwen3.8-27B su `192.168.1.35:8082`) | nessuna (polling) |

Entrambi montano la cartella `./data` della repo: quando l'agente Telegram modifica un pasto
o aggiunge una nota, `data/plans.json` cambia e la webapp si aggiorna da sola.

## 1. Provare il branch

```bash
git fetch
git checkout feature/docker-telegram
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
| `LLM_URL` | no | `http://192.168.1.35:8082/v1` | llama-server (avviato con `--jinja` per i tool) |
| `LLM_MODEL` | no | `qwen` | llama-server di solito lo ignora |
| `LLM_TEMPERATURE` | no | `0.3` | |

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
2026-11-07 10:00:00 | INFO  | 🤖  Dieta Bot — avvio
2026-11-07 10:00:00 | INFO  | 📋  LLM: http://192.168.1.35:8082/v1  model=qwen  temp=0.3
2026-11-07 10:00:00 | INFO  | 🔒  User ID autorizzati (solo chat private): [123456789, 987654321]
2026-11-07 10:00:01 | INFO  | 🧰 10 tool MCP caricati: [...]
2026-11-07 10:00:01 | INFO  | ✅ Bot in ascolto su Telegram.
2026-11-07 10:01:12 | INFO  | [123456789] tu › cosa mangio oggi?
2026-11-07 10:01:15 | INFO  | [123456789] 🔧 cosa_mangio_oggi({"profilo": "luca"})
2026-11-07 10:01:20 | INFO  | [123456789] ai › Oggi a colazione ...
2026-11-07 10:05:00 | WARNING | 🚫 Accesso negato: user_id=555 chat_id=555 username=sconosciuto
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

Comandi del bot su Telegram: `/start` (presentazione), `/reset` (azzera la conversazione),
poi domande libere ("cosa mangio oggi?", "lista della spesa per 3 giorni", ...).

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

Nota: chi è in whitelist può far modificare `data/plans.json` all'AI (cambio pasti, note).
Conviene tenere un backup o usare git sulla cartella `data/`.

## 5. Rete: raggiungere l'LLM in LAN

Con la rete bridge di default i container raggiungono la LAN (es. `192.168.1.35:8082`)
attraverso il NAT dell'host. Verifica:

```bash
curl http://192.168.1.35:8082/v1/models                                   # dall'host
docker compose exec telegram-agent python -c "import httpx;print(httpx.get('http://192.168.1.35:8082/v1/models').text[:200])"
```

Se dall'host funziona ma dal container no (firewall, rete particolare), usa la rete dell'host
aggiungendo nel servizio `telegram-agent` di `docker-compose.yml`:

```yaml
    network_mode: host
```

Per il bot non cambia nulla (non espone porte). Se lo applichi anche alla webapp, rimuovi la sezione
`ports:` e la webapp sarà comunque su `:5173` dell'host.

Firewall di Fedora: per accedere alla webapp da altri dispositivi apri la porta:

```bash
sudo firewall-cmd --add-port=5173/tcp --permanent && sudo firewall-cmd --reload
```

## 6. SELinux (Fedora)

Fedora ha SELinux attivo: senza etichetta corretta il container non può leggere/scrivere `./data`
(errori `Permission denied`). Per questo i volumi sono dichiarati con il suffisso **`:Z`**, che
rietichetta la cartella per l'uso da parte dei container. Su sistemi senza SELinux è ignorato.

Viene montata l'**intera cartella** `./data` e non il solo `plans.json`: sia il server MCP sia il
bottone "Carica" scrivono in modo atomico (file temporaneo + rename), operazione che con il bind
mount di un singolo file fallirebbe o non verrebbe vista dagli altri container.

## 7. Perché la webapp gira con il dev server di Vite

- il bottone **Carica** usa l'endpoint `POST /api/upload-plans`, che esiste solo nel dev server
  (plugin in `webapp/vite.config.js`);
- le modifiche fatte dall'agente Telegram a `data/plans.json` compaiono subito (hot reload), senza
  ricostruire l'immagine.

Una build statica con nginx perderebbe entrambe le cose, quindi non è inclusa. Se il watcher non
rileva le modifiche sul volume, imposta `VITE_USE_POLLING: "1"` nel servizio `webapp`.
La webapp non ha autenticazione: esponila solo in LAN/VPN, non su Internet.
