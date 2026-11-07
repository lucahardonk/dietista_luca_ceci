# ── Webapp (React + Vite dev server) ───────────────────────────────────────
# Contesto di build: radice della repo (docker compose usa context: .)
#
# Si usa il dev server di Vite (e non una build statica con nginx) perché:
#  - il bottone "Carica" usa l'endpoint POST /api/upload-plans, che esiste
#    solo nel dev server (plugin in vite.config.js);
#  - le modifiche a data/plans.json fatte dall'agente Telegram via MCP
#    si vedono subito (hot reload), senza ricostruire l'immagine.
# Vite 8 richiede Node >= 20.19.
FROM node:22-alpine

# Struttura: /app/webapp (codice) e /app/data (volume) → l'alias ../data funziona
WORKDIR /app/webapp

COPY webapp/package.json webapp/package-lock.json ./
RUN npm ci --no-audit --no-fund

COPY webapp/ ./
RUN mkdir -p /app/data

ENV TZ=Europe/Rome
EXPOSE 5173

CMD ["npx", "vite", "--host", "0.0.0.0", "--port", "5173", "--strictPort"]
