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
  LLM_CTX             contesto se /props non risponde (default 8192)
  CTX_RESET_RATIO     soglia di reset automatico cronologia (default 0.8)
  LLM_THINKING        on/off, default off (per chat: /think on|off)
  MAX_TOOL_CHARS      max caratteri per risultato tool (default 3500)
  LOG_FULL            1 = logga le risposte per intero

Log strutturati su stdout: timestamp | livello | [chat_id] azione
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import signal
import sys
import time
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

def _env_bool(name: str, default: bool) -> bool:
    val = os.environ.get(name, "").strip().lower()
    if not val:
        return default
    return val in ("1", "on", "true", "yes", "si", "sì")


MAX_TOOL_ROUNDS = 5
MAX_TOOL_CHARS = int(os.environ.get("MAX_TOOL_CHARS", "3500"))
MAX_HISTORY = 10          # messaggi user/assistant oltre al system prompt
MAX_TG_MSG = 4000         # Telegram: limite 4096, usiamo 4000 con margine
LLM_CTX_FALLBACK = int(os.environ.get("LLM_CTX", "8192"))
CTX_RESET_RATIO = float(os.environ.get("CTX_RESET_RATIO", "0.8"))
THINKING_DEFAULT = _env_bool("LLM_THINKING", False)
LOG_FULL = _env_bool("LOG_FULL", False)

_THINK_RE = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)

GIORNI = ["lunedì", "martedì", "mercoledì", "giovedì", "venerdì", "sabato", "domenica"]
MESI = [
    "gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno",
    "luglio", "agosto", "settembre", "ottobre", "novembre", "dicembre",
]

# Stato globale (accesso solo dall'event loop principale)
histories: dict[int, list[dict]] = defaultdict(list)
ctx_used: dict[int, int] = {}            # ultimo totale token (prompt+completion) per chat
thinking: dict[int, bool] = {}           # override /think per chat
LLM_CTX: int = LLM_CTX_FALLBACK          # aggiornato all'avvio da /props di llama-server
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


class ErroreContesto(ErroreLLM):
    """llama-server ha rifiutato la richiesta perché supera il contesto."""


def _reset_history(chat_id: int) -> None:
    histories[chat_id] = [{"role": "system", "content": _system_prompt()}]
    ctx_used[chat_id] = 0


def _thinking_on(chat_id: int) -> bool:
    return thinking.get(chat_id, THINKING_DEFAULT)


def _clean_content(text: Optional[str]) -> str:
    """Rimuove eventuali blocchi <think>…</think> rimasti nel testo finale."""
    text = text or ""
    text = _THINK_RE.sub("", text)
    if "</think>" in text:                    # tag di apertura nel template, chiusura nel testo
        text = text.split("</think>")[-1]
    return text.strip()


async def fetch_ctx_size() -> int:
    """Legge n_ctx da GET /props di llama-server; fallback su LLM_CTX."""
    base = LLM_URL[:-3] if LLM_URL.endswith("/v1") else LLM_URL
    try:
        r = await _http_client.get(f"{base}/props", timeout=10.0)
        data = r.json()
        n = (data.get("default_generation_settings") or {}).get("n_ctx") or data.get("n_ctx")
        if n:
            return int(n)
        log.warning("/props non contiene n_ctx: uso LLM_CTX=%d", LLM_CTX_FALLBACK)
    except Exception as e:  # noqa: BLE001
        log.warning("Impossibile leggere %s/props (%s): uso LLM_CTX=%d", base, e, LLM_CTX_FALLBACK)
    return LLM_CTX_FALLBACK


