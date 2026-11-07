# ── Bot Telegram a comandi (senza LLM) ─────────────────────────────────────
# Contesto di build: radice della repo (docker compose usa context: .)
FROM python:3.12-slim

WORKDIR /app

COPY telegram_agent/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

# Bot + logica condivisa dei piani (la stessa usata dal server MCP)
COPY telegram_agent/bot.py ./bot.py
COPY mcp_server/dieta_core.py ./mcp_server/dieta_core.py

# data/ (con plans.json) NON viene copiata: è montata come volume su /app/data
# da docker-compose, così webapp e bot condividono lo stesso file.
ENV PYTHONUNBUFFERED=1 \
    TZ=Europe/Rome \
    DIETA_TZ=Europe/Rome \
    DIETA_PLANS_PATH=/app/data/plans.json

CMD ["python", "-u", "bot.py"]
