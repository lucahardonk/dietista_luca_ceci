import { useMemo } from 'react'
import MealCard from './MealCard'
import InlineMd from './InlineMd'
import {
  DAYS,
  MEALS,
  PROFILES,
  PROFILE_IDS,
  combineItems,
  conflictingFoods,
  formatKcal,
  formatQty,
  getDay,
  getWeek,
  planNotes,
  plans,
} from '../lib/data'

function SundayFree({ note }) {
  return (
    <div className="sunday">
      <h2>Domenica libera</h2>
      <p>{note || 'Libera, calorie non predeterminate.'}</p>
      <p className="muted">Nessun digiuno compensatorio previsto dal piano.</p>
    </div>
  )
}

/* ---------------------------- Menu giornaliero --------------------------- */
export function DayMenu({ profileId, monthIdx, weekId, dayIdx }) {
  const week = getWeek(profileId, monthIdx, weekId)
  if (dayIdx === 6) return <SundayFree note={week?.sundayNote} />
  const day = week?.days[dayIdx]
  if (!day) return <p className="muted">Nessun dato per questo giorno.</p>
  const profile = PROFILES[profileId]
  const computed = MEALS.reduce((s, m) => s + (day.meals[m.key]?.items.reduce((a, it) => a + it.kcal, 0) ?? 0), 0)
  return (
    <section>
      <div className="day-summary" style={{ '--accent': profile.color }}>
        <div>
          <p className="eyebrow">
            {profile.name} · {DAYS[dayIdx]} · Settimana {weekId}
          </p>
          <p className="big">circa {formatKcal(day.kcal)} kcal</p>
          <p className="muted small">
            Obiettivo ~{formatKcal(profile.target)} kcal · somma alimenti {formatKcal(computed)} kcal · media lun–sab
            della settimana {formatKcal(week.averageKcal)} kcal
          </p>
        </div>
      </div>
      <div className="meal-grid">
        {MEALS.map((m) => (
          <MealCard key={m.key} meal={m} data={day.meals[m.key]} profileId={profileId} />
        ))}
      </div>
    </section>
  )
}

/* ---------------------------- Vista affiancata --------------------------- */
export function SideBySide({ monthIdx, weekId, dayIdx }) {
  // i primi due profili del file (di norma luca e cecilia)
  const ids = PROFILE_IDS.slice(0, 2)
  if (dayIdx === 6) return <SundayFree note={getWeek(ids[0], monthIdx, weekId)?.sundayNote} />
  const days = Object.fromEntries(ids.map((id) => [id, getDay(id, monthIdx, weekId, dayIdx)]).filter(([, d]) => d))
  if (!Object.keys(days).length) return <p className="muted">Nessun dato per questo giorno.</p>
  return (
    <section>
      <div className="pair-totals">
        {Object.entries(days).map(([id, d]) => (
          <div key={id} className="pair-total" style={{ '--accent': PROFILES[id].color }}>
            <span>{PROFILES[id].name}</span>
            <strong>circa {formatKcal(d.kcal)} kcal</strong>
          </div>
        ))}
      </div>
      {MEALS.map((m) => {
        const entries = Object.entries(days).map(([id, d]) => [id, d.meals[m.key]])
        const shared = (m.key === 'pranzo' || m.key === 'cena') && entries.length > 1
        return (
          <div key={m.key} className="pair-row">
            <div className="pair-cols">
              {entries.map(([id, data]) => (
                <MealCard key={id} meal={m} data={data} profileId={id} compact />
              ))}
            </div>
            {shared && (
              <div className="cook-box">
                <h4>👩‍🍳 Da preparare per entrambi ({m.label.toLowerCase()})</h4>
                <ul>
                  {combineItems(entries[0][1]?.items, entries[1][1]?.items).map((it) => (
                    <li key={`${it.food}|${it.unit}`}>
                      <span>{it.food}</span>
                      <strong>{formatQty(it.qty, it.unit)}</strong>
                    </li>
                  ))}
                </ul>
                <p className="muted small">Stessi ingredienti, porzioni diverse: dividere secondo le quantità sopra.</p>
              </div>
            )}
          </div>
        )
      })}
    </section>
  )
}

