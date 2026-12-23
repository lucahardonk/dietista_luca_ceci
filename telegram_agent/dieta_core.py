#!/usr/bin/env python3
"""Logica condivisa dei piani alimentari (senza dipendenze esterne).

Usata dal bot Telegram (e, opzionalmente, dal vecchio server MCP). Unica fonte di verità:
../data/plans.json (sovrascrivibile con DIETA_PLANS_PATH), riletto a ogni chiamata.
Le ricette stanno in plans.json → note.ricette (sola lettura).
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
SETTIMANE = ["A", "B", "C", "D"]  # rotazione A-B-C-D per lunedi del mese


class ErroreDieta(ValueError):
    """Errore con messaggio in italiano da mostrare all'utente."""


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
    """Rotazione A–B–C–D per lunedì del mese: la settimana del 1° lunedì è A (stessa regola della webapp).
    Se un mese ha 5 lunedì, la quinta settimana ricomincia da A."""
    lunedi = sum(1 for g in range(1, d.day + 1) if date(d.year, d.month, g).weekday() == 0)
    return SETTIMANE[(max(lunedi, 1) - 1) % len(SETTIMANE)]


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


def _kcal_num(v) -> float:
    try:
        return float(v or 0)
    except (TypeError, ValueError):
        return 0.0


def items_pasto(gp: dict, pasto: str) -> list[dict]:
    """Pasto normalizzato come lista di {nome, quantita, kcal}.

    Accetta: lista di {nome, quantita, kcal} (formato originale), dict {ricetta, kcal}
    (piatto unico), lista mista o stringa. Elementi non riconosciuti e chiavi sconosciute
    vengono ignorati. Non modifica i dati originali.
    """
    raw = gp.get(pasto) if isinstance(gp, dict) else None
    if raw is None:
        return []
    out = []
    for it in raw if isinstance(raw, list) else [raw]:
        if isinstance(it, str) and it.strip():
            out.append({"nome": it.strip(), "quantita": "", "kcal": 0.0})
        elif isinstance(it, dict):
            if it.get("ricetta"):
                out.append({"nome": f"🍳 {it['ricetta']}", "quantita": "1 porzione", "kcal": _kcal_num(it.get("kcal")), "ricetta": True})
            elif it.get("nome"):
                out.append({"nome": str(it["nome"]), "quantita": str(it.get("quantita") or ""), "kcal": _kcal_num(it.get("kcal")),
                            "grammi": _kcal_num(it.get("grammi")) or None})
    return out


def note_pasto(gp: dict, pasto: str) -> list:
    note = gp.get("note") if isinstance(gp, dict) else None
    lst = note.get(pasto, []) if isinstance(note, dict) else []
    return lst if isinstance(lst, list) else [lst]


def kcal_pasto(items: list) -> float:
    return sum(_kcal_num(it.get("kcal")) for it in items if isinstance(it, dict))


def kcal_giorno(gp: dict) -> float:
    return sum(kcal_pasto(items_pasto(gp, p)) for p in PASTI)


def testo_pasto(gp: dict, pasto: str, indent: str = "") -> list[str]:
    items = items_pasto(gp, pasto)
    righe = [f"{indent}**{PASTI_LABEL[pasto]}** — {fmt_kcal(kcal_pasto(items))} kcal"]
    righe += [f"{indent}  - {it['nome']}: {it['quantita']} ({fmt_kcal(float(it.get('kcal') or 0))} kcal)" for it in items]
    for n in note_pasto(gp, pasto):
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
            for it in items_pasto(gp, p):
                q, u = parse_quantita(it["quantita"])
                tot[(it["nome"], u)] = tot.get((it["nome"], u), 0) + q
    return tot


def intestazione_periodo(date_: list[date]) -> str:
    dom = sum(1 for d in date_ if d.weekday() == 6)
    s = f"dal {fmt_data(date_[0])} al {fmt_data(date_[-1])} ({len(date_)} giorni"
    return s + (f", di cui {dom} domenica/e libera/e esclusa/e)" if dom else ")")


