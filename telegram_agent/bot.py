#!/usr/bin/env python3
"""Bot Telegram "Dieta Luca & Cecilia" — bot classico a comandi (nessun LLM).

Prende i dati dalla webapp (data/plans.json, stesso file) tramite dieta_core.py, accanto a
questo file. Nessun LLM, nessun MCP. Risponde solo in chat private agli user_id in ALLOWED_CHAT_IDS.

Variabili d'ambiente:
  TELEGRAM_TOKEN      token di @BotFather (obbligatorio)
  ALLOWED_CHAT_IDS    user_id autorizzati, separati da virgola (obbligatorio)
  CHAT_PROFILI        opzionale, profilo di default per utente: 111111111:luca,222222222:cecilia
                      (chi non è elencato vede entrambi i profili)
  DIETA_PLANS_PATH    percorso di plans.json (default ../data/plans.json)
  DIETA_RICETTE_PATH  percorso di ricette.json (default: accanto a plans.json)
"""
from __future__ import annotations

import html
import logging
import os
import re
import sys
from datetime import date, timedelta
from pathlib import Path
from typing import Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))
import dieta_core as dc  # noqa: E402

logging.basicConfig(format="%(asctime)s [%(levelname)s] %(message)s", level=logging.INFO)
logging.getLogger("httpx").setLevel(logging.WARNING)
log = logging.getLogger("dieta-bot")

ENTRAMBI = "entrambi"
ICONE = {"colazione": "☕", "spuntino_mattina": "🍐", "pranzo": "🍝", "spuntino_pomeriggio": "🥝", "cena": "🌙"}
GIORNI_BREVI = ["lun", "mar", "mer", "gio", "ven", "sab", "dom"]
MAX_MSG = 4000

# stato in memoria (si azzera al riavvio; il default stabile si imposta con CHAT_PROFILI)
_profilo_chat: dict[int, str] = {}
_attesa_nota: set[int] = set()
ALLOWED_IDS: set[int] = set()
PROFILI_DEFAULT: dict[int, str] = {}


# =========================================================================== formattazione (pura, testabile)
def e(s) -> str:
    return html.escape(str(s), quote=False)


def etichetta_data(d: date) -> str:
    """'Sabato 7 novembre · novembre sett. A' — il mese/settimana del piano vale per quella data."""
    return f"{dc.fmt_data(d)} · piano {dc.MESI[d.month - 1]} sett. {dc.settimana_per_data(d)}"


def profili_da(chiave: str) -> list[str]:
    dati = dc.carica()
    if chiave == ENTRAMBI:
        return list(dati["profili"])
    return [dc.get_profilo(dati, chiave)[0]]


def righe_pasto(gp: dict, pasto: str) -> list[str]:
    items = gp.get(pasto, [])
    out = [f"{ICONE[pasto]} <b>{dc.PASTI_LABEL[pasto]}</b> — {dc.fmt_kcal(dc.kcal_pasto(items))} kcal"]
    out += [f"  • {e(it['nome'])}: <b>{e(it['quantita'])}</b> · {dc.fmt_kcal(float(it.get('kcal') or 0))} kcal" for it in items]
    for n in gp.get("note", {}).get(pasto, []):
        testo = n.get("testo") if isinstance(n, dict) else n
        out.append(f"  📝 <i>{e(testo)}</i>")
    return out


def testo_giorno(pid: str, d: date, pasti: Optional[list[str]] = None, intestazione: bool = True) -> str:
    dati = dc.carica()
    _, prof = dc.get_profilo(dati, pid)
    righe = [f"👤 <b>{e(prof['nome'])}</b> — {etichetta_data(d)}"] if intestazione else []
    gp = dc.giorno_piano(prof, d)
    if gp is None:
        righe.append("🎉 Domenica libera: calorie non predeterminate.")
        return "\n".join(righe)
    pasti = pasti or dc.PASTI
    for p in pasti:
        righe += righe_pasto(gp, p)
    if pasti == dc.PASTI:
        tot = gp.get("totale_kcal", round(dc.kcal_giorno(gp)))
        righe.append(f"🔥 <b>Totale: {dc.fmt_kcal(tot)} kcal</b> (obiettivo {dc.fmt_kcal(prof['kcal_target'])})")
    elif len(pasti) > 1:
        righe.append(f"🔥 Totale {' + '.join(dc.PASTI_LABEL[p].lower() for p in pasti)}: "
                     f"<b>{dc.fmt_kcal(sum(dc.kcal_pasto(gp.get(p, [])) for p in pasti))} kcal</b>")
    return "\n".join(righe)


SEP = "\n\n━━━━━━━━━━━━━━\n\n"


def menu(chiave: str, d: date, pasti: Optional[list[str]] = None) -> str:
    return SEP.join(testo_giorno(pid, d, pasti) for pid in profili_da(chiave))


