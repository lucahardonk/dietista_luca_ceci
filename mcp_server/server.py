#!/usr/bin/env python3
"""Server MCP "Dieta Luca & Cecilia".

Espone 10 tool (in italiano) per consultare e modificare i piani alimentari.
Unica fonte di verità: ../data/plans.json (relativo a questo file), sovrascrivibile
con la variabile d'ambiente DIETA_PLANS_PATH. Il file viene riletto a ogni chiamata,
quindi le modifiche fatte a mano sono subito visibili.

Avvio (stdio): python mcp_server/server.py
"""
from __future__ import annotations

import json
import os
import re
import tempfile
import unicodedata
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Optional

from pydantic import BaseModel, Field

try:  # mcp >= 2.0
    from mcp.server.mcpserver import MCPServer as _Server
except ImportError:  # mcp 1.x
    from mcp.server.fastmcp import FastMCP as _Server

try:
    from zoneinfo import ZoneInfo
except ImportError:  # pragma: no cover
    ZoneInfo = None

# --------------------------------------------------------------------------- costanti
PLANS_PATH = Path(os.environ.get("DIETA_PLANS_PATH") or Path(__file__).resolve().parent.parent / "data" / "plans.json")
TIMEZONE = os.environ.get("DIETA_TZ", "Europe/Rome")

MESI = ["gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio",
        "agosto", "settembre", "ottobre", "novembre", "dicembre"]
GIORNI = ["lunedi", "martedi", "mercoledi", "giovedi", "venerdi", "sabato", "domenica"]
GIORNI_LABEL = ["Lunedì", "Martedì", "Mercoledì", "Giovedì", "Venerdì", "Sabato", "Domenica"]
PASTI = ["colazione", "spuntino_mattina", "pranzo", "spuntino_pomeriggio", "cena"]
PASTI_LABEL = {"colazione": "Colazione", "spuntino_mattina": "Spuntino mattina", "pranzo": "Pranzo",
               "spuntino_pomeriggio": "Spuntino pomeriggio", "cena": "Cena"}
PASTI_ALIAS = {"spuntino": "spuntino_mattina", "merenda": "spuntino_pomeriggio", "pranzo": "pranzo",
               "cena": "cena", "colazione": "colazione"}
MAX_GIORNI_SPESA = 14


class ErroreDieta(ValueError):
    """Errore con messaggio in italiano da mostrare all'utente."""


class Alimento(BaseModel):
    nome: str = Field(description="Nome dell'alimento, es. 'Pasta secca'")
    quantita: str = Field(description="Quantità con unità, es. '80 g' o '250 ml'")
    kcal: Optional[float] = Field(
        default=None,
        description="Calorie della porzione. Se omesse vengono calcolate dalla tabella valori energetici, se l'alimento è presente.",
    )


# --------------------------------------------------------------------------- I/O
def carica() -> dict:
    try:
        return json.loads(PLANS_PATH.read_text(encoding="utf-8"))
    except FileNotFoundError as e:
        raise ErroreDieta(f"File dati non trovato: {PLANS_PATH}") from e
    except json.JSONDecodeError as e:
        raise ErroreDieta(f"Il file {PLANS_PATH.name} non è un JSON valido (riga {e.lineno}): correggerlo a mano.") from e


def salva(dati: dict) -> None:
    """Scrittura atomica: un file temporaneo sostituisce l'originale solo se completo."""
    fd, tmp = tempfile.mkstemp(dir=PLANS_PATH.parent, prefix=".plans-", suffix=".json")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(dati, f, ensure_ascii=False, indent=2)
            f.write("\n")
        os.replace(tmp, PLANS_PATH)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


# --------------------------------------------------------------------------- utilità
def _norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode()
    return re.sub(r"[\s\-]+", "_", s.strip().lower())


def oggi() -> date:
    if ZoneInfo:
        try:
            return datetime.now(ZoneInfo(TIMEZONE)).date()
        except Exception:
            pass
    return date.today()


def settimana_per_data(d: date) -> str:
    """Alternanza A–B–A–B per lunedì del mese: la settimana del 1° lunedì è A (stessa regola della webapp)."""
    lunedi = sum(1 for g in range(1, d.day + 1) if date(d.year, d.month, g).weekday() == 0)
    return "A" if (max(lunedi, 1) - 1) % 2 == 0 else "B"


