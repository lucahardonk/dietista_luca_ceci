#!/usr/bin/env python3
"""Telegram bot per il piano alimentare di Luca & Cecilia.

Collega l'LLM (llama-server, OpenAI-compatible) ai tool MCP della dieta.
I messaggi in arrivo vengono accettati SOLO in chat private e SOLO dagli
user_id numerici elencati in ALLOWED_CHAT_IDS (sicurezza). Gruppi e canali
vengono ignorati; agli sconosciuti il bot non risponde.

Variabili d'ambiente richieste:
  TELEGRAM_TOKEN      token del bot (@BotFather)
  ALLOWED_CHAT_IDS    user_id Telegram autorizzati, separati da virgola (es. 123456789,987654321)

Variabili opzionali:
  LLM_URL             URL base llama-server  (default http://192.168.1.35:8082/v1)
  LLM_MODEL           nome modello           (default qwen)
  LLM_TEMPERATURE     temperatura LLM        (default 0.3)
  DIETA_PLANS_PATH    percorso plans.json    (default /app/data/plans.json)
  MCP_SERVER_PATH     percorso server.py MCP (default /app/mcp_server/server.py)

Log strutturati su stdout: timestamp | livello | [chat_id] azione
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import signal
import sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Optional

import httpx
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from telegram import Update
from telegram.constants import ChatAction, ChatType
from telegram.ext import Application, CommandHandler, ContextTypes, MessageHandler, filters

try:
    from zoneinfo import ZoneInfo
    _TZ = ZoneInfo("Europe/Rome")
except Exception:
    _TZ = None

# ---------------------------------------------------------------------------
# Logging strutturato
# ---------------------------------------------------------------------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-5s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
    stream=sys.stdout,
)
# Silenzia i log molto verbosi delle librerie esterne
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("telegram").setLevel(logging.WARNING)
logging.getLogger("apscheduler").setLevel(logging.WARNING)
log = logging.getLogger("dieta-bot")

# ---------------------------------------------------------------------------
# Configurazione da variabili d'ambiente
# ---------------------------------------------------------------------------
def _require_env(name: str) -> str:
    val = os.environ.get(name, "").strip()
    if not val:
        log.error("Variabile d'ambiente obbligatoria mancante: %s", name)
        sys.exit(1)
    return val

TELEGRAM_TOKEN: str = _require_env("TELEGRAM_TOKEN")

_raw_ids = os.environ.get("ALLOWED_CHAT_IDS", "").strip()
ALLOWED_IDS: set[int] = {int(x.strip()) for x in _raw_ids.split(",") if x.strip().isdigit()}
if not ALLOWED_IDS:
    log.error(
        "ALLOWED_CHAT_IDS non impostato o non valido. "
        "Imposta la variabile con gli ID Telegram autorizzati (es. 123456789,987654321)."
    )
    sys.exit(1)

LLM_URL: str = os.environ.get("LLM_URL", "http://192.168.1.35:8082/v1").rstrip("/")
LLM_MODEL: str = os.environ.get("LLM_MODEL", "qwen")
LLM_TEMPERATURE: float = float(os.environ.get("LLM_TEMPERATURE", "0.3"))
PLANS_PATH: str = os.environ.get("DIETA_PLANS_PATH", "/app/data/plans.json")
MCP_SERVER_PATH: Path = Path(os.environ.get("MCP_SERVER_PATH", "/app/mcp_server/server.py"))

MAX_TOOL_ROUNDS = 5
MAX_TOOL_CHARS = 6000
MAX_HISTORY = 10          # messaggi user/assistant oltre al system prompt
MAX_TG_MSG = 4000         # Telegram: limite 4096, usiamo 4000 con margine

GIORNI = ["lunedì", "martedì", "mercoledì", "giovedì", "venerdì", "sabato", "domenica"]
MESI = [
    "gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno",
    "luglio", "agosto", "settembre", "ottobre", "novembre", "dicembre",
]

# Stato globale (accesso solo dall'event loop principale)
histories: dict[int, list[dict]] = defaultdict(list)
mcp_tools_global: list[dict] = []
_mcp_session: Optional[ClientSession] = None
_http_client: Optional[httpx.AsyncClient] = None
_mcp_lock = asyncio.Lock()   # serializza le chiamate MCP (stdio è single-threaded)


# ---------------------------------------------------------------------------
# Utility agente (riproduce chat_cli/chat.py adattato per Telegram)
# ---------------------------------------------------------------------------
def _system_prompt() -> str:
    now = datetime.now(_TZ) if _TZ else datetime.now()
    data = f"{GIORNI[now.weekday()]} {now.day} {MESI[now.month - 1]} {now.year}"
    return (
        "Sei l'assistente per i piani alimentari di Luca e Cecilia. "
        f"Oggi è {data}. "
        "Per qualsiasi dato su menu, spesa, calorie, stagionalità o note usa SEMPRE i tool disponibili: "
        "non inventare alimenti, quantità o calorie. "
        "I profili validi sono 'luca' e 'cecilia'. Se l'utente non specifica il profilo e la domanda "
        "riguarda entrambi, usa i tool comuni o chiedi. "
        "Prima di modificare un pasto, riepiloga cosa cambierai. "
        "Rispondi in italiano, in modo conciso e ordinato."
    )


def _schema_of(tool) -> dict:
    return getattr(tool, "input_schema", None) or getattr(tool, "inputSchema", None) or {"type": "object", "properties": {}}


def _to_openai_tools(tools) -> list[dict]:
    return [
        {
            "type": "function",
            "function": {
                "name": t.name,
                "description": t.description or "",
                "parameters": _schema_of(t),
            },
        }
        for t in tools
    ]


def _parse_args_json(raw) -> dict:
    if raw is None or raw == "":
        return {}
    if isinstance(raw, dict):
        return raw
    val = json.loads(raw)
    if not isinstance(val, dict):
        raise ValueError(f"argomenti non validi: {raw!r}")
    return val


def _tool_result_text(result) -> str:
    parts = []
    for c in getattr(result, "content", None) or []:
        text = getattr(c, "text", None)
        parts.append(text if text is not None else str(c))
    text = "\n".join(parts).strip() or "(nessun output)"
    if getattr(result, "is_error", False) or getattr(result, "isError", False):
        text = "❌ Errore del tool: " + text
    if len(text) > MAX_TOOL_CHARS:
        text = text[:MAX_TOOL_CHARS] + "\n[... risultato troncato]"
    return text


def _trim_history(messages: list[dict]) -> list[dict]:
    system, rest = messages[0], messages[1:]
    if len(rest) <= MAX_HISTORY:
        return messages
    rest = rest[-MAX_HISTORY:]
    while rest and rest[0].get("role") != "user":
        rest.pop(0)
    return [system] + rest


class ErroreLLM(Exception):
    pass


async def _call_llm(messages: list[dict], tools: list[dict]) -> dict:
    url = f"{LLM_URL}/chat/completions"
    payload = {
        "model": LLM_MODEL,
        "messages": messages,
        "tools": tools,
        "tool_choice": "auto",
        "temperature": LLM_TEMPERATURE,
    }
    try:
        r = await _http_client.post(url, json=payload)
    except httpx.HTTPError as e:
        raise ErroreLLM(f"Impossibile contattare l'LLM su {url}: {e.__class__.__name__}: {e}")
    if r.status_code != 200:
        raise ErroreLLM(f"LLM HTTP {r.status_code}: {r.text[:400]}")
    try:
        return r.json()["choices"][0]["message"]
    except (ValueError, KeyError, IndexError):
        raise ErroreLLM(f"Risposta inattesa dall'LLM: {r.text[:400]}")


async def _agent_ask(chat_id: int, question: str) -> str:
    """Invia `question` all'LLM (con tool MCP) e restituisce la risposta finale."""
    if not histories[chat_id]:
        histories[chat_id] = [{"role": "system", "content": _system_prompt()}]
    messages = histories[chat_id]
    messages.append({"role": "user", "content": question})
    messages[:] = _trim_history(messages)

    for round_n in range(MAX_TOOL_ROUNDS + 1):
        msg = await _call_llm(messages, mcp_tools_global)
        tool_calls = msg.get("tool_calls") or []
        assistant: dict = {"role": "assistant", "content": msg.get("content") or ""}
        if tool_calls:
            assistant["tool_calls"] = tool_calls
        messages.append(assistant)

        if not tool_calls:
            return (msg.get("content") or "").strip() or "(risposta vuota)"

        log.info("[%d] LLM round %d: %d tool call(s)", chat_id, round_n + 1, len(tool_calls))
        for i, tc in enumerate(tool_calls):
            fn = tc.get("function", {})
            name = fn.get("name", "?")
            call_id = tc.get("id") or f"call_{i}"
            tc.setdefault("id", call_id)
            try:
                arguments = _parse_args_json(fn.get("arguments"))
                log.info("[%d] 🔧 %s(%s)", chat_id, name, json.dumps(arguments, ensure_ascii=False))
                async with _mcp_lock:
                    raw_result = await _mcp_session.call_tool(name, arguments)
                result = _tool_result_text(raw_result)
            except Exception as e:  # noqa: BLE001
                result = f"❌ Errore nell'esecuzione di {name}: {e}"
                log.warning("[%d] tool error %s: %s", chat_id, name, e)
            messages.append({
                "role": "tool",
                "tool_call_id": call_id,
                "name": name,
                "content": result,
            })

    return "⚠️ Troppe chiamate ai tool consecutive. Prova a riformulare la domanda."