def menu_prossimi(chiave: str, n: int, pasti: list[str]) -> str:
    blocchi = []
    for i in range(n):
        d = dc.oggi() + timedelta(days=i)
        blocchi.append(f"📅 <b>{etichetta_data(d)}</b>")
        for pid in profili_da(chiave):
            _, prof = dc.get_profilo(dc.carica(), pid)
            gp = dc.giorno_piano(prof, d)
            if gp is None:
                blocchi.append(f"👤 {e(prof['nome'])}: 🎉 domenica libera")
                continue
            righe = [f"👤 <b>{e(prof['nome'])}</b>"]
            for p in pasti:
                items = gp.get(p, [])
                righe.append(f"{ICONE[p]} {dc.PASTI_LABEL[p]} ({dc.fmt_kcal(dc.kcal_pasto(items))} kcal): "
                             + "; ".join(f"{e(it['nome'])} {e(it['quantita'])}" for it in items))
            blocchi.append("\n".join(righe))
    return "\n\n".join(blocchi)


def kcal_giorno(chiave: str, d: date) -> str:
    blocchi = []
    for pid in profili_da(chiave):
        _, prof = dc.get_profilo(dc.carica(), pid)
        gp = dc.giorno_piano(prof, d)
        righe = [f"👤 <b>{e(prof['nome'])}</b> — {etichetta_data(d)}"]
        if gp is None:
            righe.append("🎉 Domenica libera.")
        else:
            for p in dc.PASTI:
                items = gp.get(p, [])
                righe.append(f"{ICONE[p]} {dc.PASTI_LABEL[p]}: <b>{dc.fmt_kcal(dc.kcal_pasto(items))} kcal</b>"
                             f" <i>({', '.join(e(it['nome']) + ' ' + e(it['quantita']) for it in items)})</i>")
            tot = gp.get("totale_kcal", round(dc.kcal_giorno(gp)))
            righe.append(f"🔥 <b>Totale {dc.fmt_kcal(tot)} kcal</b> / obiettivo {dc.fmt_kcal(prof['kcal_target'])}")
        blocchi.append("\n".join(righe))
    return SEP.join(blocchi)


def segmenti_piano(date_: list[date]) -> str:
    """Raggruppa le date per mese/settimana del piano: evidenzia i cambi di settimana A↔B e di mese."""
    seg: list[tuple[str, list[date]]] = []
    for d in date_:
        k = f"{dc.MESI[d.month - 1]} sett. {dc.settimana_per_data(d)}"
        if seg and seg[-1][0] == k:
            seg[-1][1].append(d)
        else:
            seg.append((k, [d]))
    parti = []
    for k, ds in seg:
        g = ", ".join(f"{GIORNI_BREVI[x.weekday()]} {x.day}" for x in ds)
        parti.append(f"{k} ({g})")
    return " → ".join(parti)


def spesa(chiave: str, date_: list[date], titolo: str) -> str:
    dati = dc.carica()
    pids = profili_da(chiave)
    per_prof = {dati["profili"][p]["nome"]: dc.aggrega(dati["profili"][p], date_) for p in pids}
    chiavi = sorted({k for agg in per_prof.values() for k in agg}, key=lambda k: (k[0].lower(), k[1]))
    dom = [d for d in date_ if d.weekday() == 6]
    righe = [f"🛒 <b>{e(titolo)}</b> — {' + '.join(e(n) for n in per_prof)}",
             f"<i>{e(segmenti_piano(date_))}</i>"]
    if dom:
        righe.append("<i>Domenica libera esclusa.</i>")
    if not chiavi:
        righe.append("Niente da comprare: nessun pasto previsto nel periodo.")
        return "\n".join(righe)
    for nome, u in chiavi:
        parti = {n: agg[(nome, u)] for n, agg in per_prof.items() if (nome, u) in agg}
        tot = sum(parti.values())
        dettaglio = ""
        if len(per_prof) > 1:
            dettaglio = (" <i>(" + " + ".join(f"{e(n[0])} {dc.fmt_num(q)}" for n, q in parti.items()) + ")</i>"
                         if len(parti) > 1 else f" <i>(solo {e(next(iter(parti)))})</i>")
        righe.append(f"▫️ {e(nome)}: <b>{dc.fmt_num(tot)} {e(u)}</b>{dettaglio}")
    righe.append("<i>Pesi netti (parte edibile, legumi cotti scolati): considera scarti e confezioni.</i>")
    return "\n".join(righe)


def date_da_oggi(n: int, offset: int = 0) -> list[date]:
    t = dc.oggi()
    return [t + timedelta(days=offset + i) for i in range(n)]


def settimana_corrente() -> tuple[list[date], str]:
    """Lunedì–sabato della settimana in corso; di domenica si passa alla settimana che inizia domani."""
    t = dc.oggi()
    lun = t + timedelta(days=1) if t.weekday() == 6 else t - timedelta(days=t.weekday())
    return [lun + timedelta(days=i) for i in range(6)], "Spesa della settimana"


