import { useState } from 'react'
import { formatKcal, formatQty } from '../lib/data'
import plansRaw from '@data/plans.json'

// Ricette in data/plans.json → note.ricette: [{titolo, ingredienti: [{nome, quantita_g, kcal}]}]
const rawRecipes = plansRaw?.note?.ricette ?? []
// Campi extra (es. kcal_base, note) sono opzionali; chiavi sconosciute ignorate.
const recipes = (Array.isArray(rawRecipes) ? rawRecipes : []).map((r, i) => {
  const ingredienti = (Array.isArray(r?.ingredienti) ? r.ingredienti : []).filter((it) => it && typeof it === 'object')
  return {
    id: i + 1, // stessa numerazione del bot Telegram (/ricetta N)
    titolo: String(r?.titolo || 'Ricetta senza titolo'),
    descrizione: String(r?.descrizione || ''),
    note: typeof r?.note === 'string' ? r.note : '',
    ingredienti,
    kcal: ingredienti.reduce((s, it) => s + (Number(it.kcal) || 0), 0),
  }
})

export default function Recipes() {
  const [query, setQuery] = useState('')
  const q = query.trim().toLowerCase()
  const list = q
    ? recipes.filter(
        (r) => r.titolo.toLowerCase().includes(q) || r.ingredienti.some((it) => String(it.nome).toLowerCase().includes(q)),
      )
    : recipes

  if (!recipes.length) {
    return (
      <div className="sunday">
        <h2>Nessuna ricetta</h2>
        <p className="muted">
          Aggiungi le ricette in <code>data/plans.json</code> (sezione <code>note.ricette</code>).
        </p>
      </div>
    )
  }

  return (
    <section className="recipes">
      <input
        type="search"
        className="recipe-search"
        placeholder="Cerca per titolo o ingrediente…"
        aria-label="Cerca ricette"
        value={query}
        onChange={(e) => setQuery(e.target.value)}
      />
      {list.length === 0 && <p className="muted">Nessuna ricetta corrisponde alla ricerca.</p>}
      <div className="meal-grid recipe-grid">
        {list.map((r) => (
          <article key={r.id} className="meal-card recipe-card">
            <header className="meal-head">
              <h3>
                <span aria-hidden="true">🍳</span> {r.titolo}
              </h3>
              <span className="kcal-pill">{formatKcal(r.kcal)} kcal</span>
            </header>
            {r.descrizione && <p className="recipe-desc muted small">{r.descrizione}</p>}
            {r.note && <p className="recipe-desc muted small">📝 {r.note}</p>}
            <ul className="items">
              {r.ingredienti.map((it, i) => (
                <li key={i}>
                  <span className="food">{String(it.nome ?? '?')}</span>
                  <span className="qty">{formatQty(Number(it.quantita_g) || 0, 'g')}</span>
                  <span className="item-kcal">{formatKcal(Number(it.kcal) || 0)} kcal</span>
                </li>
              ))}
            </ul>
          </article>
        ))}
      </div>
    </section>
  )
}