def fmt_data(d: date) -> str:
    return f"{GIORNI_LABEL[d.weekday()]} {d.day} {MESI[d.month - 1]} {d.year}"


def parse_quantita(q) -> tuple[float, str]:
    m = re.match(r"^\s*(\d+(?:[.,]\d+)?)\s*(.*)$", str(q))
    return (float(m.group(1).replace(",", ".")), m.group(2).strip()) if m else (0.0, str(q))


def fmt_num(x: float) -> str:
    return str(int(x)) if float(x).is_integer() else f"{x:.1f}".replace(".", ",")


def fmt_kcal(x: float) -> str:
    return f"{round(x):,}".replace(",", ".")


def get_profilo(dati: dict, profilo: str) -> tuple[str, dict]:
    pid = _norm(profilo)
    profili = dati.get("profili", {})
    if pid not in profili:
        alias = {"ceci": "cecilia"}
        pid = alias.get(pid, pid)
    if pid not in profili:
        raise ErroreDieta(f"Profilo '{profilo}' non trovato. Profili disponibili: {', '.join(profili)}.")
    return pid, profili[pid]


def norm_pasto(pasto: str) -> str:
    p = _norm(pasto)
    p = PASTI_ALIAS.get(p, p)
    if p not in PASTI:
        raise ErroreDieta(f"Pasto '{pasto}' non valido. Usare uno tra: {', '.join(PASTI)}.")
    return p


def norm_mese(mese) -> str:
    s = _norm(str(mese))
    if s in ("oggi", "corrente", "questo_mese", ""):
        return MESI[oggi().month - 1]
    if s.isdigit() and 1 <= int(s) <= 12:
        return MESI[int(s) - 1]
    for m in MESI:
        if m == s or (len(s) >= 3 and m.startswith(s)):
            return m
    raise ErroreDieta(f"Mese '{mese}' non riconosciuto. Usare il nome (es. 'novembre') o il numero 1–12.")


def risolvi_data(giorno: str) -> date:
    """'oggi' | 'domani' | 'ieri' | 'AAAA-MM-GG' | nome del giorno (della settimana corrente)."""
    g = _norm(giorno)
    t = oggi()
    if g in ("oggi", ""):
        return t
    if g == "domani":
        return t + timedelta(days=1)
    if g == "ieri":
        return t - timedelta(days=1)
    try:
        return date.fromisoformat(str(giorno).strip())
    except ValueError:
        pass
    if g in GIORNI:
        return t - timedelta(days=t.weekday()) + timedelta(days=GIORNI.index(g))
    raise ErroreDieta(f"Giorno '{giorno}' non riconosciuto. Usare 'oggi', 'domani', una data 'AAAA-MM-GG' o un giorno (es. 'lunedi').")


def giorno_piano(prof: dict, d: date) -> Optional[dict]:
    """Restituisce il giorno-tipo del piano per la data (None se domenica libera)."""
    if d.weekday() == 6:
        return None
    mese, sett = MESI[d.month - 1], settimana_per_data(d)
    try:
        return prof["piani"][mese][sett][GIORNI[d.weekday()]]
    except KeyError as e:
        raise ErroreDieta(f"Nel file mancano i dati per {mese} settimana {sett} {GIORNI[d.weekday()]}.") from e


def kcal_pasto(items: list) -> float:
    return sum(float(it.get("kcal") or 0) for it in items)


def kcal_giorno(gp: dict) -> float:
    return sum(kcal_pasto(gp.get(p, [])) for p in PASTI)


def testo_pasto(gp: dict, pasto: str, indent: str = "") -> list[str]:
    items = gp.get(pasto, [])
    righe = [f"{indent}**{PASTI_LABEL[pasto]}** — {fmt_kcal(kcal_pasto(items))} kcal"]
    righe += [f"{indent}  - {it['nome']}: {it['quantita']} ({fmt_kcal(float(it.get('kcal') or 0))} kcal)" for it in items]
    for n in gp.get("note", {}).get(pasto, []):
        righe.append(f"{indent}  📝 Nota{(' del ' + n['data']) if isinstance(n, dict) and n.get('data') else ''}: "
                     f"{n['testo'] if isinstance(n, dict) else n}")
    return righe