/* --------------------------- Lista della spesa --------------------------- */
export function ShoppingList({ monthIdx, weekId, checked, setChecked }) {
  const firstId = PROFILE_IDS[0]
  const month = plans[firstId]?.months[monthIdx]
  const items = getWeek(firstId, monthIdx, weekId)?.shopping ?? []
  if (!month) return <p className="muted">Nessuna lista della spesa disponibile.</p>
  const prefix = `${month.name}:${weekId}:`
  const done = items.filter((it) => checked[prefix + it.food]).length

  const toggle = (food) =>
    setChecked((prev) => {
      const next = { ...prev }
      if (next[prefix + food]) delete next[prefix + food]
      else next[prefix + food] = true
      return next
    })
  const reset = () =>
    setChecked((prev) => Object.fromEntries(Object.entries(prev).filter(([k]) => !k.startsWith(prefix))))

  return (
    <section>
      <div className="shop-head">
        <div>
          <h2>
            Spesa congiunta · {month.name} · Settimana {weekId}
          </h2>
          <p className="muted small">Per entrambi, lunedì–sabato, pesi netti (considerare scarti e confezioni).</p>
        </div>
        <button type="button" className="btn-ghost" onClick={reset} disabled={!done}>
          Azzera
        </button>
      </div>
      <div className="progress" aria-label={`${done} di ${items.length} acquistati`}>
        <div style={{ width: `${items.length ? (done / items.length) * 100 : 0}%` }} />
      </div>
      <p className="small muted">
        {done} di {items.length} articoli presi
      </p>
      <ul className="shop-list">
        {items.map((it) => {
          const on = !!checked[prefix + it.food]
          return (
            <li key={`${it.food}|${it.unit}`} className={on ? 'done' : ''}>
              <label>
                <input type="checkbox" checked={on} onChange={() => toggle(it.food)} />
                <span className="food">{it.food}</span>
                <span className="qty">{formatQty(it.qty, it.unit)}</span>
              </label>
            </li>
          )
        })}
      </ul>
    </section>
  )
}

/* ---------------------------------- Note --------------------------------- */
export function Notes({ profileId, monthIdx }) {
  const conflicts = useMemo(() => conflictingFoods(profileId), [profileId])
  const plan = plans[profileId]
  const profile = PROFILES[profileId]
  if (!plan || !profile) return <p className="muted">Profilo non disponibile.</p>
  const month = plan.months[monthIdx]
  const reflux = plan.notes.find((n) => n.title.startsWith('Reflusso'))
  const others = plan.notes.filter((n) => n !== reflux)

  return (
    <section className="notes">
      <div className="note-card user-notes">
        <h3>📝 Note per migliorare il piano ({planNotes.length})</h3>
        {planNotes.length === 0 ? (
          <p className="muted">Nessuna nota. Aggiungile da Telegram con <code>/note testo</code>.</p>
        ) : (
          <ul>
            {planNotes.map((n, i) => (
              <li key={i}>
                <span className="muted small">
                  {n.data} · {n.autore}
                </span>
                <span>{n.testo}</span>
              </li>
            ))}
          </ul>
        )}
      </div>

      <div className="note-card accent">
        <h2>{plan.title}</h2>
        {plan.summary.map((p, i) => (
          <p key={i}>
            <InlineMd text={p} />
          </p>
        ))}
      </div>

      <div className="note-card">
        <h3>🌱 Stagionalità — {month.name}</h3>
        <p>
          <strong>Ortaggi:</strong> {month.vegetables.join(', ')}
        </p>
        <p>
          <strong>Frutta:</strong> {month.fruits.join(', ')}
        </p>
      </div>

      <div className="note-card">
        <h3>🚫 Esigenze ed esclusioni — {profile.name}</h3>
        <p>
          <strong>Esigenze del profilo:</strong> {profile.note || '—'}
        </p>
        {plan.summary[1] && (
          <p>
            <strong>Esclusioni indicate nel piano:</strong> <InlineMd text={plan.summary[1]} />
          </p>
        )}
        {conflicts.length > 0 && (
          <div className="warning">
            <strong>⚠️ Da verificare con il dietista:</strong> il piano di {profile.name} contiene alimenti che
            normalmente includono {[...new Set(conflicts.flatMap((c) => c.flags))].join(' e ')}:{' '}
            {conflicts.map((c) => `${c.food} (${c.flags.join(', ')})`).join('; ')}. Valutare versioni senza glutine /
            senza lattosio e controllare le etichette: le kcal possono cambiare.
          </div>
        )}
      </div>

      {reflux && (
        <div className="note-card reflux">
          <h3>🔥 {reflux.title}</h3>
          {reflux.paragraphs.map((p, i) => (
            <p key={i}>
              <InlineMd text={p} />
            </p>
          ))}
        </div>
      )}

      {others.map((n) => (
        <details key={n.title} className="note-card">
          <summary>{n.title}</summary>
          {n.paragraphs.map((p, i) => (
            <p key={i}>
              <InlineMd text={p} />
            </p>
          ))}
        </details>
      ))}
    </section>
  )
}
