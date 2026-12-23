# Bot Telegram

Bot Telegram a comandi, **senza LLM**: risponde in modo immediato e deterministico leggendo
`data/plans.json` (lo stesso file della webapp) tramite `telegram_agent/dieta_core.py`.
Nessun LLM locale e nessun MCP: il bot è autonomo e sostituisce la chat con l'LLM.
Appena va online (avvio, `docker compose up`, restart) manda a ogni ID autorizzato il riepilogo
di comandi, bottoni e frasi; lo stesso messaggio si ottiene con `/help` o `/start`.
Risponde **solo** in chat private e **solo** agli user ID elencati in `ALLOWED_CHAT_IDS`.

Avvio consigliato con Docker: vedi [../DOCKER.md](../DOCKER.md).

## Comandi

| Comando | Cosa fa |
|---|---|
| `/oggi` · `/domani` · `/dopodomani` | Menu completo con grammi e kcal di ogni alimento |
| `/colazione` · `/pranzo` · `/cena` | Un solo pasto, es. `/cena domani`, `/pranzo venerdi` |
| `/prossimi` | Pranzo e cena dei prossimi 3 giorni (`/prossimi 5`, max 7) |
| `/kcal` | Calorie di ogni pasto e totale rispetto all'obiettivo (`/kcal domani`) |
| `/spesa_oggi` · `/spesa_domani` · `/spesa_dopodomani` | Spesa per quel giorno |
| `/spesa3` | Spesa per oggi + domani + dopodomani |
| `/spesa` | Spesa per i prossimi N giorni (`/spesa 5`, default 3, max 14) |
| `/spesa_settimana` | Spesa lunedì–sabato della settimana in corso (di domenica: la settimana che inizia domani) |
| `/spesa_prossima` | Spesa della settimana prossima |
| `/note testo` | Salva una nota per migliorare il piano (`/note` da solo: la chiede nel messaggio dopo) |
| `/note_lista` | Mostra le ultime note salvate |
| `/profilo luca\|cecilia\|entrambi` | Profilo mostrato di default in questa chat |
| `/help` | Aiuto |

- In ogni comando puoi aggiungere il profilo: `/oggi ceci`, `/spesa3 entrambi`.
- Bottoni rapidi sotto la tastiera: Oggi, Domani, Dopodomani, Colazione, Pranzo, Cena, Kcal, Prossimi 3 giorni, Spesa domani, Spesa 3 giorni, Spesa settimana, Nota, Note, Aiuto.
- Funzionano anche frasi libere, riconosciute per parole chiave (nessun LLM): "cosa mangio stasera?",
  "pranzo di domani ceci", "cosa devo comprare dopodomani", "spesa per la settimana", "lista spesa settimana prossima",
  "quante calorie a cena", "menu di lunedì", "fra 3 giorni cosa mangio", "merenda", "nota: meno pane a colazione".
  Nei log compare `🧭 interpretato: {...}` con quello che il bot ha capito.
- A ogni avvio il bot manda a ogni ID autorizzato un riepilogo dei comandi con la tastiera di bottoni
  (solo a chi ha già premuto **Avvia** sul bot almeno una volta: Telegram non permette altrimenti).
- Le liste della spesa calcolano **ogni giorno con il suo mese e la sua settimana A/B/C/D**: se il periodo
  attraversa un cambio di settimana o di mese lo vedi nell'intestazione
  (es. `novembre sett. B (sab 28, dom 29) → novembre sett. A (lun 30)`). La domenica (libera) è esclusa.
- Con entrambi i profili la spesa mostra il totale e la ripartizione `(L 150 + C 100)`.

## Note per migliorare il piano

Le note finiscono in `data/plans.json`, nella sezione radice `note`:

```json
"note": {
  "_commento": "… implementa quello che c'è scritto, poi ripulisci 'elenco' tenendo questo commento.",
  "elenco": [
    { "data": "2026-11-07 14:30", "autore": "Luca", "testo": "pranzo del lunedì troppo abbondante" }
  ]
}
```

L'ultima nota è in fondo. Si vedono anche nella webapp (scheda 📝 Note, in cima). Dopo aver aggiornato il
piano, svuota `elenco` (`[]`) e lascia `_commento`.

## Profili di default

`CHAT_PROFILI=111111111:luca,222222222:cecilia` nel `.env`: ognuno vede il proprio piano e le sue note
risultano firmate con il suo nome. Chi non è elencato vede entrambi. `/profilo` lo cambia fino al riavvio.

## Avvio senza Docker (test locale)

Dalla radice della repo:

```bash
export TELEGRAM_TOKEN=...            # da @BotFather
export ALLOWED_CHAT_IDS=111111111,222222222
export CHAT_PROFILI=111111111:luca,222222222:cecilia
export DIETA_PLANS_PATH=$PWD/data/plans.json
uv run --no-project --with-requirements telegram_agent/requirements.txt python telegram_agent/bot.py
```

## Log

`docker compose logs -f telegram-agent`:

- `[user_id] tu › /cena domani` comando o messaggio ricevuto
- `[user_id] bot › 245 caratteri` risposta inviata
- `[user_id] 📝 nota salvata (3 totali)`
- `🚫 Accesso negato ...` / `🚫 Ignorato messaggio da chat non privata ...` tentativi bloccati