def testo_giorno(prof: dict, d: date, titolo: bool = True) -> list[str]:
    righe = []
    if titolo:
        righe.append(f"### {prof['nome']} — {fmt_data(d)} (mese {MESI[d.month - 1]}, settimana {settimana_per_data(d)})")
    gp = giorno_piano(prof, d)
    if gp is None:
        righe.append("Domenica libera: calorie non predeterminate, nessun digiuno compensatorio.")
        return righe
    for p in PASTI:
        righe += testo_pasto(gp, p)
    tot = gp.get("totale_kcal", round(kcal_giorno(gp)))
    righe.append(f"**Totale giornata: circa {fmt_kcal(tot)} kcal** (obiettivo {fmt_kcal(prof['kcal_target'])} kcal)")
    return righe


def giorni_periodo(giorni: int) -> list[date]:
    if not isinstance(giorni, int) or giorni < 1:
        raise ErroreDieta("Il numero di giorni deve essere un intero ≥ 1.")
    giorni = min(giorni, MAX_GIORNI_SPESA)
    t = oggi()
    return [t + timedelta(days=i) for i in range(giorni)]


def aggrega(prof: dict, date_: list[date]) -> dict[tuple[str, str], float]:
    tot: dict[tuple[str, str], float] = {}
    for d in date_:
        gp = giorno_piano(prof, d)
        if gp is None:
            continue
        for p in PASTI:
            for it in gp.get(p, []):
                q, u = parse_quantita(it["quantita"])
                tot[(it["nome"], u)] = tot.get((it["nome"], u), 0) + q
    return tot


def intestazione_periodo(date_: list[date]) -> str:
    dom = sum(1 for d in date_ if d.weekday() == 6)
    s = f"dal {fmt_data(date_[0])} al {fmt_data(date_[-1])} ({len(date_)} giorni"
    return s + (f", di cui {dom} domenica/e libera/e esclusa/e)" if dom else ")")


def calcola_kcal(prof: dict, nome: str, quantita: str) -> Optional[float]:
    tab = prof.get("info", {}).get("valori_energetici_kcal_100g", {})
    per100 = tab.get(nome)
    if per100 is None:
        low = {k.lower(): v for k, v in tab.items()}
        per100 = low.get(nome.lower())
    if per100 is None:
        return None
    q, _ = parse_quantita(quantita)
    return round(per100 * q / 100, 1)


def trova_giorno_modificabile(prof: dict, giorno: str, mese: Optional[str], settimana: Optional[str]):
    """Restituisce (dizionario del giorno-tipo, descrizione) per modifiche e note."""
    if mese or settimana:
        g = _norm(giorno)
        if g not in GIORNI[:6]:
            d = risolvi_data(giorno)
            g = GIORNI[d.weekday()]
            mese = mese or MESI[d.month - 1]
            settimana = settimana or settimana_per_data(d)
        else:
            d = oggi()
            mese = mese or MESI[d.month - 1]
            settimana = settimana or settimana_per_data(d)
        mk, sk = norm_mese(mese), str(settimana).strip().upper()
        if sk not in ("A", "B"):
            raise ErroreDieta("La settimana deve essere 'A' o 'B'.")
        if g == "domenica":
            raise ErroreDieta("La domenica è libera: non ci sono pasti da modificare.")
        return prof["piani"][mk][sk][g], f"{GIORNI_LABEL[GIORNI.index(g)]}, {mk} settimana {sk}"
    d = risolvi_data(giorno)
    gp = giorno_piano(prof, d)
    if gp is None:
        raise ErroreDieta(f"{fmt_data(d)} è domenica, giorno libero: non ci sono pasti da modificare.")
    return gp, f"{fmt_data(d)} → {GIORNI_LABEL[d.weekday()]}, {MESI[d.month - 1]} settimana {settimana_per_data(d)}"


# --------------------------------------------------------------------------- logica dei tool
def _cosa_mangio_oggi(profilo: str) -> str:
    dati = carica()
    _, prof = get_profilo(dati, profilo)
    return "\n".join(testo_giorno(prof, oggi()))