# ---------------------------------------------------------------------------
# Sicurezza: whitelist chat_id e user_id
# ---------------------------------------------------------------------------
def _is_allowed(update: Update) -> bool:
    """Accetta solo chat PRIVATE di utenti presenti in ALLOWED_CHAT_IDS.

    - gruppi, supergruppi e canali vengono sempre ignorati (anche se un
      membro autorizzato vi aggiunge il bot);
    - il controllo usa gli ID numerici (immutabili), mai lo username;
    - agli utenti non autorizzati NON si risponde, per non rivelare che il
      bot è attivo: l'accesso negato viene solo registrato nei log.
    """
    user = update.effective_user
    chat = update.effective_chat
    user_id = user.id if user else None
    chat_id = chat.id if chat else None
    username = user.username if user and user.username else "N/A"

    if chat is None or chat.type != ChatType.PRIVATE:
        log.warning(
            "🚫 Ignorato messaggio da chat non privata: tipo=%s chat_id=%s user_id=%s username=%s",
            chat.type if chat else "N/A", chat_id, user_id, username,
        )
        return False

    if user_id is None or user_id not in ALLOWED_IDS:
        log.warning(
            "🚫 Accesso negato: user_id=%s chat_id=%s username=%s",
            user_id, chat_id, username,
        )
        return False
    return True


