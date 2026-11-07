# Webapp piano alimentare — Luca & Cecilia

Webapp React (Vite) per consultare i piani alimentari stagionali di Luca (~2000 kcal) e Cecilia (~1600 kcal).

## Funzionalità
- **Menu**: selezione profilo, mese (Gennaio–Dicembre), settimana A/B e giorno; 5 pasti con grammi e kcal per alimento. Domenica libera.
- **Insieme**: i due profili affiancati, con le quantità totali da cucinare per pranzo e cena (stessi ingredienti, porzioni diverse).
- **Spesa**: lista congiunta lunedì–sabato con checkbox salvate nel browser (localStorage).
- **Note**: stagionalità del mese, esclusioni, avvertenze sul reflusso, uso e limiti, metodo di calcolo.

## Dati
Tutti i dati provengono dai file Markdown in `../piani/`. Lo script `scripts/parse_plans.py`
li converte in `src/data/plans.json` (kcal per alimento calcolate con la tabella
"Valori energetici usati" dei Markdown) e verifica 12 mesi × 2 settimane × 6 giorni × 5 pasti.
Dopo aver modificato un Markdown:

```bash
python3 scripts/parse_plans.py
```

## Sviluppo
```bash
npm install
npm run dev      # sviluppo
npm run build    # build di produzione in dist/
npm run preview  # anteprima della build
```

> Bozza non clinica: validare con un dietista.