def _lista_spesa(profilo: str, giorni: int = 7) -> str:
    dati = carica()
    pid, prof = get_profilo(dati, profilo)
    date_ = giorni_periodo(giorni)
    mia = aggrega(prof, date_)
    altri = {k: (v["nome"], aggrega(v, date_)) for k, v in dati["profili"].items() if k != pid}
    righe = [f"### Lista spesa di {prof['nome']}", intestazione_periodo(date_)]
    if giorni > MAX_GIORNI_SPESA:
        righe.append(f"(Richiesti {giorni} giorni: limitato al massimo di {MAX_GIORNI_SPESA}.)")
    if not mia:
        righe.append("Nessun pasto previsto nel periodo.")
        return "\n".join(righe)
    righe.append("Pesi netti (parte edibile, legumi cotti scolati): considerare scarti e confezioni.")
    for (nome, u), q in sorted(mia.items()):
        extra = [f"{n_altro} {fmt_num(agg[(nome, u)])} {u}" for n_altro, agg in altri.values() if (nome, u) in agg]
        nota = f" — ✓ anche nella lista di {', '.join(extra)}" if extra else ""
        righe.append(f"- {nome}: {fmt_num(q)} {u}{nota}")
    return "\n".join(righe)


def _lista_spesa_comune(giorni: int = 7) -> str:
    dati = carica()
    date_ = giorni_periodo(giorni)
    per_prof = {v["nome"]: aggrega(v, date_) for v in dati["profili"].values()}
    chiavi = sorted({k for agg in per_prof.values() for k in agg})
    righe = ["### Lista spesa comune (" + " + ".join(per_prof) + ")", intestazione_periodo(date_)]
    if giorni > MAX_GIORNI_SPESA:
        righe.append(f"(Richiesti {giorni} giorni: limitato al massimo di {MAX_GIORNI_SPESA}.)")
    if not chiavi:
        righe.append("Nessun pasto previsto nel periodo.")
        return "\n".join(righe)
    righe.append("Quantità da acquistare = somma delle porzioni di entrambi (ognuno mangia la propria). Pesi netti.")
    for nome, u in chiavi:
        parti = {n: agg[(nome, u)] for n, agg in per_prof.items() if (nome, u) in agg}
        tot = sum(parti.values())
        if len(parti) > 1:
            dettaglio = " + ".join(f"{n} {fmt_num(q)}" for n, q in parti.items())
            righe.append(f"- {nome}: {fmt_num(tot)} {u} (x entrambi: {dettaglio} {u})")
        else:
            (n, _), = parti.items()
            righe.append(f"- {nome}: {fmt_num(tot)} {u} (solo {n})")
    return "\n".join(righe)


def _modifica_pasto(profilo: str, giorno: str, pasto: str, nuovo_contenuto: list,
                    mese: Optional[str] = None, settimana: Optional[str] = None) -> str:
    dati = carica()
    _, prof = get_profilo(dati, profilo)
    p = norm_pasto(pasto)
    if not isinstance(nuovo_contenuto, list) or not nuovo_contenuto:
        raise ErroreDieta("'nuovo_contenuto' deve essere una lista non vuota di alimenti {nome, quantita, kcal}.")
    nuovi = []
    for i, raw in enumerate(nuovo_contenuto, 1):
        it = raw.model_dump() if isinstance(raw, BaseModel) else dict(raw)
        nome, quantita = str(it.get("nome", "")).strip(), str(it.get("quantita", "")).strip()
        if not nome or not quantita:
            raise ErroreDieta(f"Alimento n. {i}: servono 'nome' e 'quantita'.")
        kcal = it.get("kcal")
        if kcal is None:
            kcal = calcola_kcal(prof, nome, quantita)
            if kcal is None:
                raise ErroreDieta(f"Alimento '{nome}': kcal non indicate e alimento assente dalla tabella dei valori energetici. Indicare 'kcal'.")
        try:
            kcal = float(kcal)
        except (TypeError, ValueError) as e:
            raise ErroreDieta(f"Alimento '{nome}': kcal non numeriche ({kcal!r}).") from e
        if kcal < 0:
            raise ErroreDieta(f"Alimento '{nome}': kcal negative non ammesse.")
        nuovi.append({"nome": nome, "quantita": quantita, "kcal": int(kcal) if kcal.is_integer() else round(kcal, 1)})

    gp, descr = trova_giorno_modificabile(prof, giorno, mese, settimana)
    vecchio_pasto, vecchio_tot = kcal_pasto(gp.get(p, [])), gp.get("totale_kcal", round(kcal_giorno(gp)))
    gp[p] = nuovi
    gp["totale_kcal"] = round(kcal_giorno(gp))
    salva(dati)
    righe = [f"✅ Pasto aggiornato — {PASTI_LABEL[p]} di {prof['nome']} ({descr}).",
             *testo_pasto(gp, p),
             f"Pasto: {fmt_kcal(vecchio_pasto)} → {fmt_kcal(kcal_pasto(nuovi))} kcal.",
             f"**Nuovo totale giornata: {fmt_kcal(gp['totale_kcal'])} kcal** (prima {fmt_kcal(vecchio_tot)}; obiettivo {fmt_kcal(prof['kcal_target'])}).",
             "Nota: la modifica vale per questo giorno-tipo, quindi per tutte le settimane dello stesso mese che usano la stessa settimana (A o B).",
             f"Salvato in {PLANS_PATH.name}. Riavviare/ricaricare la webapp per vederlo."]
    return "\n".join(righe)


