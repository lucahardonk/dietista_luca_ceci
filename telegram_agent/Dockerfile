# ── Telegram Agent (bot + server MCP + client LLM) ─────────────────────────
# Contesto di build: radice della repo (docker compose usa context: .)
FROM python:3.12-slim

WORKDIR /app

# Dipendenze Python (layer separato, rimane in cache se cambia solo il codice)
COPY telegram_agent/requirements.txt ./requirements.txt
COPY mcp_server/requirements.txt ./mcp_requirements.txt
RUN pip install --no-cache-dir -r requirements.txt -r mcp_requirements.txt

# Codice del bot e del server MCP
COPY telegram_agent/bot.py ./bot.py
COPY mcp_server/ ./mcp_server/

# La cartella data/ (con plans.json) NON viene copiata: è montata come volume
# su /app/data da docker-compose, così webapp e bot condividono lo stesso file.
ENV PYTHONUNBUFFERED=1 \
    TZ=Europe/Rome \
    DIETA_TZ=Europe/Rome \
    DIETA_PLANS_PATH=/app/data/plans.json \
    MCP_SERVER_PATH=/app/mcp_server/server.py

CMD ["python", "-u", "bot.py"]
