# Dietista Luca & Cecilia

Piani alimentari stagionali di Luca (~2000 kcal) e Cecilia (~1600 kcal).

| Cartella | Contenuto |
|---|---|
| `data/plans.json` | **Unica fonte di verità.** Per aggiornare i piani modificare solo questo file. |
| `webapp/` | Webapp React (Vite) per consultare menu, spesa e note — vedi `webapp/README.md` |
| `mcp_server/` | Server MCP Python per usare i piani da un assistente AI — vedi `mcp_server/README.md` |
| `piani/` | Markdown originali (solo archivio storico: non sono più letti da nessun programma) |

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
