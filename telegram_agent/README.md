# Agente Telegram

Bot Telegram che collega l'LLM locale (Qwen3.8-27B servito da `llama-server` su
`http://192.168.1.35:8082/v1`) ai 10 tool MCP della dieta (`../mcp_server/server.py`).
Risponde **solo** in chat private e **solo** agli user ID elencati in `ALLOWED_CHAT_IDS`.

Avvio consigliato con Docker: vedi [../DOCKER.md](../DOCKER.md) (configurazione, ID numerici,
checklist di sicurezza, SELinux).

## Avvio senza Docker (test locale)

Dalla radice della repo:

```bash
export TELEGRAM_TOKEN=...            # da @BotFather
export ALLOWED_CHAT_IDS=111111111,222222222
export DIETA_PLANS_PATH=$PWD/data/plans.json
export MCP_SERVER_PATH=$PWD/mcp_server/server.py
uv run --no-project --with-requirements telegram_agent/requirements.txt python telegram_agent/bot.py
```

Senza `TELEGRAM_TOKEN` o `ALLOWED_CHAT_IDS` il bot si ferma subito con un messaggio d'errore.

## Comandi

- `/start` — presentazione e azzeramento della conversazione
- `/reset` — azzera la conversazione
- `/think`, `/think on`, `/think off` — stato / attiva / disattiva il ragionamento (thinking) di Qwen per questa chat
- qualsiasi altro testo — domanda all'AI (che usa i tool MCP)

## Contesto e thinking

- All'avvio il bot legge la dimensione del contesto da `GET /props` di llama-server (fallback `LLM_CTX`).
- Dopo ogni risposta, se l'uso supera `CTX_RESET_RATIO` (default 80%), la cronologia viene azzerata
  automaticamente e su Telegram arriva l'avviso 🧹.
- Se llama-server rifiuta la richiesta per contesto superato, il bot azzera e riprova una volta.
- Se il modello restituisce una risposta vuota (es. `finish=length`), il bot riprova con i risultati
  dei tool compattati e thinking off; se fallisce ancora spiega il motivo invece di "(risposta vuota)".
- Thinking default `off` (`LLM_THINKING`): è più veloce e consuma meno contesto. Accendilo con
  `/think on` per richieste complesse (modifiche al piano, ragionamenti su più giorni).
- Con `-c 8192` richieste come "menu dei prossimi 3 giorni per entrambi" sono al limite: avvia
  llama-server con `-c 32768` (con `-np 1` tutto il contesto va a una sola richiesta, la VRAM basta).

## Log

Sul terminale (o con `docker compose logs -f telegram-agent`):

- `[chat_id] tu › ...` messaggio ricevuto
- `[chat_id] 🔧 tool({...})` chiamata a un tool MCP
- `[chat_id] ⏱️ LLM 12.3s finish=stop thinking=off 📊 contesto 5123/8192 (63%)` ogni chiamata all'LLM
- `[chat_id] ai › ...` risposta inviata (nel log solo i primi 300 caratteri, con `(+N caratteri, inviati per intero)`; `LOG_FULL=1` per tutto)
- `🧹 Contesto al 85% ...` reset automatico della cronologia
- `🚫 Accesso negato ...` / `🚫 Ignorato messaggio da chat non privata ...` tentativi bloccati