async def _call_llm(messages: list[dict], tools: list[dict], think: bool) -> dict:
    """Chiama llama-server. Ritorna {message, finish_reason, usage, elapsed}."""
    url = f"{LLM_URL}/chat/completions"
    payload: dict = {
        "model": LLM_MODEL,
        "messages": messages,
        "temperature": LLM_TEMPERATURE,
        "chat_template_kwargs": {"enable_thinking": think},
    }
    if tools:
        payload["tools"] = tools
        payload["tool_choice"] = "auto"
    t0 = time.monotonic()
    try:
        r = await _http_client.post(url, json=payload)
    except httpx.HTTPError as e:
        raise ErroreLLM(f"Impossibile contattare l'LLM su {url}: {e.__class__.__name__}: {e}")
    elapsed = time.monotonic() - t0
    if r.status_code != 200:
        body = r.text[:400]
        low = body.lower()
        if r.status_code == 400 and ("context" in low or "exceed" in low):
            raise ErroreContesto(f"LLM HTTP 400 (contesto superato): {body}")
        raise ErroreLLM(f"LLM HTTP {r.status_code}: {body}")
    try:
        data = r.json()
        choice = data["choices"][0]
        return {
            "message": choice["message"],
            "finish_reason": choice.get("finish_reason"),
            "usage": data.get("usage") or {},
            "elapsed": elapsed,
        }
    except (ValueError, KeyError, IndexError):
        raise ErroreLLM(f"Risposta inattesa dall'LLM: {r.text[:400]}")


def _track_usage(chat_id: int, res: dict, think: bool) -> None:
    usage = res["usage"]
    total = int(usage.get("total_tokens") or
                (usage.get("prompt_tokens") or 0) + (usage.get("completion_tokens") or 0))
    if total:
        ctx_used[chat_id] = total
    reasoning = res["message"].get("reasoning_content") or ""
    log.info(
        "[%d] ⏱️ LLM %.1fs  finish=%s  thinking=%s%s  📊 contesto %d/%d (%d%%)",
        chat_id, res["elapsed"], res["finish_reason"], "on" if think else "off",
        f" (reasoning {len(reasoning)} car.)" if reasoning else "",
        total, LLM_CTX, round(100 * total / LLM_CTX) if LLM_CTX else 0,
    )


def _compact_turn(messages: list[dict], turn_start: int, limit: int = 1500) -> list[dict]:
    """System + domanda corrente + messaggi del turno con risultati tool troncati."""
    compact = [messages[0]] + [dict(m) for m in messages[turn_start - 1:]]
    for m in compact:
        if m.get("role") == "tool" and len(m.get("content") or "") > limit:
            m["content"] = m["content"][:limit] + "\n[... troncato per spazio]"
    # rimuove un eventuale assistant finale vuoto
    if compact and compact[-1].get("role") == "assistant" and not compact[-1].get("tool_calls"):
        compact.pop()
    return compact


async def _agent_loop(chat_id: int, question: str, think: bool) -> str:
    if not histories[chat_id]:
        _reset_history(chat_id)
    messages = histories[chat_id]
    messages.append({"role": "user", "content": question})
    messages[:] = _trim_history(messages)
    turn_start = len(messages)          # indice subito dopo la domanda corrente

    for round_n in range(MAX_TOOL_ROUNDS + 1):
        res = await _call_llm(messages, mcp_tools_global, think)
        _track_usage(chat_id, res, think)
        msg = res["message"]
        tool_calls = msg.get("tool_calls") or []
        content = _clean_content(msg.get("content"))
        assistant: dict = {"role": "assistant", "content": content}
        if tool_calls:
            assistant["tool_calls"] = tool_calls
        messages.append(assistant)

        if not tool_calls:
            if content:
                return content
            reasoning = msg.get("reasoning_content") or ""
            log.warning(
                "[%d] ⚠️ Risposta vuota: finish=%s reasoning=%d car. token=%s — "
                "riprovo con contesto compattato e thinking off",
                chat_id, res["finish_reason"], len(reasoning), res["usage"],
            )
            compact = _compact_turn(messages, turn_start)
            res2 = await _call_llm(compact, [], think=False)
            _track_usage(chat_id, res2, False)
            content2 = _clean_content(res2["message"].get("content"))
            if content2:
                # la cronologia diventa quella compattata: evita di riempire di nuovo il contesto
                messages[:] = compact + [{"role": "assistant", "content": content2}]
                return content2
            log.error("[%d] ❌ Anche il retry è vuoto (finish=%s)", chat_id, res2["finish_reason"])
            messages.pop()  # non salvare un assistant vuoto
            return (
                "⚠️ Il modello non è riuscito a rispondere: probabilmente il contesto "
                f"({LLM_CTX} token) è troppo piccolo per questa richiesta. "
                "Prova /reset, chiedi un profilo alla volta, oppure avvia llama-server con -c 32768."
            )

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


