# Chat da terminale con i tool della dieta

Collega un modello locale con API OpenAI-compatibile (es. `llama-server` di llama.cpp) al server MCP in `../mcp_server/`.
Modello di default: **Qwen3.8-27B** servito da `llama-server` su `192.168.1.35:8082` (nome modello `qwen`, modificabile con `--model` o `LLM_MODEL`).
Il programma avvia da solo il server MCP, chiede l'elenco dei tool e lo passa al modello: non serve definire niente a mano.

## 1. Verifica che il modello risponda

```bash
curl http://192.168.1.35:8082/v1/models
```

`llama-server` deve essere avviato con `--jinja`, altrimenti non gestisce le chiamate ai tool.

## 2. Avvio (senza venv, con uv)

Dalla radice della repo:

```bash
uv run --no-project --with "mcp>=1.0.0" --with httpx python chat_cli/chat.py
```

Opzioni utili:

| Opzione | Significato |
|---|---|
| `--url http://IP:PORTA/v1` | URL del modello (default `http://192.168.1.35:8082/v1`, oppure variabile `LLM_URL`) |
| `-q "cosa mangio oggi?"` | una sola domanda, poi esce |
| `--tools` | stampa lo schema dei tool che riceve il modello ed esce (non contatta il modello) |
| `--temperature 0.3` | creatività del modello |

Comandi nella chat: `/tool` (elenco tool), `/reset` (azzera la cronologia), `/esci`.

Ogni chiamata a un tool viene mostrata così: `🔧 cosa_mangio_oggi({"profilo": "luca"})`.

## Esempi di domande

- Cosa mangio oggi? (Luca)
- Cosa deve comprare per i prossimi 3 giorni per tutti e due?
- Confronta il menu di oggi di Luca e Cecilia
- Sostituisci la cena di oggi di Luca con 120 g di riso e 200 g di zucchine
- Aggiungi una nota al pranzo di oggi di Cecilia: "mangiato fuori"
- Che frutta è di stagione a dicembre?

## Note

- Il contesto è di 8192 token (`-c 8192`). La cronologia viene tenuta corta e i risultati molto lunghi vengono troncati; se le risposte risultano tagliate o il modello "dimentica", avvia `llama-server` con `-c 16384`.
- Le modifiche (`modifica_pasto`, `aggiungi_nota_pasto`) vengono scritte in `data/plans.json`: la webapp le vede al prossimo caricamento.
