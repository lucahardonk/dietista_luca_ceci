import { useRef, useState } from 'react'
import { useLocalStorage } from './lib/hooks'
import { DAY_SHORT, MONTHS, PROFILES, PROFILE_IDS, loadReport, suggestedWeek, todayIndex } from './lib/data'
import { describeValidation, validatePlan } from './lib/normalize'
import { DayMenu, Notes, ShoppingList, SideBySide } from './components/Views'
import Recipes from './components/Recipes'
import ErrorBoundary from './components/ErrorBoundary'
import { resetLocalState } from './lib/recovery'
import plansRaw from '@data/plans.json'

const TABS = [
  { id: 'menu', label: 'Menu', icon: '🍽️' },
  { id: 'insieme', label: 'Insieme', icon: '👫' },
  { id: 'spesa', label: 'Spesa', icon: '🛒' },
  { id: 'ricette', label: 'Ricette', icon: '🍳' },
  { id: 'note', label: 'Note', icon: '📝' },
]

const TAB_IDS = TABS.map((t) => t.id)
const now = new Date()
// validatori per i valori salvati in localStorage: un valore corrotto torna al default
const isMonth = (v) => Number.isInteger(v) && v >= 0 && v <= 11
const isDay = (v) => Number.isInteger(v) && v >= 0 && v <= 6
const isWeek = (v) => ['A', 'B', 'C', 'D'].includes(v)
const IS_DEV = import.meta.env.DEV

function downloadJson() {
  const blob = new Blob([JSON.stringify(plansRaw, null, 2)], { type: 'application/json' })
  const a = document.createElement('a')
  a.href = URL.createObjectURL(blob)
  const ts = new Date().toISOString().slice(0, 10)
  a.download = `plans_backup_${ts}.json`
  document.body.appendChild(a)
  a.click()
  a.remove()
  // revoca ritardata: alcuni browser annullano il nome file se l'URL sparisce subito
  setTimeout(() => URL.revokeObjectURL(a.href), 1000)
}