def calcola_grammi(prof: dict, nome: str, kcal: float) -> Optional[float]:
    """Grammi corrispondenti a `kcal` per un alimento: grammi = kcal / (kcal per 100 g / 100).

    La conversione calorie->grammi non e' universale: dipende dall'alimento
    (densita' energetica). I valori kcal/100 g della tabella derivano a loro
    volta dai fattori di conversione energetica dei macronutrienti
    (proteine 4, carboidrati 4, grassi 9, alcol 7, fibra 2 kcal/g; fattori
    Atwater generali, FAO Food and Nutrition Paper 77; Reg. UE 1169/2011).
    Restituisce None se l'alimento non e' in tabella.
    """
    tab = prof.get("info", {}).get("valori_energetici_kcal_100g", {})
    per100 = tab.get(nome)
    if per100 is None:
        low = {k.lower(): v for k, v in tab.items()}
        per100 = low.get(nome.lower())
    if not per100:
        return None
    return round(kcal / (per100 / 100))


def grammi_pasto(items: list) -> float:
    """Peso totale (g) degli alimenti solidi del pasto; i liquidi in ml sono esclusi."""
    tot = 0.0
    for it in items:
        if not isinstance(it, dict):
            continue
        if it.get("grammi"):
            tot += float(it["grammi"])
        else:
            q, u = parse_quantita(it.get("quantita", ""))
            if u == "g":
                tot += q
    return tot


