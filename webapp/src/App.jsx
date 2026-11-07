import { useLocalStorage } from './lib/hooks'
import { DAY_SHORT, MONTHS, PROFILES, suggestedWeek, todayIndex } from './lib/data'
import { DayMenu, Notes, ShoppingList, SideBySide } from './components/Views'

const TABS = [
  { id: 'menu', label: 'Menu', icon: '🍽️' },
  { id: 'insieme', label: 'Insieme', icon: '👫' },
  { id: 'spesa', label: 'Spesa', icon: '🛒' },
  { id: 'note', label: 'Note', icon: '📝' },
]

const now = new Date()

export default function App() {
  const [profileId, setProfileId] = useLocalStorage('dieta:profilo', 'luca')
  const [tab, setTab] = useLocalStorage('dieta:tab', 'menu')
  const [monthIdx, setMonthIdx] = useLocalStorage('dieta:mese', now.getMonth())
  const [weekId, setWeekId] = useLocalStorage('dieta:settimana', suggestedWeek(now))
  const [dayIdx, setDayIdx] = useLocalStorage('dieta:giorno', todayIndex(now))
  const [checked, setChecked] = useLocalStorage('dieta:spesa', {})

  const goToday = () => {
    setMonthIdx(now.getMonth())
    setWeekId(suggestedWeek(now))
    setDayIdx(todayIndex(now))
  }
  const shiftMonth = (d) => setMonthIdx((m) => (m + d + 12) % 12)

  const showProfile = tab === 'menu' || tab === 'note'
  const showDays = tab === 'menu' || tab === 'insieme'

  return (
    <div className="app">
      <header className="topbar">
        <h1>
          <span aria-hidden="true">🥗</span> Piano alimentare
        </h1>
        <button type="button" className="btn-ghost small" onClick={goToday}>
          Oggi
        </button>
      </header>

      <nav className="tabs" aria-label="Sezioni">
        {TABS.map((t) => (
          <button
            key={t.id}
            type="button"
            className={tab === t.id ? 'active' : ''}
            aria-current={tab === t.id ? 'page' : undefined}
            onClick={() => setTab(t.id)}
          >
            <span aria-hidden="true">{t.icon}</span>
            {t.label}
          </button>
        ))}
      </nav>

      <div className="controls">
        {showProfile && (
          <div className="segmented profile" role="group" aria-label="Profilo">
            {Object.values(PROFILES).map((p) => (
              <button
                key={p.id}
                type="button"
                className={profileId === p.id ? 'active' : ''}
                style={{ '--accent': p.color }}
                onClick={() => setProfileId(p.id)}
              >
                {p.name} <small>{p.target} kcal</small>
              </button>
            ))}
          </div>
        )}

        <div className="row">
          <div className="month-nav">
            <button type="button" aria-label="Mese precedente" onClick={() => shiftMonth(-1)}>
              ‹
            </button>
            <select value={monthIdx} onChange={(e) => setMonthIdx(Number(e.target.value))} aria-label="Mese">
              {MONTHS.map((m, i) => (
                <option key={m} value={i}>
                  {m}
                </option>
              ))}
            </select>
            <button type="button" aria-label="Mese successivo" onClick={() => shiftMonth(1)}>
              ›
            </button>
          </div>
          <div className="segmented week" role="group" aria-label="Settimana">
            {['A', 'B'].map((w) => (
              <button key={w} type="button" className={weekId === w ? 'active' : ''} onClick={() => setWeekId(w)}>
                Sett. {w}
              </button>
            ))}
          </div>
        </div>

        {showDays && (
          <div className="days" role="group" aria-label="Giorno">
            {DAY_SHORT.map((d, i) => (
              <button
                key={d}
                type="button"
                className={`${dayIdx === i ? 'active' : ''}${i === 6 ? ' sunday-btn' : ''}`}
                onClick={() => setDayIdx(i)}
              >
                {d}
              </button>
            ))}
          </div>
        )}
        <p className="hint small muted">
          Alternare le settimane A–B–A–B nel mese. Settimana suggerita oggi: <strong>{suggestedWeek(now)}</strong>.
        </p>
      </div>

      <main>
        {tab === 'menu' && <DayMenu profileId={profileId} monthIdx={monthIdx} weekId={weekId} dayIdx={dayIdx} />}
        {tab === 'insieme' && <SideBySide monthIdx={monthIdx} weekId={weekId} dayIdx={dayIdx} />}
        {tab === 'spesa' && (
          <ShoppingList monthIdx={monthIdx} weekId={weekId} checked={checked} setChecked={setChecked} />
        )}
        {tab === 'note' && <Notes profileId={profileId} monthIdx={monthIdx} />}
      </main>

      <footer className="muted small">
        Bozza non clinica da validare con un dietista. Dati estratti dai piani Markdown in <code>piani/</code>.
      </footer>
    </div>
  )
}
