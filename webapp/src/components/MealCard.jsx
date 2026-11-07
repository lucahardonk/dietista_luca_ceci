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
        {data.items.map((it, i) => {
          const flags = flagsFor(profileId, it.food)
          return (
            <li key={i}>
              <span className="food">
                {it.food}
                {flags.map((f) => (
                  <span key={f} className="flag" title={`Contiene normalmente ${f}: verificare`}>
                    {f}
                  </span>
                ))}
              </span>
              <span className="qty">{formatQty(it.qty, it.unit)}</span>
              <span className="item-kcal">{formatKcal(it.kcal)} kcal</span>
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