def _menu_settimana(profilo: str) -> str:
    dati = carica()
    _, prof = get_profilo(dati, profilo)
    t = oggi()
    lun = t - timedelta(days=t.weekday())
    righe = [f"## Menu della settimana di {prof['nome']} — da {fmt_data(lun)} a {fmt_data(lun + timedelta(days=5))}"]
    totali = []
    for i in range(6):
        d = lun + timedelta(days=i)
        righe.append("")
        righe += testo_giorno(prof, d)
        gp = giorno_piano(prof, d)
        totali.append((d, gp.get("totale_kcal", round(kcal_giorno(gp)))))
    righe += ["", "### Riepilogo kcal"]
    righe += [f"- {fmt_data(d)}: {fmt_kcal(k)} kcal" for d, k in totali]
    media = sum(k for _, k in totali) / len(totali)
    righe.append(f"**Media lunedì–sabato: {fmt_kcal(media)} kcal/giorno** (obiettivo {fmt_kcal(prof['kcal_target'])}). Domenica libera.")
    return "\n".join(righe)


def _confronta_oggi() -> str:
    dati = carica()
    t = oggi()
    profili = list(dati["profili"].values())
    righe = [f"## Confronto menu — {fmt_data(t)} (mese {MESI[t.month - 1]}, settimana {settimana_per_data(t)})"]
    if t.weekday() == 6:
        righe.append("Oggi è domenica: giorno libero per entrambi.")
        return "\n".join(righe)
    giorni = [(p, giorno_piano(p, t)) for p in profili]
    righe.append(" | ".join(f"{p['nome']}: circa {fmt_kcal(g.get('totale_kcal', round(kcal_giorno(g))))} kcal" for p, g in giorni))
    for pasto in PASTI:
        righe += ["", f"### {PASTI_LABEL[pasto]}"]
        for p, g in giorni:
            items = g.get(pasto, [])
            righe.append(f"- **{p['nome']}** ({fmt_kcal(kcal_pasto(items))} kcal): "
                         + "; ".join(f"{it['nome']} {it['quantita']}" for it in items))
        insiemi = [{it["nome"] for it in g.get(pasto, [])} for _, g in giorni]
        comuni = set.intersection(*insiemi) if insiemi else set()
        if comuni and all(s == insiemi[0] for s in insiemi):
            tot = {}
            for _, g in giorni:
                for it in g.get(pasto, []):
                    q, u = parse_quantita(it["quantita"])
                    tot[(it["nome"], u)] = tot.get((it["nome"], u), 0) + q
            righe.append("👩‍🍳 Stessi ingredienti: si può cucinare insieme e poi dividere le porzioni. Da preparare in totale: "
                         + "; ".join(f"{n} {fmt_num(q)} {u}" for (n, u), q in tot.items()))
        elif comuni:
            righe.append("Ingredienti in comune: " + ", ".join(sorted(comuni)) + " (il resto è diverso).")
        else:
            righe.append("Pasti diversi: da preparare separatamente.")
    return "\n".join(righe)


