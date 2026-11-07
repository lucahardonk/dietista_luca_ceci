# Dietista Luca & Cecilia

Piani alimentari stagionali di Luca (~2000 kcal) e Cecilia (~1600 kcal).

| Cartella | Contenuto |
|---|---|
| `data/plans.json` | **Unica fonte di verità.** Per aggiornare i piani modificare solo questo file. |
| `webapp/` | Webapp React (Vite) per consultare menu, spesa e note — vedi `webapp/README.md` |
| `mcp_server/` | (opzionale, secondario) Server MCP per un assistente AI; riusa `telegram_agent/dieta_core.py` — vedi `mcp_server/README.md` |
| `chat_cli/` | Chat da terminale con l'AI locale (Qwen3.8-27B su `192.168.1.35:8082`) |
| `telegram_agent/` | **Bot Telegram principale**, senza LLM né MCP: frasi libere, bottoni, menu, kcal, spesa, `/note` (whitelist di 2 utenti) — vedi `telegram_agent/README.md` |
| `docker-compose.yml` | Avvio di webapp + bot Telegram in Docker — vedi [DOCKER.md](DOCKER.md) |

## Struttura di `data/plans.json`

```
profili.<luca|cecilia>
  nome, kcal_target, note, esclusioni
  info            titolo, sintesi, sezioni (note del piano), valori_energetici_kcal_100g
  piani.<mese>.<A|B>.<lunedi…sabato>
      colazione | spuntino_mattina | pranzo | spuntino_pomeriggio | cena: [{nome, quantita, kcal}]
      totale_kcal
      note (facoltativo): {<pasto>: [{data, testo}]}
  spesa.<mese>.<A|B>: ["Alimento (quantità)", …]   lista congiunta lun–sab per entrambi
  stagionalita.<mese>: {frutta: […], verdura: […]}
```

Mesi in minuscolo senza accenti (`gennaio`…`dicembre`), giorni senza accenti (`lunedi`…`sabato`).
Se si cambia un pasto a mano, aggiornare anche `totale_kcal` (il server MCP lo fa da solo).
Dopo una modifica, riavviare/ricaricare la webapp (in `npm run dev` si aggiorna da sola).

> Bozza non clinica da validare con un dietista.

## Chat da terminale con AI locale

`chat_cli/` collega un modello locale (Qwen3.8-27B su llama-server `http://192.168.1.35:8082/v1`, API OpenAI-compatibile) ai tool MCP. Vedi [chat_cli/README.md](chat_cli/README.md).

```bash
uv run --no-project --with "mcp>=1.0.0" --with httpx python chat_cli/chat.py
```