# ---------------------------------------------------------------------------
# Telegram handlers
# ---------------------------------------------------------------------------
async def cmd_start(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    if not _is_allowed(update):
        return
    cid = update.effective_chat.id
    histories[cid] = [{"role": "system", "content": _system_prompt()}]
    log.info("[%d] /start — cronologia azzerata", cid)
    await update.message.reply_text(
        "👋 Ciao! Sono il tuo assistente per i piani alimentari di Luca e Cecilia.\n\n"
        "Puoi chiedermi:\n"
        "• cosa mangio oggi?\n"
        "• la lista della spesa\n"
        "• le calorie di un pasto\n"
        "• modifiche al piano\n\n"
        "Usa /reset per azzerare la conversazione."
    )


async def cmd_reset(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    if not _is_allowed(update):
        return
    cid = update.effective_chat.id
    histories[cid] = [{"role": "system", "content": _system_prompt()}]
    log.info("[%d] /reset — cronologia azzerata", cid)
    await update.message.reply_text("🧹 Cronologia azzerata.")


async def handle_message(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    if not _is_allowed(update):
        return
    cid = update.effective_chat.id
    text = (update.message.text or "").strip()
    if not text:
        return

    log.info("[%d] tu › %s", cid, text[:300])
    await ctx.bot.send_chat_action(chat_id=cid, action=ChatAction.TYPING)

    try:
        answer = await _agent_ask(cid, text)
    except ErroreLLM as e:
        log.error("[%d] LLM error: %s", cid, e)
        answer = f"❌ Errore LLM: {e}"
    except Exception as e:  # noqa: BLE001
        log.error("[%d] unexpected error: %s", cid, e, exc_info=True)
        answer = "❌ Errore interno. Riprova o usa /reset."

    log.info("[%d] ai › %s", cid, answer[:300])

    # Telegram: max 4096 caratteri; splittiamo in chunk
    for chunk_start in range(0, len(answer), MAX_TG_MSG):
        await update.message.reply_text(answer[chunk_start : chunk_start + MAX_TG_MSG])


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
async def run() -> None:
    global _mcp_session, _http_client

    log.info("=" * 60)
    log.info("🤖  Dieta Bot — avvio")
    log.info("📋  LLM: %s  model=%s  temp=%.1f", LLM_URL, LLM_MODEL, LLM_TEMPERATURE)
    log.info("🔒  User ID autorizzati (solo chat private): %s", sorted(ALLOWED_IDS))
    log.info("📄  Plans: %s", PLANS_PATH)
    log.info("🔌  MCP server: %s", MCP_SERVER_PATH)
    log.info("=" * 60)

    if not MCP_SERVER_PATH.exists():
        log.error("Server MCP non trovato: %s", MCP_SERVER_PATH)
        sys.exit(1)

    params = StdioServerParameters(
        command=sys.executable,
        args=[str(MCP_SERVER_PATH)],
        env={**os.environ, "DIETA_PLANS_PATH": PLANS_PATH},
    )

    log.info("🔌 Connessione al server MCP...")
    async with stdio_client(params) as (mcp_read, mcp_write):
        async with ClientSession(mcp_read, mcp_write) as session:
            _mcp_session = session
            await session.initialize()
            raw_tools = (await session.list_tools()).tools
            mcp_tools_global.extend(_to_openai_tools(raw_tools))
            log.info("🧰 %d tool MCP caricati: %s", len(raw_tools), [t.name for t in raw_tools])

            async with httpx.AsyncClient(timeout=httpx.Timeout(300.0, connect=10.0)) as hc:
                _http_client = hc

                app = Application.builder().token(TELEGRAM_TOKEN).build()
                app.add_handler(CommandHandler("start", cmd_start))
                app.add_handler(CommandHandler("reset", cmd_reset))
                app.add_handler(
                    MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message)
                )

                await app.initialize()
                await app.start()
                # Sicurezza:
                #  - drop_pending_updates: scarta i messaggi arrivati mentre il bot era
                #    spento (evita di eseguire comandi vecchi/inattesi al riavvio);
                #  - allowed_updates=["message"]: riceve solo messaggi nuovi, niente
                #    callback, inline query, edit, membership di gruppi ecc.
                await app.updater.start_polling(
                    drop_pending_updates=True,
                    allowed_updates=["message"],
                )
                log.info("✅ Bot in ascolto su Telegram. Premi Ctrl+C o invia SIGTERM per fermare.")

                # Aspetta segnale di stop (SIGTERM da docker stop, SIGINT da Ctrl+C)
                stop_event = asyncio.Event()
                loop = asyncio.get_running_loop()
                for sig in (signal.SIGTERM, signal.SIGINT):
                    try:
                        loop.add_signal_handler(sig, stop_event.set)
                    except (ValueError, NotImplementedError):
                        pass  # Windows non supporta add_signal_handler

                await stop_event.wait()

                log.info("🛑 Segnale di arresto ricevuto. Shutdown in corso...")
                await app.updater.stop()
                await app.stop()
                await app.shutdown()
                log.info("👋 Bot fermato correttamente.")


if __name__ == "__main__":
    try:
        asyncio.run(run())
    except KeyboardInterrupt:
        log.info("🛑 Interrotto dall'utente (KeyboardInterrupt).")
