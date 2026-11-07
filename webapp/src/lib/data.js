import plans from '../data/plans.json'

export { plans }

export const PROFILES = {
  luca: {
    id: 'luca',
    name: 'Luca',
    target: 2000,
    color: 'var(--luca)',
    // Esigenze indicate dall'utente per il profilo
    conditions: ['Reflusso severo'],
  },
  cecilia: {
    id: 'cecilia',
    name: 'Cecilia',
    target: 1600,
    color: 'var(--cecilia)',
    conditions: ['Senza glutine', 'Intolleranza al lattosio'],
  },
}

export const MEALS = [
  { key: 'colazione', label: 'Colazione', icon: '☕' },
  { key: 'spuntinoMattina', label: 'Spuntino mattina', icon: '🍐' },
  { key: 'pranzo', label: 'Pranzo', icon: '🍝' },
  { key: 'spuntinoPomeriggio', label: 'Spuntino pomeriggio', icon: '🥝' },
  { key: 'cena', label: 'Cena', icon: '🍲' },
]

export const MONTHS = plans.luca.months.map((m) => m.name)
export const DAYS = ['Lunedì', 'Martedì', 'Mercoledì', 'Giovedì', 'Venerdì', 'Sabato']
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

export const PROFILE_FLAG_MAP = {
  cecilia: ['glutine', 'lattosio'],
  luca: [],
}

export function flagsFor(profileId, food) {
  const relevant = PROFILE_FLAG_MAP[profileId] || []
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