async def _agent_ask(chat_id: int, question: str) -> tuple[str, list[str]]:
    """Risponde a `question`. Ritorna (risposta, avvisi da inviare dopo la risposta)."""
    notices: list[str] = []
    think = _thinking_on(chat_id)
    try:
        answer = await _agent_loop(chat_id, question, think)
    except ErroreContesto as e:
        log.warning("[%d] 🧹 %s — azzero la cronologia e riprovo", chat_id, e)
        _reset_history(chat_id)
        notices.append("🧹 Contesto pieno: ho azzerato la cronologia e ho riprovato.")
        answer = await _agent_loop(chat_id, question, think=False)

    used = ctx_used.get(chat_id, 0)
    if LLM_CTX and used >= CTX_RESET_RATIO * LLM_CTX:
        log.info("[%d] 🧹 Contesto al %d%% (≥ %d%%): cronologia azzerata",
                 chat_id, round(100 * used / LLM_CTX), round(100 * CTX_RESET_RATIO))
        _reset_history(chat_id)
        notices.append(
            f"🧹 Contesto al {round(100 * used / LLM_CTX)}%: ho azzerato la cronologia "
            "(la prossima domanda riparte da zero)."
        )
    return answer, notices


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
    _reset_history(cid)
    log.info("[%d] /start — cronologia azzerata", cid)
    await update.message.reply_text(
        "👋 Ciao! Sono il tuo assistente per i piani alimentari di Luca e Cecilia.\n\n"
        "Puoi chiedermi:\n"
        "• cosa mangio oggi?\n"
        "• la lista della spesa\n"
        "• le calorie di un pasto\n"
        "• modifiche al piano\n\n"
        "Usa /reset per azzerare la conversazione, /think on|off per il ragionamento."
    )


async def cmd_reset(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    if not _is_allowed(update):
        return
    cid = update.effective_chat.id
    _reset_history(cid)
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

    notices: list[str] = []
    try:
        answer, notices = await _agent_ask(cid, text)
    except ErroreLLM as e:
        log.error("[%d] LLM error: %s", cid, e)
        answer = f"❌ Errore LLM: {e}"
    except Exception as e:  # noqa: BLE001
        log.error("[%d] unexpected error: %s", cid, e, exc_info=True)
        answer = "❌ Errore interno. Riprova o usa /reset."

    if LOG_FULL or len(answer) <= 300:
        log.info("[%d] ai › %s", cid, answer)
    else:
        log.info("[%d] ai › %s… (+%d caratteri, inviati per intero)", cid, answer[:300], len(answer) - 300)

    # Telegram: max 4096 caratteri; splittiamo in chunk
    for chunk_start in range(0, len(answer), MAX_TG_MSG):
        await update.message.reply_text(answer[chunk_start : chunk_start + MAX_TG_MSG])
    for n in notices:
        await update.message.reply_text(n)


async def cmd_think(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    """/think → stato; /think on|off → attiva/disattiva il ragionamento per questa chat."""
    if not _is_allowed(update):
        return
    cid = update.effective_chat.id
    arg = (ctx.args[0].lower() if ctx.args else "")
    if arg in ("on", "si", "sì", "1"):
        thinking[cid] = True
    elif arg in ("off", "no", "0"):
        thinking[cid] = False
    elif arg:
        await update.message.reply_text("Uso: /think, /think on, /think off")
        return
    stato = "ON 🧠 (più lento, più accurato, usa più contesto)" if _thinking_on(cid) else "OFF ⚡ (veloce)"
    log.info("[%d] /think %s → %s", cid, arg or "(stato)", "on" if _thinking_on(cid) else "off")
    await update.message.reply_text(f"Thinking: {stato}")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
async def run() -> None:
    global _mcp_session, _http_client, LLM_CTX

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
                LLM_CTX = await fetch_ctx_size()
                log.info(
                    "🧠 Contesto LLM: %d token · reset automatico al %d%% · thinking default=%s · max tool=%d car.",
                    LLM_CTX, round(100 * CTX_RESET_RATIO), "on" if THINKING_DEFAULT else "off", MAX_TOOL_CHARS,
                )

                app = Application.builder().token(TELEGRAM_TOKEN).build()
                app.add_handler(CommandHandler("start", cmd_start))
                app.add_handler(CommandHandler("reset", cmd_reset))
                app.add_handler(CommandHandler("think", cmd_think))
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