def _note_reflusso(profilo: str = "luca") -> str:
    dati = carica()
    _, prof = get_profilo(dati, profilo)
    righe = [f"### Reflusso — {prof['nome']}", f"**Note del profilo:** {prof.get('note') or '—'}"]
    sezioni = [s for s in prof.get("info", {}).get("sezioni", []) if "reflusso" in s.get("titolo", "").lower()]
    for s in sezioni:
        righe += ["", f"**{s['titolo']}**", *s["paragrafi"]]
    if not sezioni:
        righe.append("Nessuna sezione sul reflusso presente nel piano di questo profilo.")
    righe.append("\nIndicazioni non cliniche: con sintomi frequenti o importanti consultare il medico.")
    return "\n".join(righe)


def _aggiorna_stagionalita(mese: str, profilo: str = "luca") -> str:
    dati = carica()
    _, prof = get_profilo(dati, profilo)
    mk = norm_mese(mese)
    s = prof.get("stagionalita", {}).get(mk)
    if not s:
        raise ErroreDieta(f"Stagionalità di {mk} non presente per {prof['nome']}.")
    righe = [f"### Frutta e verdura di stagione — {mk} (piano di {prof['nome']})",
             f"- **Verdura:** {', '.join(s.get('verdura', [])) or '—'}",
             f"- **Frutta:** {', '.join(s.get('frutta', [])) or '—'}"]
    sez = next((x for x in prof.get("info", {}).get("sezioni", []) if x.get("titolo", "").lower().startswith("stagionalit")), None)
    if sez:
        righe += ["", f"**{sez['titolo']}**", *sez["paragrafi"]]
    return "\n".join(righe)


def _aggiungi_nota_pasto(profilo: str, giorno: str, pasto: str, nota: str,
                         mese: Optional[str] = None, settimana: Optional[str] = None) -> str:
    nota = str(nota or "").strip()
    if not nota:
        raise ErroreDieta("La nota è vuota.")
    dati = carica()
    _, prof = get_profilo(dati, profilo)
    p = norm_pasto(pasto)
    gp, descr = trova_giorno_modificabile(prof, giorno, mese, settimana)
    data_nota = risolvi_data(giorno).isoformat() if not (mese or settimana) else oggi().isoformat()
    gp.setdefault("note", {}).setdefault(p, []).append({"data": data_nota, "testo": nota})
    salva(dati)
    return (f"📝 Nota aggiunta a {PASTI_LABEL[p].lower()} di {prof['nome']} ({descr}): \"{nota}\" [data {data_nota}].\n"
            f"Note presenti per questo pasto: {len(gp['note'][p])}. Salvato in {PLANS_PATH.name}.")


def _get_profilo_info(profilo: str) -> str:
    dati = carica()
    pid, prof = get_profilo(dati, profilo)
    info = prof.get("info", {})
    righe = [f"### Profilo {prof['nome']} ({pid})",
             f"- **Obiettivo calorico:** {fmt_kcal(prof['kcal_target'])} kcal/giorno (lunedì–sabato; domenica libera)",
             f"- **Esclusioni:** {', '.join(prof.get('esclusioni') or []) or 'nessuna indicata'}",
             f"- **Note:** {prof.get('note') or '—'}"]
    if info.get("titolo"):
        righe.append(f"- **Piano:** {info['titolo']}")
    righe += [f"- {s}" for s in info.get("sintesi", [])]
    t = oggi()
    righe.append(f"- **Oggi:** {fmt_data(t)}, mese {MESI[t.month - 1]}, settimana {settimana_per_data(t)}")
    return "\n".join(righe)


# --------------------------------------------------------------------------- server MCP
mcp = _Server(
    "dieta-luca-cecilia",
    instructions=(
        "Strumenti per i piani alimentari di Luca (~2000 kcal) e Cecilia (~1600 kcal). "
        "Rispondi sempre in italiano. Profili: 'luca', 'cecilia'. Pasti: colazione, spuntino_mattina, "
        "pranzo, spuntino_pomeriggio, cena. Domenica libera. Settimane A/B alternate nel mese."
    ),
)


def _esegui(fn, *args, **kwargs) -> str:
    try:
        return fn(*args, **kwargs)
    except ErroreDieta as e:
        return f"❌ {e}"


@mcp.tool()
def cosa_mangio_oggi(profilo: str) -> str:
    """Menu completo di oggi (data corrente, settimana A/B calcolata automaticamente) per 'luca' o 'cecilia', con grammi e kcal di ogni alimento."""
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
    mese/settimana (opzionali): per modificare un giorno-tipo specifico, es. mese='dicembre', settimana='B'.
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