def settimana_prossima() -> tuple[list[date], str]:
    t = dc.oggi()
    lun = t - timedelta(days=t.weekday()) + timedelta(days=7)
    if t.weekday() == 6:
        lun += timedelta(days=7)
    return [lun + timedelta(days=i) for i in range(6)], "Spesa della settimana prossima"


def testo_note(ultime: int = 15) -> str:
    note = dc.leggi_note()
    if not note:
        return "📋 Nessuna nota salvata. Aggiungine una con <code>/note testo</code>."
    righe = [f"📋 <b>Note per migliorare il piano</b> ({len(note)}, l'ultima in fondo)"]
    if len(note) > ultime:
        righe.append(f"<i>… mostro le ultime {ultime}</i>")
    for n in note[-ultime:]:
        righe.append(f"• <i>{e(n.get('data', ''))} · {e(n.get('autore', '?'))}</i>\n  {e(n.get('testo', ''))}")
    return "\n".join(righe)


def testo_ricette() -> str:
    ricette = dc.carica_ricette()
    if not ricette:
        return "📖 Nessuna ricetta presente. Aggiungile in <code>data/ricette.json</code>."
    righe = [f"🍳 <b>Ricette disponibili</b> ({len(ricette)})"]
    righe += [f"<b>{e(r.get('id', '?'))}.</b> {e(r.get('titolo', 'Senza titolo'))} — {dc.fmt_kcal(dc.kcal_ricetta(r))} kcal"
              for r in ricette]
    righe.append("\nDettagli: <code>/ricetta 1</code> oppure <code>/ricetta pollo</code>")
    return "\n".join(righe)


def testo_ricetta(query: str) -> str:
    ricette = dc.carica_ricette()
    if not ricette:
        return testo_ricette()
    r = dc.trova_ricetta(query, ricette)
    if r is None:
        raise dc.ErroreDieta(f"Ricetta '{query.strip()}' non trovata. Usa /ricette per l'elenco.")
    righe = [f"🍳 <b>{e(r.get('titolo', 'Senza titolo'))}</b>"]
    if r.get("descrizione"):
        righe.append(f"<i>{e(r['descrizione'])}</i>")
    righe.append("\n<b>Ingredienti:</b>")
    for ing in r.get("ingredienti", []):
        righe.append(f"  • {e(ing.get('nome', '?'))}: <b>{dc.fmt_num(float(ing.get('quantita_g') or 0))} g</b>"
                     f" · {dc.fmt_kcal(float(ing.get('kcal') or 0))} kcal")
    righe.append(f"🔥 <b>Totale: {dc.fmt_kcal(dc.kcal_ricetta(r))} kcal</b>")
    return "\n".join(righe)


# =========================================================================== parsing argomenti
GIORNO_PAROLE = {"oggi": 0, "domani": 1, "dopodomani": 2}
PROFILO_PAROLE = {"luca": "luca", "cecilia": "cecilia", "ceci": "cecilia",
                  "entrambi": ENTRAMBI, "tutti": ENTRAMBI, "noi": ENTRAMBI, "insieme": ENTRAMBI}


def parse_parole(parole: list[str], chiave_default: str) -> tuple[str, date, Optional[int]]:
    """Da argomenti/testo libero estrae (profilo, data, numero). Ignora le parole sconosciute."""
    chiave, d, num = chiave_default, dc.oggi(), None
    for raw in parole:
        w = dc._norm(raw).strip("_?!.,")
        if w in PROFILO_PAROLE:
            chiave = PROFILO_PAROLE[w]
        elif w in GIORNO_PAROLE:
            d = dc.oggi() + timedelta(days=GIORNO_PAROLE[w])
        elif w in dc.GIORNI:
            # prossimo giorno con quel nome (oggi incluso)
            t = dc.oggi()
            d = t + timedelta(days=(dc.GIORNI.index(w) - t.weekday()) % 7)
        elif re.fullmatch(r"\d{4}-\d{2}-\d{2}", w.replace("_", "-")):
            try:
                d = date.fromisoformat(w.replace("_", "-"))
            except ValueError:
                pass
        elif w.isdigit():
            num = int(w)
    return chiave, d, num


# =========================================================================== Telegram
from telegram import KeyboardButton, ReplyKeyboardMarkup, Update  # noqa: E402
from telegram.constants import ChatType, ParseMode  # noqa: E402
from telegram.ext import Application, CommandHandler, ContextTypes, MessageHandler, filters  # noqa: E402

BOTTONI = [["🍽 Oggi", "📅 Domani", "📆 Dopodomani"],
           ["☕ Colazione", "🍝 Pranzo", "🌙 Cena"],
           ["🔥 Kcal", "🗓 Prossimi 3 giorni"],
           ["🛒 Spesa domani", "🛒 Spesa 3 giorni", "🛒 Spesa settimana"],
           ["🍳 Ricette", "📝 Nota", "📋 Note", "❓ Aiuto"]]
TASTIERA = ReplyKeyboardMarkup([[KeyboardButton(t) for t in r] for r in BOTTONI], resize_keyboard=True, is_persistent=True)

