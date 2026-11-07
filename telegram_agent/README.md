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
- qualsiasi altro testo — domanda all'AI (che usa i tool MCP)

## Log

Sul terminale (o con `docker compose logs -f telegram-agent`):

- `[chat_id] tu › ...` messaggio ricevuto
- `[chat_id] 🔧 tool({...})` chiamata a un tool MCP
- `[chat_id] ai › ...` risposta inviata
- `🚫 Accesso negato ...` / `🚫 Ignorato messaggio da chat non privata ...` tentativi bloccati
