#!/usr/bin/env python3
"""Server MCP "Dieta Luca & Cecilia".

Espone 10 tool (in italiano) per consultare e modificare i piani alimentari.
La logica dei piani sta in ../telegram_agent/dieta_core.py (il bot Telegram è il componente
principale; questo server MCP è opzionale e la riusa).
Unica fonte di verità: ../data/plans.json, sovrascrivibile con DIETA_PLANS_PATH.

Avvio (stdio): python mcp_server/server.py
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Optional

from pydantic import BaseModel, Field

try:  # mcp >= 2.0
    from mcp.server.mcpserver import MCPServer as _Server
except ImportError:  # mcp 1.x
    from mcp.server.fastmcp import FastMCP as _Server

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "telegram_agent"))
from dieta_core import (  # noqa: E402
    ErroreDieta, _aggiorna_stagionalita, _aggiungi_nota_pasto, _confronta_oggi,
    _cosa_mangio_oggi, _get_profilo_info, _lista_spesa, _lista_spesa_comune, _menu_settimana,
    _modifica_pasto, _note_reflusso,
)


class Alimento(BaseModel):
    nome: str = Field(description="Nome dell'alimento, es. 'Pasta secca'")
    quantita: str = Field(description="Quantità con unità, es. '80 g' o '250 ml'")
    kcal: Optional[float] = Field(
        default=None,
        description="Calorie della porzione. Se omesse vengono calcolate dalla tabella valori energetici, se l'alimento è presente.",
    )


# --------------------------------------------------------------------------- server MCP
mcp = _Server(
    "dieta-luca-cecilia",
    instructions=(
        "Strumenti per i piani alimentari di Luca (~2000 kcal) e Cecilia (~1600 kcal). "
        "Rispondi sempre in italiano. Profili: 'luca', 'cecilia'. Pasti: colazione, spuntino_mattina, "
        "pranzo, spuntino_pomeriggio, cena. Domenica libera. Settimane A/B/C/D in rotazione nel mese (1° lunedì = A, poi B, C, D)."
    ),
)


def _esegui(fn, *args, **kwargs) -> str:
    try:
        return fn(*args, **kwargs)
    except ErroreDieta as e:
        return f"❌ {e}"


@mcp.tool()
def cosa_mangio_oggi(profilo: str) -> str:
    """Menu completo di oggi (data corrente, settimana A/B/C/D calcolata automaticamente) per 'luca' o 'cecilia', con grammi e kcal di ogni alimento."""
    return _esegui(_cosa_mangio_oggi, profilo)


@mcp.tool()
def lista_spesa(profilo: str, giorni: int = 7) -> str:
    """Lista della spesa di un profilo per i prossimi N giorni (da oggi incluso; default 7, massimo 14; domeniche escluse). Ingredienti aggregati senza duplicati; indica se l'alimento serve anche all'altro profilo."""
    return _esegui(_lista_spesa, profilo, giorni)


@mcp.tool()
def lista_spesa_comune(giorni: int = 7) -> str:
    """Lista della spesa unica per Luca e Cecilia per i prossimi N giorni (default 7, massimo 14). Per gli ingredienti in comune mostra il totale da comprare con la nota '(x entrambi)' e la ripartizione."""
    return _esegui(_lista_spesa_comune, giorni)


@mcp.tool()
def modifica_pasto(profilo: str, giorno: str, pasto: str, nuovo_contenuto: list[Alimento],
                   mese: Optional[str] = None, settimana: Optional[str] = None) -> str:
    """Sostituisce un pasto nel file data/plans.json e salva.
    giorno: 'oggi', 'domani', data 'AAAA-MM-GG' o nome del giorno ('lunedi'…'sabato', settimana corrente).
    pasto: colazione | spuntino_mattina | pranzo | spuntino_pomeriggio | cena.
    nuovo_contenuto: lista di {nome, quantita, kcal}; se kcal manca viene calcolata dalla tabella valori energetici.
    mese/settimana (opzionali): per modificare un giorno-tipo specifico, es. mese='dicembre', settimana='C'.
    Restituisce conferma e nuovo totale kcal del giorno."""
    return _esegui(_modifica_pasto, profilo, giorno, pasto, nuovo_contenuto, mese, settimana)


@mcp.tool()
def menu_settimana(profilo: str) -> str:
    """Menu completo della settimana corrente (lunedì–sabato) per il profilo, con totali kcal giornalieri e media settimanale."""
    return _esegui(_menu_settimana, profilo)


@mcp.tool()
def confronta_oggi() -> str:
    """Menu di oggi di Luca e Cecilia affiancati, con indicazione dei pasti con gli stessi ingredienti da cucinare insieme e le quantità totali."""
    return _esegui(_confronta_oggi)


@mcp.tool()
def note_reflusso(profilo: str = "luca") -> str:
    """Note sul reflusso del profilo (default 'luca'): consigli, alimenti da evitare o limitare, segnali d'allarme."""
    return _esegui(_note_reflusso, profilo)


@mcp.tool()
def aggiorna_stagionalita(mese: str, profilo: str = "luca") -> str:
    """Frutta e verdura di stagione per il mese indicato (nome, numero 1–12 o 'corrente'), come previste dal piano del profilo."""
    return _esegui(_aggiorna_stagionalita, mese, profilo)


@mcp.tool()
def aggiungi_nota_pasto(profilo: str, giorno: str, pasto: str, nota: str,
                        mese: Optional[str] = None, settimana: Optional[str] = None) -> str:
    """Aggiunge una nota testuale a un pasto (es. 'oggi ho mangiato fuori', 'ho saltato questo pasto') e la salva in data/plans.json nel campo 'note' del giorno.
    giorno: 'oggi', 'ieri', 'AAAA-MM-GG' o nome del giorno. pasto: colazione | spuntino_mattina | pranzo | spuntino_pomeriggio | cena."""
    return _esegui(_aggiungi_nota_pasto, profilo, giorno, pasto, nota, mese, settimana)


@mcp.tool()
def get_profilo_info(profilo: str) -> str:
    """Informazioni del profilo: obiettivo kcal, esclusioni, note generali e sintesi del piano."""
    return _esegui(_get_profilo_info, profilo)


if __name__ == "__main__":
    mcp.run()
