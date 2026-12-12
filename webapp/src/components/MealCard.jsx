import { flagsFor, formatKcal, formatQty } from '../lib/data'

export default function MealCard({ meal, data, profileId, compact = false }) {
  if (!data) return null
  return (
    <article className={`meal-card${compact ? ' compact' : ''}`}>
      <header className="meal-head">
        <h3>
          <span aria-hidden="true">{meal.icon}</span> {meal.label}
        </h3>
        <span className="kcal-pill">{formatKcal(data.kcal)} kcal</span>
      </header>
      <ul className="items">
        {data.items.length === 0 && <li className="muted small">Nessun alimento indicato.</li>}
        {data.items.map((it, i) => {
          const flags = flagsFor(profileId, it.food)
          return (
            <li key={i} className={it.isRecipe ? 'recipe-item' : undefined}>
              <span className="food">
                {it.isRecipe && <span aria-hidden="true">🍳 </span>}
                {it.food}
                {it.isRecipe && it.recipeId && <span className="muted small"> (ricetta n. {it.recipeId})</span>}
                {flags.map((f) => (
                  <span key={f} className="flag" title={`Contiene normalmente ${f}: verificare`}>
                    {f}
                  </span>
                ))}
              </span>
              <span className="qty">{formatQty(it.qty, it.unit)}</span>
              <span className="item-kcal">{formatKcal(it.kcal)} kcal</span>
              {it.isRecipe && it.ingredients?.length > 0 && !compact && (
                <span className="recipe-ingredients muted small">
                  {it.ingredients.map((g) => `${g.food} ${formatQty(g.qty, g.unit)}`).join(' · ')}
                </span>
              )}
            </li>
          )
        })}
      </ul>
      {data.note?.length > 0 && (
        <ul className="meal-notes">
          {data.note.map((n, i) => (
            <li key={i}>
              📝 {typeof n === 'string' ? n : n.testo}
              {n.data && <span className="muted"> · {n.data}</span>}
            </li>
          ))}
        </ul>
      )}
    </article>
  )
}