def grammi_giorno(gp: dict) -> float:
    return sum(grammi_pasto(items_pasto(gp, p)) for p in PASTI)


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
        if sk not in SETTIMANE:
            raise ErroreDieta("La settimana deve essere 'A', 'B', 'C' o 'D'.")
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
        it = raw.model_dump() if hasattr(raw, "model_dump") else dict(raw)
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
        nuovo = {"nome": nome, "quantita": quantita, "kcal": int(kcal) if kcal.is_integer() else round(kcal, 1)}
        if parse_quantita(quantita)[1] == "g":
            g = calcola_grammi(prof, nome, kcal)
            if g is not None:
                nuovo["grammi"] = int(g)
        nuovi.append(nuovo)

    gp, descr = trova_giorno_modificabile(prof, giorno, mese, settimana)
    vecchio_pasto, vecchio_tot = kcal_pasto(items_pasto(gp, p)), gp.get("totale_kcal", round(kcal_giorno(gp)))
    gp[p] = nuovi
    gp["totale_kcal"] = round(kcal_giorno(gp))
    salva(dati)
    righe = [f"✅ Pasto aggiornato — {PASTI_LABEL[p]} di {prof['nome']} ({descr}).",
             *testo_pasto(gp, p),
             f"Pasto: {fmt_kcal(vecchio_pasto)} → {fmt_kcal(kcal_pasto(nuovi))} kcal.",
             f"**Nuovo totale giornata: {fmt_kcal(gp['totale_kcal'])} kcal** (prima {fmt_kcal(vecchio_tot)}; obiettivo {fmt_kcal(prof['kcal_target'])}).",
             "Nota: la modifica vale per questo giorno-tipo, quindi per tutte le settimane dello stesso mese che usano la stessa settimana (A, B, C o D).",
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
            items = items_pasto(g, pasto)
            righe.append(f"- **{p['nome']}** ({fmt_kcal(kcal_pasto(items))} kcal): "
                         + "; ".join(f"{it['nome']} {it['quantita']}" for it in items))
        insiemi = [{it["nome"] for it in items_pasto(g, pasto)} for _, g in giorni]
        comuni = set.intersection(*insiemi) if insiemi else set()
        if comuni and all(s == insiemi[0] for s in insiemi):
            tot = {}
            for _, g in giorni:
                for it in items_pasto(g, pasto):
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


# --------------------------------------------------------------------------- note per migliorare il piano
NOTE_COMMENTO = (
    "Note raccolte (es. da Telegram con /note) per migliorare il piano; l'ultima aggiunta è in fondo. "
    "Chi aggiorna il piano: se vuoi, implementa quello che c'è scritto, poi ripulisci 'elenco' "
    "(lascialo vuoto: []) tenendo questo commento."
)


def sezione_note(dati: dict) -> dict:
    """Restituisce (creandola se manca) la sezione radice 'note' = {_commento, elenco}."""
    sez = dati.get("note")
    if not isinstance(sez, dict):
        sez = {}
    sez.setdefault("_commento", NOTE_COMMENTO)
    if not isinstance(sez.get("elenco"), list):
        sez["elenco"] = []
    dati["note"] = sez
    return sez


def leggi_note() -> list[dict]:
    return list(sezione_note(carica())["elenco"])


def aggiungi_nota(testo: str, autore: str = "") -> dict:
    """Aggiunge una nota in fondo a note.elenco e salva. Restituisce la nota salvata."""
    testo = str(testo or "").strip()
    if not testo:
        raise ErroreDieta("La nota è vuota.")
    if len(testo) > 2000:
        raise ErroreDieta("Nota troppo lunga (massimo 2000 caratteri).")
    dati = carica()
    ora = datetime.now(ZoneInfo(TIMEZONE)) if ZoneInfo else datetime.now()
    nota = {"data": ora.strftime("%Y-%m-%d %H:%M"), "autore": str(autore or "").strip() or "?", "testo": testo}
    sezione_note(dati)["elenco"].append(nota)
    salva(dati)
    return nota


# --------------------------------------------------------------------------- ricette (plans.json → note.ricette)
NESSUNA_RICETTA = "📖 Nessuna ricetta presente. Aggiungile in data/plans.json, sezione note → ricette."


def sezione_ricette(dati: dict) -> list:
    """Restituisce (creandola se manca) la lista note.ricette di plans.json."""
    sez = sezione_note(dati)
    if not isinstance(sez.get("ricette"), list):
        sez["ricette"] = []
    return sez["ricette"]


def leggi_ricette() -> list[dict]:
    """Ricette da plans.json (rilette a ogni chiamata); lista vuota se mancano."""
    return [r for r in sezione_ricette(carica()) if isinstance(r, dict)]


def kcal_ricetta(r: dict) -> float:
    """Somma delle kcal degli ingredienti."""
    return sum(float(i.get("kcal") or 0) for i in r.get("ingredienti", []) if isinstance(i, dict))


def trova_ricetta(query: str, ricette: Optional[list[dict]] = None) -> Optional[dict]:
    """Per numero (posizione nell'elenco, da 1) o per parte del titolo (senza accenti/maiuscole)."""
    ricette = leggi_ricette() if ricette is None else ricette
    q = str(query).strip()
    if not q:
        return None
    if q.isdigit():
        n = int(q)
        return ricette[n - 1] if 1 <= n <= len(ricette) else None
    qn = _norm(q)
    return next((x for x in ricette if qn and qn in _norm(x.get("titolo", ""))), None)


def _lista_ricette() -> str:
    ricette = leggi_ricette()
    if not ricette:
        return NESSUNA_RICETTA
    righe = ["### 🍳 Ricette disponibili"]
    righe += [f"**{i}.** {r.get('titolo', 'Senza titolo')} — {fmt_kcal(kcal_ricetta(r))} kcal"
              for i, r in enumerate(ricette, 1)]
    righe.append("\nUsa /ricetta <numero> per i dettagli.")
    return "\n".join(righe)


def _dettaglio_ricetta(query: str) -> str:
    ricette = leggi_ricette()
    if not ricette:
        return NESSUNA_RICETTA
    r = trova_ricetta(query, ricette)
    if r is None:
        raise ErroreDieta(f"Ricetta '{query.strip()}' non trovata. Usa /ricette per l'elenco.")
    righe = [f"### 🍳 {r.get('titolo', 'Senza titolo')}"]
    if r.get("descrizione"):
        righe.append(r["descrizione"])
    righe += ["", "**Ingredienti:**"]
    for ing in r.get("ingredienti", []):
        righe.append(f"- {ing.get('nome', '?')}: {fmt_num(float(ing.get('quantita_g') or 0))} g — "
                     f"{fmt_kcal(float(ing.get('kcal') or 0))} kcal")
    righe.append(f"\n**Totale: {fmt_kcal(kcal_ricetta(r))} kcal**")
    return "\n".join(righe)
