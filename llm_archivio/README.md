# Archivio: bot Telegram con LLM (non usato)

`telegram_bot_llm.py` è la versione precedente del bot (commit `3ec9792`): inoltrava i messaggi a un LLM
locale OpenAI-compatibile (default Qwen su llama-server `http://192.168.1.35:8082/v1`) che usava i tool
del server MCP (`../mcp_server/server.py`). Funzioni: reset automatico del contesto all'80%, `/think on|off`,
retry su risposta vuota, `/reset`, stessa whitelist del bot attuale.

È stato sostituito dal bot senza LLM in `../telegram_agent/` perché il modello locale era lento e poco
affidabile. Resta qui per un eventuale riuso; **non** è incluso in `docker-compose.yml`.

## Avvio manuale (dalla radice della repo)

```bash
TELEGRAM_TOKEN=... ALLOWED_CHAT_IDS=111,222 \
DIETA_PLANS_PATH=$PWD/data/plans.json MCP_SERVER_PATH=$PWD/mcp_server/server.py \
LLM_URL=http://192.168.1.35:8082/v1 \
  uv run --no-project --with-requirements llm_archivio/requirements.txt --with pydantic \
  python llm_archivio/telegram_bot_llm.py
```

Non avviarlo insieme al bot attuale con lo stesso token: Telegram consegna i messaggi a un solo processo
(errore `Conflict: terminated by other getUpdates request`).

Variabili principali: `LLM_URL`, `LLM_MODEL` (default `qwen`), `LLM_TEMPERATURE` (0.3), `LLM_CTX`,
`CTX_RESET_RATIO` (0.8), `MAX_TOOL_CHARS` (3500).