export default function App() {
  const [profileId, setProfileId] = useLocalStorage('dieta:profilo', PROFILE_IDS[0] ?? 'luca', (v) => PROFILE_IDS.includes(v))
  const [uploadStatus, setUploadStatus] = useState(null) // null | 'ok' | 'err'
  const [uploadMsg, setUploadMsg] = useState('')
  const fileRef = useRef()

  async function handleUpload(e) {
    const file = e.target.files?.[0]
    e.target.value = ''
    if (!file) return
    setUploadStatus(null)
    let text
    try { text = await file.text() } catch { setUploadStatus('err'); setUploadMsg('Impossibile leggere il file.'); return }
    let parsed
    try {
      parsed = JSON.parse(text)
    } catch (err) {
      console.error('[dieta] Upload rifiutato: JSON malformato.', err)
      setUploadStatus('err'); setUploadMsg(`File non valido: JSON malformato (${err.message}).`); return
    }
    let report
    try {
      report = validatePlan(parsed)
    } catch (err) {
      console.error('[dieta] Upload rifiutato: validazione fallita.', err)
      setUploadStatus('err'); setUploadMsg(`File non valido: ${err.message}`); return
    }
    if (report.warnings.length) console.warn(`[dieta] Avvisi sul file caricato (${report.warnings.length}):`, report.warnings)
    if (!report.ok) {
      console.error('[dieta] Upload rifiutato:', report.errors)
      setUploadStatus('err'); setUploadMsg(`File rifiutato: ${describeValidation(report)}`); return
    }
    try {
      const r = await fetch('/api/upload-plans', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: text })
      const data = await r.json()
      if (data.ok) {
        setUploadStatus('ok')
        setUploadMsg(`Piano caricato ✓ — la pagina si aggiornerà automaticamente.${report.warnings.length ? ` (${report.warnings.length} avvisi: vedi console F12)` : ''}`)
      } else {
        console.error('[dieta] Upload rifiutato dal server:', data.error)
        setUploadStatus('err'); setUploadMsg(`File rifiutato dal server: ${data.error || 'errore sconosciuto.'}`)
      }
    } catch (err) {
      console.error('[dieta] Upload fallito:', err)
      setUploadStatus('err'); setUploadMsg('Endpoint non disponibile: riavvia con npm run dev.')
    }
  }
  const [tab, setTab] = useLocalStorage('dieta:tab', 'menu', (v) => TAB_IDS.includes(v))
  const [monthIdx, setMonthIdx] = useLocalStorage('dieta:mese', now.getMonth(), isMonth)
  const [weekId, setWeekId] = useLocalStorage('dieta:settimana', suggestedWeek(now), isWeek)
  const [dayIdx, setDayIdx] = useLocalStorage('dieta:giorno', todayIndex(now), isDay)
  const [checked, setChecked] = useLocalStorage('dieta:spesa', {}, (v) => v !== null && typeof v === 'object' && !Array.isArray(v))
  const noProfiles = PROFILE_IDS.length === 0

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
        <div className="topbar-actions">
          <button type="button" className="btn-ghost small" onClick={goToday}>Oggi</button>
          <button type="button" className="btn-ghost small" title="Scarica plans.json (backup)" onClick={downloadJson}>⬇ Scarica</button>
          {IS_DEV && (
            <>
              <button type="button" className="btn-ghost small" title="Carica plans.json modificato" onClick={() => { setUploadStatus(null); fileRef.current?.click() }}>⬆ Carica</button>
              <input ref={fileRef} type="file" accept=".json,application/json" style={{ display: 'none' }} onChange={handleUpload} />
            </>
          )}
        </div>
      </header>
      {uploadStatus && (
        <div className={`upload-banner ${uploadStatus}`} role="alert">
          {uploadMsg}
          <button type="button" aria-label="Chiudi" onClick={() => setUploadStatus(null)}>✕</button>
        </div>
      )}

      {!loadReport.ok && (
        <div className="upload-banner err" role="alert">
          ⚠️ <span>data/plans.json non è valido: {describeValidation(loadReport)}{IS_DEV ? ' Carica un file corretto con ⬆ Carica.' : ''}</span>
        </div>
      )}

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

      {tab !== 'ricette' && (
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
                {p.name} <small>~{p.target} kcal</small>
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
            {['A', 'B', 'C', 'D'].map((w) => (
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
          Alternare le settimane A–B–C–D nel mese. Settimana suggerita oggi: <strong>{suggestedWeek(now)}</strong>.
        </p>
      </div>
      )}

      <main>
        <ErrorBoundary key={`${tab}-${profileId}-${monthIdx}-${weekId}-${dayIdx}`} area={tab} compact>
        {noProfiles ? (
          <div className="sunday">
            <h2>Nessun piano da mostrare</h2>
            <p className="muted">Il file data/plans.json non contiene profili utilizzabili.</p>
          </div>
        ) : (<>
        {tab === 'menu' && <DayMenu profileId={profileId} monthIdx={monthIdx} weekId={weekId} dayIdx={dayIdx} />}
        {tab === 'insieme' && <SideBySide monthIdx={monthIdx} weekId={weekId} dayIdx={dayIdx} />}
        {tab === 'spesa' && (
          <ShoppingList monthIdx={monthIdx} weekId={weekId} checked={checked} setChecked={setChecked} />
        )}
        {tab === 'ricette' && <Recipes />}
        {tab === 'note' && <Notes profileId={profileId} monthIdx={monthIdx} />}
        </>)}
        </ErrorBoundary>
      </main>

      <footer className="muted small">
        Bozza non clinica da validare con un dietista. Dati da <code>data/plans.json</code>.{' '}
        <button type="button" className="link-btn" onClick={resetLocalState} title="Cancella le preferenze salvate nel browser (dieta:*)">
          Azzera impostazioni locali
        </button>
      </footer>
    </div>
  )
}
