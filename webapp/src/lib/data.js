// Unica fonte di verità: data/plans.json alla radice della repo (alias Vite "@data").
import source from '@data/plans.json'

export const MEALS = [
  { key: 'colazione', label: 'Colazione', icon: '☕' },
  { key: 'spuntino_mattina', label: 'Spuntino mattina', icon: '🍐' },
  { key: 'pranzo', label: 'Pranzo', icon: '🍝' },
  { key: 'spuntino_pomeriggio', label: 'Spuntino pomeriggio', icon: '🥝' },
  { key: 'cena', label: 'Cena', icon: '🍲' },
]

const MONTH_KEYS = ['gennaio', 'febbraio', 'marzo', 'aprile', 'maggio', 'giugno', 'luglio', 'agosto', 'settembre', 'ottobre', 'novembre', 'dicembre']
const DAY_KEYS = ['lunedi', 'martedi', 'mercoledi', 'giovedi', 'venerdi', 'sabato']
export const DAYS = ['Lunedì', 'Martedì', 'Mercoledì', 'Giovedì', 'Venerdì', 'Sabato']
export const MONTHS = MONTH_KEYS.map((m) => m[0].toUpperCase() + m.slice(1))

/** "150 g" -> { qty: 150, unit: 'g' }; "Bietole (1600 g)" -> { food, qty, unit } */
export function parseQuantita(q) {
  const m = String(q ?? '').trim().match(/^(\d+(?:[.,]\d+)?)\s*(.*)$/)
  return m ? { qty: Number(m[1].replace(',', '.')), unit: m[2] || '' } : { qty: 0, unit: String(q ?? '') }
}
function parseSpesa(s) {
  const m = String(s).match(/^(.*?)\s*\(([^)]*)\)\s*$/)
  return m ? { food: m[1], ...parseQuantita(m[2]) } : { food: String(s), qty: 0, unit: '' }
}
const round1 = (n) => Math.round(n * 10) / 10

/** Converte lo schema di data/plans.json nella struttura interna usata dai componenti. */
function adaptProfile(p) {
  const info = p.info || {}
  return {
    title: info.titolo || `Piano alimentare di ${p.nome}`,
    summary: info.sintesi || [],
    notes: (info.sezioni || []).map((s) => ({ title: s.titolo, paragraphs: s.paragrafi })),
    months: MONTH_KEYS.map((mk, mi) => ({
      name: MONTHS[mi],
      vegetables: p.stagionalita?.[mk]?.verdura || [],
      fruits: p.stagionalita?.[mk]?.frutta || [],
      weeks: ['A', 'B'].map((wk) => {
        const days = DAY_KEYS.map((dk, di) => {
          const d = p.piani?.[mk]?.[wk]?.[dk] || {}
          const meals = {}
          for (const { key } of MEALS) {
            const items = (d[key] || []).map((it) => ({ food: it.nome, ...parseQuantita(it.quantita), kcal: Number(it.kcal) || 0 }))
            meals[key] = { items, kcal: round1(items.reduce((s, it) => s + it.kcal, 0)), note: d.note?.[key] || [] }
          }
          const sum = Object.values(meals).reduce((s, m) => s + m.kcal, 0)
          return { name: DAYS[di], kcal: d.totale_kcal ?? Math.round(sum), meals }
        })
        return {
          id: wk,
          days,
          shopping: (p.spesa?.[mk]?.[wk] || []).map(parseSpesa),
          averageKcal: days.reduce((s, d) => s + d.kcal, 0) / days.length,
          sundayNote: 'libera, calorie non predeterminate.',
        }
      }),
    })),
  }
}

/** Note per migliorare il piano (data/plans.json → note.elenco), l'ultima in fondo. */
export const planNotes = Array.isArray(source.note?.elenco) ? source.note.elenco : []

export const plans = Object.fromEntries(Object.entries(source.profili).map(([id, p]) => [id, adaptProfile(p)]))

const COLORS = { luca: 'var(--luca)', cecilia: 'var(--cecilia)' }
export const PROFILES = Object.fromEntries(
  Object.entries(source.profili).map(([id, p]) => [
    id,
    { id, name: p.nome, target: p.kcal_target, note: p.note || '', exclusions: p.esclusioni || [], color: COLORS[id] || 'var(--brand)' },
  ]),
)
export const DAY_SHORT = ['Lun', 'Mar', 'Mer', 'Gio', 'Ven', 'Sab', 'Dom']

/**
 * Classificazione indicativa (non clinica) degli alimenti presenti nei piani che
 * normalmente contengono glutine o lattosio. Serve solo a evidenziare possibili
 * incoerenze con le esigenze del profilo: verificare sempre le etichette.
 */
export const ALLERGEN_FLAGS = {
  'Pasta secca': ['glutine'],
  'Pane bianco': ['glutine'],
  'Oreo Original': ['glutine'],
  'Latte intero': ['lattosio'],
  'Yogurt bianco intero': ['lattosio'],
  'Ricotta vaccina': ['lattosio'],
}

export function flagsFor(profileId, food) {
  // Le esclusioni si leggono dal campo "esclusioni" del profilo in data/plans.json
  const relevant = PROFILES[profileId]?.exclusions || []
  return (ALLERGEN_FLAGS[food] || []).filter((f) => relevant.includes(f))
}

export function getWeek(profileId, monthIdx, weekId) {
  return plans[profileId].months[monthIdx].weeks.find((w) => w.id === weekId)
}

export function getDay(profileId, monthIdx, weekId, dayIdx) {
  return getWeek(profileId, monthIdx, weekId)?.days[dayIdx] ?? null
}

export function formatQty(qty, unit) {
  const n = Number.isInteger(qty) ? qty : qty.toFixed(1).replace('.', ',')
  return `${n} ${unit}`
}

export function formatKcal(k) {
  return Math.round(k).toLocaleString('it-IT')
}

/** Settimana suggerita: alternanza A–B–A–B per lunedì del mese (la prima settimana è A). */
export function suggestedWeek(date = new Date()) {
  let mondays = 0
  for (let d = 1; d <= date.getDate(); d++) {
    if (new Date(date.getFullYear(), date.getMonth(), d).getDay() === 1) mondays++
  }
  const idx = Math.max(mondays, 1) - 1
  return idx % 2 === 0 ? 'A' : 'B'
}

/** 0 = lunedì … 6 = domenica */
export function todayIndex(date = new Date()) {
  return (date.getDay() + 6) % 7
}

/** Somma per ingrediente delle porzioni di due pasti (stessi ingredienti per entrambi). */
export function combineItems(a = [], b = []) {
  const map = new Map()
  for (const it of [...a, ...b]) {
    const key = `${it.food}|${it.unit}`
    const prev = map.get(key)
    map.set(key, prev ? { ...prev, qty: prev.qty + it.qty } : { food: it.food, unit: it.unit, qty: it.qty })
  }
  return [...map.values()]
}

/** Alimenti del piano che contrastano con le esigenze del profilo. */
export function conflictingFoods(profileId) {
  const found = new Map()
  for (const m of plans[profileId].months)
    for (const w of m.weeks)
      for (const d of w.days)
        for (const meal of Object.values(d.meals))
          for (const it of meal.items) {
            const f = flagsFor(profileId, it.food)
            if (f.length) found.set(it.food, f)
          }
  return [...found.entries()].map(([food, flags]) => ({ food, flags }))
}
