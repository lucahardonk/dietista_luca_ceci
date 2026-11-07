# Webapp piano alimentare — Luca & Cecilia

Webapp React (Vite) per consultare i piani alimentari stagionali di Luca (~2000 kcal) e Cecilia (~1600 kcal).

## Funzionalità
- **Menu**: selezione profilo, mese (Gennaio–Dicembre), settimana A/B e giorno; 5 pasti con grammi e kcal per alimento. Domenica libera.
- **Insieme**: i due profili affiancati, con le quantità totali da cucinare per pranzo e cena (stessi ingredienti, porzioni diverse).
- **Spesa**: lista congiunta lunedì–sabato con checkbox salvate nel browser (localStorage).
- **Note**: stagionalità del mese, esclusioni, avvertenze sul reflusso, uso e limiti, metodo di calcolo.

## Dati
L'unica fonte di verità è **`../data/plans.json`** (alla radice della repo): per cambiare un pasto,
la lista della spesa, la stagionalità o le note di un profilo si modifica solo quel file.
La webapp lo importa tramite l'alias Vite `@data` (vedi `vite.config.js`); in sviluppo (`npm run dev`)
le modifiche vengono ricaricate automaticamente, per la build di produzione rilanciare `npm run build`.
Lo stesso file è letto (e modificato) dal server MCP in `../mcp_server/`.

I Markdown in `../piani/` restano solo come documento storico da cui sono stati estratti i dati iniziali.

## Sviluppo
```bash
npm install
npm run dev      # sviluppo
npm run build    # build di produzione in dist/
npm run preview  # anteprima della build
```

> Bozza non clinica: validare con un dietista.
