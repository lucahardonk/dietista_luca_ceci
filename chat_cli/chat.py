#!/usr/bin/env python3
"""Chat da terminale: collega un LLM OpenAI-compatibile (llama-server) ai tool MCP della dieta.

Avvio consigliato (senza venv):
    uv run --no-project --with "mcp>=1.0.0" --with httpx python chat_cli/chat.py
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from datetime import datetime
from pathlib import Path

import httpx
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

try:
    from zoneinfo import ZoneInfo
except ImportError:  # pragma: no cover
    ZoneInfo = None

SERVER_PATH = Path(__file__).resolve().parent.parent / "mcp_server" / "server.py"
DEFAULT_URL = os.environ.get("LLM_URL", "http://192.168.1.35:8081/v1")
DEFAULT_MODEL = os.environ.get("LLM_MODEL", "gemma")
MAX_TOOL_ROUNDS = 5
MAX_TOOL_CHARS = 6000
MAX_HISTORY = 10  # messaggi oltre al system prompt

GIORNI = ["lunedì", "martedì", "mercoledì", "giovedì", "venerdì", "sabato", "domenica"]
MESI = ["gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio",
        "agosto", "settembre", "ottobre", "novembre", "dicembre"]


class ErroreLLM(Exception):
    pass


def system_prompt() -> str:
    now = datetime.now(ZoneInfo("Europe/Rome")) if ZoneInfo else datetime.now()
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


def schema_of(tool) -> dict:
    schema = getattr(tool, "input_schema", None) or getattr(tool, "inputSchema", None)
    return schema or {"type": "object", "properties": {}}


def to_openai_tools(tools) -> list[dict]:
    return [{
        "type": "function",
        "function": {"name": t.name, "description": t.description or "", "parameters": schema_of(t)},
    } for t in tools]


def parse_args_json(raw) -> dict:
    if raw is None or raw == "":
        return {}
    if isinstance(raw, dict):
        return raw
    try:
        val = json.loads(raw)
    except (TypeError, json.JSONDecodeError) as e:
        raise ValueError(f"argomenti non validi ({e}): {raw!r}")
    if not isinstance(val, dict):
        raise ValueError(f"gli argomenti devono essere un oggetto JSON: {raw!r}")
    return val


def tool_result_text(result) -> str:
    parts = []
    for c in getattr(result, "content", None) or []:
        text = getattr(c, "text", None)
        parts.append(text if text is not None else str(c))
    text = "\n".join(parts).strip() or "(nessun output)"
    if getattr(result, "is_error", False) or getattr(result, "isError", False):
        text = "❌ Errore del tool: " + text
    if len(text) > MAX_TOOL_CHARS:
        text = text[:MAX_TOOL_CHARS] + f"\n[... risultato troncato a {MAX_TOOL_CHARS} caratteri per il contesto limitato]"
    return text


def trim_history(messages: list[dict]) -> list[dict]:
    """Tiene system + ultimi MAX_HISTORY messaggi, senza iniziare da un messaggio 'tool' orfano."""
    system, rest = messages[0], messages[1:]
    if len(rest) <= MAX_HISTORY:
        return messages
    rest = rest[-MAX_HISTORY:]
    while rest and rest[0].get("role") != "user":
        rest.pop(0)
    return [system] + rest


async def call_llm(client: httpx.AsyncClient, args, messages, tools) -> dict:
    url = args.url.rstrip("/") + "/chat/completions"
    payload = {"model": args.model, "messages": messages, "tools": tools,
               "tool_choice": "auto", "temperature": args.temperature}
    try:
        r = await client.post(url, json=payload)
    except httpx.HTTPError as e:
        raise ErroreLLM(
            f"Impossibile contattare il modello su {url}: {e.__class__.__name__}: {e}\n"
            f"   Verifica che llama-server sia avviato: curl {args.url.rstrip('/')}/models"
        )
    if r.status_code != 200:
        raise ErroreLLM(f"Il modello ha risposto con HTTP {r.status_code}: {r.text[:500]}")
    try:
        return r.json()["choices"][0]["message"]
    except (ValueError, KeyError, IndexError):
        raise ErroreLLM(f"Risposta inattesa dal modello: {r.text[:500]}")


async def ask(session: ClientSession, client: httpx.AsyncClient, args, messages, tools, question: str) -> str:
    messages.append({"role": "user", "content": question})
    messages[:] = trim_history(messages)
    for _ in range(MAX_TOOL_ROUNDS + 1):
        msg = await call_llm(client, args, messages, tools)
        tool_calls = msg.get("tool_calls") or []
        assistant = {"role": "assistant", "content": msg.get("content") or ""}
        if tool_calls:
            assistant["tool_calls"] = tool_calls
        messages.append(assistant)
        if not tool_calls:
            return (msg.get("content") or "").strip() or "(risposta vuota)"
        for i, tc in enumerate(tool_calls):
            fn = tc.get("function", {})
            name = fn.get("name", "?")
            call_id = tc.get("id") or f"call_{i}"
            tc.setdefault("id", call_id)
            try:
                arguments = parse_args_json(fn.get("arguments"))
                print(f"  🔧 {name}({json.dumps(arguments, ensure_ascii=False)})", flush=True)
                result = tool_result_text(await session.call_tool(name, arguments))
            except Exception as e:  # noqa: BLE001 - l'errore va restituito al modello
                result = f"❌ Errore nell'esecuzione di {name}: {e}"
                print(f"  {result}", flush=True)
            messages.append({"role": "tool", "tool_call_id": call_id, "name": name, "content": result})
    return "⚠️ Troppe chiamate ai tool consecutive: interrotto. Prova a riformulare la domanda."


def print_tools(tools) -> None:
    print(f"🧰 {len(tools)} tool disponibili dal server MCP:")
    for t in tools:
        params = ", ".join(schema_of(t).get("properties", {}).keys())
        print(f"   • {t.name}({params})")


async def main() -> int:
    p = argparse.ArgumentParser(description="Chat da terminale con i tool MCP della dieta di Luca e Cecilia.")
    p.add_argument("--url", default=DEFAULT_URL, help=f"URL base API OpenAI-compatibile (default {DEFAULT_URL}, env LLM_URL)")
    p.add_argument("--model", default=DEFAULT_MODEL, help="nome modello (llama-server lo ignora; env LLM_MODEL)")
    p.add_argument("--temperature", type=float, default=0.3)
    p.add_argument("--tools", action="store_true", help="mostra lo schema dei tool ed esce (non contatta il modello)")
    p.add_argument("-q", "--domanda", help="fa una singola domanda ed esce")
    args = p.parse_args()

    params = StdioServerParameters(command=sys.executable, args=[str(SERVER_PATH)])
    async with stdio_client(params) as (r, w):
        async with ClientSession(r, w) as session:
            await session.initialize()
            mcp_tools = (await session.list_tools()).tools
            tools = to_openai_tools(mcp_tools)

            if args.tools:
                print(json.dumps(tools, ensure_ascii=False, indent=1))
                return 0

            messages = [{"role": "system", "content": system_prompt()}]
            async with httpx.AsyncClient(timeout=httpx.Timeout(300.0, connect=10.0)) as client:
                if args.domanda:
                    try:
                        print(await ask(session, client, args, messages, tools, args.domanda))
                    except ErroreLLM as e:
                        print(f"❌ {e}", file=sys.stderr)
                        return 1
                    return 0

                print_tools(mcp_tools)
                print(f"🤖 Modello: {args.url}")
                print("Scrivi una domanda (es. 'cosa mangio oggi?'). Comandi: /tool, /reset, /esci\n")
                while True:
                    try:
                        q = (await asyncio.to_thread(input, "tu › ")).strip()
                    except (EOFError, KeyboardInterrupt):
                        print("\nCiao!")
                        return 0
                    if not q:
                        continue
                    if q in ("/esci", "/exit", "/quit"):
                        print("Ciao!")
                        return 0
                    if q == "/reset":
                        messages = [{"role": "system", "content": system_prompt()}]
                        print("🧹 Cronologia azzerata.\n")
                        continue
                    if q == "/tool":
                        print_tools(mcp_tools)
                        continue
                    try:
                        answer = await ask(session, client, args, messages, tools, q)
                        print(f"\nai › {answer}\n")
                    except ErroreLLM as e:
                        messages[:] = messages[:1]  # cronologia ripulita: evita stati incoerenti
                        print(f"❌ {e}\n")


if __name__ == "__main__":
    try:
        sys.exit(asyncio.run(main()))
    except KeyboardInterrupt:
        print("\nCiao!")