AIUTO = """🥗 <b>Dieta Luca &amp; Cecilia — cosa so fare</b>
Leggo i piani della webapp (stesso file <code>plans.json</code>), le ricette (<code>ricette.json</code>) e salvo le note.

<b>👇 Bottoni rapidi</b> (sempre sotto la chat)
🍽 Oggi · 📅 Domani · 📆 Dopodomani
☕ Colazione · 🍝 Pranzo · 🌙 Cena
🔥 Kcal · 🗓 Prossimi 3 giorni
🛒 Spesa domani · 🛒 Spesa 3 giorni · 🛒 Spesa settimana
🍳 Ricette · 📝 Nota · 📋 Note · ❓ Aiuto

<b>💬 Scrivimi normalmente</b>, per esempio:
• <i>cosa mangio oggi?</i> · <i>cosa mangio stasera?</i>
• <i>pranzo di domani</i> · <i>cena dopodomani ceci</i>
• <i>menu di lunedì</i> · <i>fra 3 giorni cosa mangio</i> · <i>merenda</i>
• <i>quante calorie a cena</i> · <i>kcal domani luca</i>
• <i>cosa devo comprare dopodomani</i> · <i>spesa 5 giorni</i>
• <i>spesa per la settimana</i> · <i>spesa settimana prossima</i>
• <i>mostrami le ricette</i> · <i>ingredienti della ricetta 2</i> · <i>ricetta pollo</i>
• <i>nota: meno pane a colazione</i> · <i>le note</i>

<b>⌨️ Comandi</b>
/oggi · /domani · /dopodomani — menu completo con grammi e kcal
/colazione · /pranzo · /cena — un pasto (<code>/cena domani</code>)
/prossimi — pranzo e cena dei prossimi giorni (<code>/prossimi 5</code>)
/kcal — calorie per pasto e totale (<code>/kcal domani</code>)
/spesa_oggi · /spesa_domani · /spesa_dopodomani · /spesa3
/spesa N — prossimi N giorni · /spesa_settimana · /spesa_prossima
/ricette — elenco ricette · /ricetta 1 (o <code>/ricetta pollo</code>) — ingredienti, grammi e kcal
/note testo — salva una nota (finisce nella webapp, scheda 📝 Note)
/note_lista — note salvate · /annulla — annulla una nota in corso
/profilo luca | cecilia | entrambi — chi mostrare di default
/help — questo messaggio

<i>Aggiungi un nome a qualsiasi richiesta (luca, ceci, entrambi). La spesa tiene conto dei cambi di settimana A/B e di mese; la domenica è libera.</i>"""


def _is_allowed(update: Update) -> bool:
    """Solo chat PRIVATE di user_id in ALLOWED_CHAT_IDS; ai non autorizzati non si risponde."""
    user, chat = update.effective_user, update.effective_chat
    uid = user.id if user else None
    uname = user.username if user and user.username else "N/A"
    if chat is None or chat.type != ChatType.PRIVATE:
        log.warning("🚫 Ignorato messaggio da chat non privata: tipo=%s user_id=%s username=%s",
                    chat.type if chat else "N/A", uid, uname)
        return False
    if uid is None or uid not in ALLOWED_IDS:
        log.warning("🚫 Accesso negato: user_id=%s username=%s", uid, uname)
        return False
    return True


def _chiave(uid: int) -> str:
    return _profilo_chat.get(uid) or PROFILI_DEFAULT.get(uid) or ENTRAMBI


def _autore(update: Update) -> str:
    uid = update.effective_user.id
    pid = PROFILI_DEFAULT.get(uid)
    if pid:
        try:
            return dc.carica()["profili"][pid]["nome"]
        except Exception:
            pass
    return update.effective_user.first_name or str(uid)


def _spezza(testo: str) -> list[str]:
    parti, buf = [], ""
    for riga in testo.split("\n"):
        if len(buf) + len(riga) + 1 > MAX_MSG and buf:
            parti.append(buf)
            buf = ""
        buf += riga + "\n"
    if buf.strip():
        parti.append(buf)
    return parti


async def _invia(update: Update, testo: str) -> None:
    for parte in _spezza(testo):
        await update.effective_message.reply_text(parte, parse_mode=ParseMode.HTML, reply_markup=TASTIERA,
                                                  disable_web_page_preview=True)
    log.info("[%d] bot › %d caratteri", update.effective_user.id, len(testo))


