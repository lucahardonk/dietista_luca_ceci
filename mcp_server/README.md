# Server MCP — Dieta Luca & Cecilia

Server [MCP](https://modelcontextprotocol.io) in Python che permette a un assistente AI (Claude Desktop,
o un'AI locale come Ollama tramite un client MCP) di consultare e modificare i piani alimentari.

Legge e scrive **solo** `../data/plans.json` (la fonte di verità condivisa con la webapp).
Il file viene riletto a ogni richiesta, quindi anche le modifiche fatte a mano sono subito visibili.
Le scritture sono atomiche (file temporaneo + sostituzione), così il JSON non resta mai a metà.

## Installazione

Serve Python ≥ 3.10.

```bash
cd mcp_server
python3 -m venv .venv && source .venv/bin/activate   # facoltativo ma consigliato
pip install -r requirements.txt
# oppure: uv pip install -r requirements.txt
```

Funziona sia con `mcp` 1.x sia con 2.x.

Prova rapida (il server resta in attesa su stdio; `Ctrl+C` per uscire):

```bash
python mcp_server/server.py
```

## Configurazione in Claude Desktop

Aprire il file di configurazione:
- macOS: `~/Library/Application Support/Claude/claude_desktop_config.json`
- Windows: `%APPDATA%\Claude\claude_desktop_config.json`
- Linux: `~/.config/Claude/claude_desktop_config.json`

e aggiungere (usare percorsi **assoluti**; con il venv, `command` è il python del venv):

```json
{
  "mcpServers": {
    "dieta": {
      "command": "/percorso/dietista_luca_ceci/mcp_server/.venv/bin/python",
      "args": ["/percorso/dietista_luca_ceci/mcp_server/server.py"],
      "env": { "DIETA_TZ": "Europe/Rome" }
    }
  }
}
```

Riavviare Claude Desktop: i 10 strumenti compaiono nell'icona degli strumenti.

### Altri client MCP locali (es. Ollama)

Ollama non parla MCP direttamente: serve un client/bridge MCP (per esempio `mcphost`, `ollmcp`,
Open WebUI con supporto MCP, ecc.). La configurazione è quasi sempre lo stesso blocco `mcpServers`
qui sopra (trasporto **stdio**, comando `python`, argomento il percorso di `server.py`).
Usare un modello che supporta il *tool calling* (es. `qwen2.5`, `llama3.1`).

### Variabili d'ambiente (facoltative)

| Variabile | Default | Uso |
|---|---|---|
| `DIETA_PLANS_PATH` | `../data/plans.json` | Percorso alternativo del file dati (utile per prove su una copia) |
| `DIETA_TZ` | `Europe/Rome` | Fuso orario per calcolare "oggi" |

## Strumenti disponibili

| Tool | Cosa fa |
|---|---|
| `cosa_mangio_oggi(profilo)` | Menu di oggi con grammi e kcal |
| `lista_spesa(profilo, giorni=7)` | Spesa per i prossimi N giorni (max 14), indicando cosa serve anche all'altro profilo |
| `lista_spesa_comune(giorni=7)` | Spesa unica per entrambi; per gli ingredienti in comune: totale da comprare + "(x entrambi)" con ripartizione |
| `modifica_pasto(profilo, giorno, pasto, nuovo_contenuto, mese?, settimana?)` | Sostituisce un pasto e salva; ricalcola il totale kcal del giorno |
| `menu_settimana(profilo)` | Menu lunedì–sabato della settimana corrente con totali e media |
| `confronta_oggi()` | Menu di oggi dei due profili affiancati, con i pasti da cucinare insieme |
| `note_reflusso(profilo="luca")` | Indicazioni sul reflusso e alimenti da evitare/limitare |
| `aggiorna_stagionalita(mese, profilo)` | Frutta e verdura di stagione del mese (sola lettura) |
| `aggiungi_nota_pasto(profilo, giorno, pasto, nota)` | Aggiunge una nota a un pasto e salva |
| `get_profilo_info(profilo)` | Obiettivo kcal, esclusioni, note |

Valori ammessi:
- `profilo`: `luca`, `cecilia`
- `pasto`: `colazione`, `spuntino_mattina`, `pranzo`, `spuntino_pomeriggio`, `cena`
- `giorno`: `oggi`, `domani`, `ieri`, una data `AAAA-MM-GG` oppure `lunedi`…`sabato` (settimana corrente)
- `nuovo_contenuto`: `[{"nome": "Pasta secca", "quantita": "80 g", "kcal": 282}]` — se `kcal` manca viene
  calcolata dalla tabella valori energetici del profilo (se l'alimento è presente), altrimenti viene chiesta.

### Come funzionano date e settimane
- La settimana A/B/C/D segue la stessa regola della webapp: nel mese, la settimana del 1° lunedì è A, poi B, C, D (con 5 lunedì si ricomincia da A).
- La domenica è libera: nessun menu, e non è conteggiata nella lista della spesa.
- I piani sono "giorni-tipo": modificare il pranzo di lunedì 2 novembre (settimana A) cambia il pranzo
  di **tutti** i lunedì A di novembre. Per un giorno-tipo specifico usare `mese` e `settimana`.
- Le note vengono salvate nel giorno-tipo, nel campo `"note": {"pranzo": [{"data": "...", "testo": "..."}]}`,
  e la webapp le mostra sotto il pasto.

## Esempi di domande

- "Cosa mangia Luca oggi?"
- "Fammi la lista della spesa comune per i prossimi 5 giorni."
- "Cosa deve comprare Cecilia questa settimana?"
- "Confronta i menu di oggi: cosa posso cucinare una volta sola per tutti e due?"
- "Mostrami il menu della settimana di Cecilia con la media calorica."
- "Sostituisci la cena di Luca di oggi con merluzzo 160 g, carote 200 g, olio EVO 10 g e pane bianco 100 g."
- "Nel pranzo di domani di Cecilia aggiungi la nota: porto il pranzo al lavoro."
- "Quali frutta e verdura sono di stagione a marzo?"
- "Ricordami le regole per il reflusso di Luca."
- "Quali sono le esclusioni di Cecilia?"

> Bozza non clinica: le modifiche ai piani vanno validate con un dietista.
