# Webapp piano alimentare — Luca & Cecilia

Webapp React (Vite) per consultare i piani alimentari stagionali di Luca (~2000 kcal) e Cecilia (~1600 kcal).

## Funzionalità
- **Menu**: selezione profilo, mese (Gennaio–Dicembre), settimana A/B/C/D e giorno; 5 pasti con grammi e kcal per alimento. Domenica libera.
- **Insieme**: i due profili affiancati, con le quantità totali da cucinare per pranzo e cena (stessi ingredienti, porzioni diverse).
- **Spesa**: lista congiunta lunedì–sabato con checkbox salvate nel browser (localStorage).
- **Note**: stagionalità del mese, esclusioni, avvertenze sul reflusso, uso e limiti, metodo di calcolo.

## Dati
L'unica fonte di verità è **`../data/plans.json`** (alla radice della repo): per cambiare un pasto,
la lista della spesa, la stagionalità o le note di un profilo si modifica solo quel file.
La webapp lo importa tramite l'alias Vite `@data` (vedi `vite.config.js`); in sviluppo (`npm run dev`)
le modifiche vengono ricaricate automaticamente, per la build di produzione rilanciare `npm run build`.
Lo stesso file è letto dal bot Telegram (`../telegram_agent/`), che vi aggiunge le note (scheda 📝 Note).


## Sviluppo
```bash
npm install
npm run dev      # sviluppo
npm run build    # build di produzione in dist/
npm run preview  # anteprima della build
```

> Bozza non clinica: validare con un dietista.


## Backup e caricamento del piano

- **⬇ Scarica**: scarica il piano attuale come `plans_backup_AAAA-MM-GG.json` (backup).
- **⬆ Carica** (solo con `npm run dev`): sceglie un file JSON, lo valida (JSON valido con il campo
  `profili`) e **sovrascrive `data/plans.json`** con scrittura atomica; la pagina si aggiorna da sola.
  Prima di caricare, scarica un backup; dopo, fai commit con git per tenere traccia delle modifiche.
- Nella build di produzione il piano è incluso nel bundle, quindi "Carica" è nascosto.