def _comando(produci):
    """Decoratore: whitelist, log, gestione errori in italiano."""
    async def handler(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
        if not _is_allowed(update):
            return
        uid = update.effective_user.id
        log.info("[%d] tu › %s", uid, (update.effective_message.text or "")[:200])
        try:
            testo = produci(update, list(ctx.args or []))
        except dc.ErroreDieta as ex:
            testo = f"❌ {e(ex)}"
        except Exception:
            log.exception("Errore nel comando")
            testo = "❌ Errore interno: controlla i log del container."
        if testo:
            await _invia(update, testo)
    return handler


# --- produttori di risposte: (update, argomenti) -> testo HTML
def _p_menu(offset: Optional[int] = None, pasti: Optional[list[str]] = None):
    def f(update, args):
        chiave, d, _ = parse_parole(args, _chiave(update.effective_user.id))
        if offset is not None:
            d = dc.oggi() + timedelta(days=offset)
        return menu(chiave, d, pasti)
    return f


def _p_prossimi(update, args):
    chiave, _, n = parse_parole(args, _chiave(update.effective_user.id))
    return menu_prossimi(chiave, max(1, min(n or 3, 7)), ["pranzo", "cena"])


def _p_kcal(update, args):
    chiave, d, _ = parse_parole(args, _chiave(update.effective_user.id))
    return kcal_giorno(chiave, d)


def _p_spesa(offset: Optional[int] = None, giorni: Optional[int] = None, titolo: str = ""):
    def f(update, args):
        chiave, _, n = parse_parole(args, _chiave(update.effective_user.id))
        if offset is not None:
            return spesa(chiave, date_da_oggi(giorni or 1, offset), titolo)
        n = max(1, min(n or 3, dc.MAX_GIORNI_SPESA))
        return spesa(chiave, date_da_oggi(n), f"Spesa prossimi {n} giorni")
    return f


def _p_settimana(fn):
    def f(update, args):
        chiave, _, _ = parse_parole(args, _chiave(update.effective_user.id))
        date_, titolo = fn()
        return spesa(chiave, date_, titolo)
    return f


def _p_note(update, args):
    uid = update.effective_user.id
    testo = " ".join(args).strip()
    if not testo:
        _attesa_nota.add(uid)
        return "📝 Scrivi la nota nel prossimo messaggio (oppure /annulla)."
    return _salva_nota(update, testo)


def _salva_nota(update, testo: str) -> str:
    n = dc.aggiungi_nota(testo, _autore(update))
    tot = len(dc.leggi_note())
    log.info("[%d] 📝 nota salvata (%d totali)", update.effective_user.id, tot)
    return f"✅ Nota salvata ({e(n['data'])}, {e(n['autore'])}). Note totali: {tot}.\nLa vedi anche nella webapp, scheda 📝 Note."


def _p_note_lista(update, args):
    return testo_note()


def _p_annulla(update, args):
    _attesa_nota.discard(update.effective_user.id)
    return "Ok, annullato."


def _p_profilo(update, args):
    uid = update.effective_user.id
    if args:
        w = dc._norm(args[0])
        if w not in PROFILO_PAROLE:
            return "Uso: /profilo luca | cecilia | entrambi"
        _profilo_chat[uid] = PROFILO_PAROLE[w]
    k = _chiave(uid)
    return f"👤 Profilo di default: <b>{e(k)}</b>." + ("" if args else "\nCambia con /profilo luca | cecilia | entrambi")


def _p_ricette(update, args):
    return testo_ricette()


def _p_ricetta(update, args):
    q = " ".join(args).strip()
    return testo_ricetta(q) if q else testo_ricette()


def _p_start(update, args):
    _attesa_nota.discard(update.effective_user.id)
    return AIUTO + f"\n\n👤 Profilo attuale: <b>{e(_chiave(update.effective_user.id))}</b>"


# --- comprensione di frasi libere a parole chiave ------------------------------------------
PAROLE_PASTO = {
    "colazione": "colazione", "stamattina": "colazione", "brioche": "colazione",
    "spuntino": "spuntini", "spuntini": "spuntini", "merenda": "spuntini", "snack": "spuntini",
    "pranzo": "pranzo", "pranzare": "pranzo", "mezzogiorno": "pranzo",
    "cena": "cena", "cenare": "cena", "stasera": "cena", "sera": "cena",
}
PAROLE_SPESA = ("spesa", "comprare", "compro", "comprar", "acquist", "supermercato", "lista")
PAROLE_KCAL = ("kcal", "calorie", "caloria", "calorico", "calorica")
PAROLE_MENU = ("mangi", "menu", "menù", "pasti", "pasto", "cucin", "piatto", "cosa c", "dieta", "quanto", "grammi")
PAROLE_CIAO = ("ciao", "salve", "buongiorno", "buonasera", "hey", "ehi", "hello", "hi")
PAROLE_AIUTO = ("help", "aiuto", "comandi", "start", "istruzioni")
FRASI_AIUTO = ("cosa sai fare", "cosa puoi fare", "come funzion", "chi sei", "che fai")
PAROLE_RICETTE = ("ricetta", "ricette", "ingredienti", "ingrediente")
# parole da scartare per cercare il titolo della ricetta nella frase libera
_VUOTE_RICETTA = set(PAROLE_RICETTE) | {
    "mostra", "mostrami", "fammi", "vedere", "dammi", "dimmi", "voglio", "vorrei", "quali", "quale", "sono", "che",
    "cosa", "come", "si", "fa", "le", "la", "il", "lo", "gli", "i", "l", "un", "una", "uno", "di", "del", "della",
    "dello", "dei", "delle", "degli", "per", "con", "e", "a", "al", "alla", "da", "mi", "me", "tutte", "elenco",
    "lista", "numero", "n", "ci", "vuole", "servono", "serve", "preparare", "fare", "disponibili", "hai", "abbiamo"}
PAROLE_GRAZIE = ("grazie", "thanks", "perfetto", "ottimo", "top", "ok", "okay", "bene", "fatto")
# "fra 3 giorni" / "tra 2 gg"
_RE_FRA = re.compile(r"\b(?:fra|tra)\s+(\d{1,2})\s*(?:giorni|giorno|gg)\b")
_RE_NUM_GIORNI = re.compile(r"\b(\d{1,2})\s*(?:giorni|giorno|gg)\b")


def _tokens(testo: str) -> list[str]:
    s = dc._norm(testo).replace("_", " ")
    return [w for w in re.split(r"[^a-z0-9\-]+", s) if w]


def capisci(testo: str, oggi_: Optional[date] = None) -> dict:
    """Testo libero -> intento. Pura e testabile.

    Ritorna {"azione": menu|kcal|spesa|spesa_sett|spesa_prossima|prossimi|note_lista|nota|ricette|
                       ricetta_dettaglio|aiuto|?,
             "giorno": date|None, "pasti": list|None, "profilo": str|None, "n": int|None,
             "ricetta": str|None}   # ricetta = numero o parte del titolo
    """
    t = oggi_ or dc.oggi()
    low = dc._norm(testo).replace("_", " ")
    tok = _tokens(testo)
    ris: dict = {"azione": "?", "giorno": None, "pasti": None, "profilo": None, "n": None, "ricetta": None}

    # profilo
    for w in tok:
        if w in PROFILO_PAROLE:
            ris["profilo"] = PROFILO_PAROLE[w]
    # giorno (parole intere: "dopodomani" non viene confuso con "domani")
    m = _RE_FRA.search(low)
    if m:
        ris["giorno"] = t + timedelta(days=int(m.group(1)))
    for w in tok:
        if w in ("oggi", "stasera", "stamattina", "stamani", "oggigiorno"):
            ris["giorno"] = t
        elif w == "domani":
            ris["giorno"] = t + timedelta(days=1)
        elif w == "dopodomani":
            ris["giorno"] = t + timedelta(days=2)
        elif w == "ieri":
            ris["giorno"] = t - timedelta(days=1)
        elif w in dc.GIORNI or (w + "i") in dc.GIORNI:   # "lunedi", "lunedì" → "lunedi"
            g = dc.GIORNI.index(w if w in dc.GIORNI else w + "i")
            ris["giorno"] = t + timedelta(days=(g - t.weekday()) % 7)
        elif re.fullmatch(r"\d{4}-\d{2}-\d{2}", w):
            try:
                ris["giorno"] = date.fromisoformat(w)
            except ValueError:
                pass
    # pasti
    pasti: list[str] = []
    for w in tok:
        p = PAROLE_PASTO.get(w)
        if p == "spuntini":
            for x in ("spuntino_mattina", "spuntino_pomeriggio"):
                if x not in pasti:
                    pasti.append(x)
        elif p and p not in pasti:
            pasti.append(p)
    if pasti:
        ris["pasti"] = [p for p in dc.PASTI if p in pasti]
    m = _RE_NUM_GIORNI.search(low)
    if m and not _RE_FRA.search(low):
        ris["n"] = int(m.group(1))

    def ha(*chiavi):
        return any(k in low for k in chiavi)

    if ha("nota", "annota", "appunta", "ricorda") and not ha("note"):
        ris["azione"] = "nota"
    elif ha("note", "appunti"):
        ris["azione"] = "note_lista"
    elif ha("ricett") or (ha("ingredient") and not ris["pasti"] and ris["giorno"] is None):
        # "ingredienti del pranzo di domani" resta una richiesta di menu
        num = next((w for w in tok if w.isdigit()), None)
        resto = " ".join(w for w in tok if w not in _VUOTE_RICETTA and not w.isdigit())
        ris["ricetta"] = num or resto or None
        ris["azione"] = "ricetta_dettaglio" if ris["ricetta"] else "ricette"
    elif ha(*PAROLE_SPESA):
        if ha("prossima settimana", "settimana prossima", "settimana dopo"):
            ris["azione"] = "spesa_prossima"
        elif ha("settimana", "settimanale"):
            ris["azione"] = "spesa_sett"
        elif ris["n"]:
            ris["azione"] = "spesa"
        elif ris["giorno"] is not None:
            ris["azione"] = "spesa_giorno"
        else:
            ris["azione"] = "spesa"
    elif ha("prossimi"):
        ris["azione"] = "prossimi"
    elif ha(*PAROLE_KCAL):
        ris["azione"] = "kcal"
    elif ha(*FRASI_AIUTO) or any(w in PAROLE_AIUTO for w in tok):
        ris["azione"] = "aiuto"
    elif ris["pasti"] or ris["giorno"] is not None or ha(*PAROLE_MENU):
        ris["azione"] = "menu"
    elif any(w in PAROLE_CIAO for w in tok):
        ris["azione"] = "ciao"
    elif any(w in PAROLE_GRAZIE for w in tok):
        ris["azione"] = "grazie"
    return ris


def instrada_testo(update, testo: str) -> str:
    """Frasi libere: "cosa mangio stasera?", "spesa per domani", "quante calorie a pranzo ceci"."""
    uid = update.effective_user.id
    if uid in _attesa_nota:
        _attesa_nota.discard(uid)
        return _salva_nota(update, testo)
    c = capisci(testo)
    chiave = c["profilo"] or _chiave(uid)
    d = c["giorno"] or dc.oggi()
    a = c["azione"]
    log.info("[%d] 🧭 interpretato: %s", uid,
             {k: (v.isoformat() if isinstance(v, date) else v) for k, v in c.items() if v})
    if a == "nota":
        # "nota: il pane è troppo" → salva subito; solo "nota" → aspetta il testo
        resto = re.sub(r"^\s*(?:📝\s*)?(?:nota|annota|appunta)\b[\s:,-]*", "", testo, flags=re.I).strip()
        return _salva_nota(update, resto) if resto else _p_note(update, [])
    if a == "note_lista":
        return testo_note()
    if a == "ricette":
        return testo_ricette()
    if a == "ricetta_dettaglio":
        ricette = dc.carica_ricette()
        if dc.trova_ricetta(c["ricetta"], ricette) is None:
            return f"🤔 Non trovo la ricetta «{e(c['ricetta'])}».\n\n" + testo_ricette()
        return testo_ricetta(c["ricetta"])
    if a == "spesa_prossima":
        dd, tit = settimana_prossima()
        return spesa(chiave, dd, tit)
    if a == "spesa_sett":
        dd, tit = settimana_corrente()
        return spesa(chiave, dd, tit)
    if a == "spesa_giorno":
        return spesa(chiave, [d], f"Spesa di {dc.fmt_data(d)}")
    if a == "spesa":
        n = max(1, min(c["n"] or 3, dc.MAX_GIORNI_SPESA))
        return spesa(chiave, date_da_oggi(n), f"Spesa prossimi {n} giorni")
    if a == "prossimi":
        return menu_prossimi(chiave, max(1, min(c["n"] or 3, 7)), ["pranzo", "cena"])
    if a == "kcal":
        return menu(chiave, d, c["pasti"]) if c["pasti"] else kcal_giorno(chiave, d)
    if a == "menu":
        return menu(chiave, d, c["pasti"])
    if a == "aiuto":
        return AIUTO
    if a == "ciao":
        nome = e(update.effective_user.first_name or "")
        return (f"Ciao {nome} 👋 Chiedimi pure cosa mangiare o cosa comprare, "
                "per esempio <i>cosa mangio oggi?</i> o <i>spesa per la settimana</i>. Tutto l'elenco: /help")
    if a == "grazie":
        return "😊 Di niente! Se ti serve altro usa i bottoni qui sotto o scrivimi."
    return ("🤔 Non ho capito. Prova per esempio:\n"
            "• <i>cosa mangio stasera?</i>\n• <i>pranzo di domani ceci</i>\n"
            "• <i>spesa per la settimana</i>\n• <i>quante calorie oggi</i>\n"
            "• <i>nota: troppo pane a colazione</i>\n\noppure usa i bottoni qui sotto · /help")


COMANDI = {
    "start": _p_start, "help": _p_start,
    "oggi": _p_menu(0), "domani": _p_menu(1), "dopodomani": _p_menu(2),
    "colazione": _p_menu(pasti=["colazione"]), "pranzo": _p_menu(pasti=["pranzo"]), "cena": _p_menu(pasti=["cena"]),
    "prossimi": _p_prossimi, "kcal": _p_kcal,
    "spesa": _p_spesa(),
    "spesa_oggi": _p_spesa(0, 1, "Spesa di oggi"),
    "spesa_domani": _p_spesa(1, 1, "Spesa di domani"),
    "spesa_dopodomani": _p_spesa(2, 1, "Spesa di dopodomani"),
    "spesa3": _p_spesa(0, 3, "Spesa oggi + domani + dopodomani"),
    "spesa_settimana": _p_settimana(settimana_corrente),
    "spesa_prossima": _p_settimana(settimana_prossima),
    "note": _p_note, "nota": _p_note, "note_lista": _p_note_lista, "annulla": _p_annulla,
    "profilo": _p_profilo,
    "ricette": _p_ricette, "ricette_lista": _p_ricette, "ricetta": _p_ricetta,
}
BOTTONI_MAP = {
    "🍽 Oggi": COMANDI["oggi"], "📅 Domani": COMANDI["domani"], "🍝 Pranzo": COMANDI["pranzo"],
    "🌙 Cena": COMANDI["cena"], "🔥 Kcal": COMANDI["kcal"], "🛒 Spesa 3 giorni": COMANDI["spesa3"],
    "🛒 Spesa settimana": COMANDI["spesa_settimana"], "📝 Nota": COMANDI["note"], "📋 Note": COMANDI["note_lista"],
    "📆 Dopodomani": COMANDI["dopodomani"], "☕ Colazione": COMANDI["colazione"],
    "🗓 Prossimi 3 giorni": COMANDI["prossimi"], "🛒 Spesa domani": COMANDI["spesa_domani"],
    "❓ Aiuto": COMANDI["help"], "🍳 Ricette": COMANDI["ricette"],
}
MENU_COMANDI = [
    ("oggi", "Menu completo di oggi"), ("domani", "Menu di domani"), ("pranzo", "Pranzo (es. /pranzo domani)"),
    ("cena", "Cena (es. /cena domani)"), ("prossimi", "Pranzo e cena dei prossimi 3 giorni"),
    ("kcal", "Calorie per pasto"), ("spesa3", "Spesa oggi+domani+dopodomani"), ("spesa_settimana", "Spesa della settimana"),
    ("spesa_prossima", "Spesa settimana prossima"), ("spesa", "Spesa prossimi N giorni"),
    ("ricette", "Elenco ricette"), ("ricetta", "Dettagli di una ricetta (es. /ricetta 1)"),
    ("note", "Salva una nota"), ("note_lista", "Note salvate"), ("profilo", "Profilo di default"), ("help", "Aiuto"),
]


def _produci_testo(update, args):
    testo = (update.effective_message.text or "").strip()
    if testo in BOTTONI_MAP:  # un bottone annulla l'eventuale nota in attesa
        _attesa_nota.discard(update.effective_user.id)
        return BOTTONI_MAP[testo](update, [])
    return instrada_testo(update, testo)


AVVIO = "🟢 <b>Bot online!</b>\n\n" + AIUTO


async def _post_init(app: Application) -> None:
    try:
        await app.bot.set_my_commands(MENU_COMANDI)
    except Exception as ex:  # non bloccante
        log.warning("set_my_commands fallito: %s", ex)
    # riepilogo comandi a ogni avvio (riceve solo chi ha già scritto almeno una volta al bot)
    for uid in sorted(ALLOWED_IDS):
        try:
            await app.bot.send_message(uid, AVVIO, parse_mode=ParseMode.HTML, reply_markup=TASTIERA)
            log.info("📨 Riepilogo comandi inviato a %s", uid)
        except Exception as ex:
            log.warning("📨 Impossibile inviare il riepilogo a %s (hai mai premuto Avvia sul bot?): %s", uid, ex)


def main() -> None:
    global ALLOWED_IDS
    token = os.environ.get("TELEGRAM_TOKEN", "").strip()
    raw_ids = os.environ.get("ALLOWED_CHAT_IDS", "").strip()
    ALLOWED_IDS = {int(x) for x in re.split(r"[,\s]+", raw_ids) if x.isdigit()}
    if not token or not ALLOWED_IDS:
        log.error("❌ TELEGRAM_TOKEN e ALLOWED_CHAT_IDS sono obbligatori (vedi .env.example).")
        sys.exit(1)
    for coppia in re.split(r"[,\s]+", os.environ.get("CHAT_PROFILI", "").strip()):
        if ":" in coppia:
            uid, pid = coppia.split(":", 1)
            if uid.strip().isdigit() and dc._norm(pid) in PROFILO_PAROLE:
                PROFILI_DEFAULT[int(uid)] = PROFILO_PAROLE[dc._norm(pid)]
    try:
        dc.carica()
    except dc.ErroreDieta as ex:
        log.error("❌ %s", ex)
        sys.exit(1)

    log.info("=" * 60)
    log.info("🤖 Dieta Bot (comandi, senza LLM) — avvio")
    log.info("🔒 User ID autorizzati (solo chat private): %s", sorted(ALLOWED_IDS))
    log.info("👤 Profili di default: %s", PROFILI_DEFAULT or "nessuno (entrambi)")
    log.info("📄 Plans: %s", dc.PLANS_PATH)
    log.info("🍳 Ricette: %s", dc.RICETTE_PATH)
    log.info("=" * 60)

    app = Application.builder().token(token).post_init(_post_init).build()
    for nome, prod in COMANDI.items():
        app.add_handler(CommandHandler(nome, _comando(prod)))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, _comando(_produci_testo)))
    log.info("✅ Bot in ascolto. Ctrl+C / docker stop per fermare.")
    # drop_pending_updates: ignora i messaggi arrivati a bot spento; solo update di tipo "message"
    app.run_polling(drop_pending_updates=True, allowed_updates=["message"])


if __name__ == "__main__":
    main()
