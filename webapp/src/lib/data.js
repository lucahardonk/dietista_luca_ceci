// Unica fonte di verità: data/plans.json alla radice della repo (alias Vite "@data").
import source from '@data/plans.json'
import { DAY_KEYS, MONTH_KEYS, WEEK_IDS, buildRecipeIndex, normalizeMeal, normalizeNotes, parseQuantita, validatePlan } from './normalize'

export const MEALS = [
  { key: 'colazione', label: 'Colazione', icon: '☕' },
  { key: 'spuntino_mattina', label: 'Spuntino mattina', icon: '🍐' },
  { key: 'pranzo', label: 'Pranzo', icon: '🍝' },
  { key: 'spuntino_pomeriggio', label: 'Spuntino pomeriggio', icon: '🥝' },
  { key: 'cena', label: 'Cena', icon: '🍲' },
]

export const DAYS = ['Lunedì', 'Martedì', 'Mercoledì', 'Giovedì', 'Venerdì', 'Sabato']
export const MONTHS = MONTH_KEYS.map((m) => m[0].toUpperCase() + m.slice(1))
export { parseQuantita }

function parseSpesa(s) {
  const m = String(s).match(/^(.*?)\s*\(([^)]*)\)\s*$/)
  return m ? { food: m[1], ...parseQuantita(m[2]) } : { food: String(s), qty: 0, unit: '' }
}
const round1 = (n) => Math.round(n * 10) / 10
const asArray = (v) => (Array.isArray(v) ? v : [])
const asStrings = (v) => asArray(v).map((x) => String(x ?? ''))

/** Converte lo schema di data/plans.json nella struttura interna usata dai componenti.
 *  Tollera pasti come lista di {nome,quantita,kcal}, come dict {ricetta,kcal} o liste miste. */
function adaptProfile(id, p, recipes) {
  const info = p?.info && typeof p.info === 'object' ? p.info : {}
  const warn = (w) => console.warn(`[plans.json] ${id}: ${w}`)
  return {
    title: String(info.titolo || `Piano alimentare di ${p?.nome || id}`),
    summary: asStrings(info.sintesi),
    notes: asArray(info.sezioni)
      .filter((s) => s && typeof s === 'object')
      .map((s) => ({ title: String(s.titolo ?? 'Senza titolo'), paragraphs: asStrings(s.paragrafi) })),
    months: MONTH_KEYS.map((mk, mi) => ({
      name: MONTHS[mi],
      vegetables: asStrings(p?.stagionalita?.[mk]?.verdura),
      fruits: asStrings(p?.stagionalita?.[mk]?.frutta),
      weeks: WEEK_IDS.map((wk) => {
        const days = DAY_KEYS.map((dk, di) => {
          const raw = p?.piani?.[mk]?.[wk]?.[dk]
          const d = raw && typeof raw === 'object' && !Array.isArray(raw) ? raw : {}
          const notes = d.note && typeof d.note === 'object' ? d.note : {}
          const meals = {}
          for (const { key } of MEALS) {
            const items = normalizeMeal(d[key], recipes, (w) => warn(`${mk} ${wk} ${dk} · ${key}: ${w}`))
            meals[key] = { items, kcal: round1(items.reduce((s, it) => s + it.kcal, 0)), note: normalizeNotes(notes[key]) }
          }
          const sum = Object.values(meals).reduce((s, m) => s + m.kcal, 0)
          const tot = Number(d.totale_kcal)
          return { name: DAYS[di], kcal: Number.isFinite(tot) ? tot : Math.round(sum), meals }
        })
        return {
          id: wk,
          days,
          shopping: asArray(p?.spesa?.[mk]?.[wk]).map(parseSpesa),
          averageKcal: days.reduce((s, d) => s + d.kcal, 0) / days.length,
          sundayNote: 'libera, calorie non predeterminate.',
        }
      }),
    })),
  }
}

/** Esito della validazione del file caricato all'avvio (mostrato nell'app se ci sono errori). */
export const loadReport = (() => {
  try {
    return validatePlan(source)
  } catch (e) {
    return { ok: false, errors: [`Errore inatteso durante la validazione: ${e.message}`], warnings: [] }
  }
})()
if (!loadReport.ok) console.error('[plans.json] File non valido:', loadReport.errors)
if (loadReport.warnings.length) console.warn(`[plans.json] ${loadReport.warnings.length} avvisi:`, loadReport.warnings)

const profiliRaw = source && typeof source.profili === 'object' && !Array.isArray(source.profili) && source.profili ? source.profili : {}
const recipeIndex = buildRecipeIndex(source)

/** Note per migliorare il piano (data/plans.json → note.elenco), l'ultima in fondo. */
export const planNotes = asArray(source?.note?.elenco).filter((n) => n && typeof n === 'object')

export const plans = Object.fromEntries(
  Object.entries(profiliRaw).flatMap(([id, p]) => {
    try {
      return [[id, adaptProfile(id, p, recipeIndex)]]
    } catch (e) {
      console.error(`[plans.json] Profilo "${id}" ignorato: impossibile interpretarlo.`, e)
      return []
    }
  }),
)

const COLORS = { luca: 'var(--luca)', cecilia: 'var(--cecilia)' }
export const PROFILES = Object.fromEntries(
  Object.keys(plans).map((id) => {
    const p = profiliRaw[id] || {}
    return [
      id,
      { id, name: String(p.nome || id), target: Number(p.kcal_target) || 0, note: String(p.note || ''), exclusions: asStrings(p.esclusioni), color: COLORS[id] || 'var(--brand)' },
    ]
  }),
)
export const PROFILE_IDS = Object.keys(PROFILES)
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
  return plans[profileId]?.months[monthIdx]?.weeks.find((w) => w.id === weekId) ?? null
}

export function getDay(profileId, monthIdx, weekId, dayIdx) {
  return getWeek(profileId, monthIdx, weekId)?.days[dayIdx] ?? null
}

export function formatQty(qty, unit) {
  if (!Number.isFinite(qty) || qty <= 0) return unit || ''
  const n = Number.isInteger(qty) ? qty : qty.toFixed(1).replace('.', ',')
  return `${n} ${unit}`
}

export function formatKcal(k) {
  return Math.round(Number(k) || 0).toLocaleString('it-IT')
}

/** Settimana suggerita: rotazione A–B–C–D per lunedì del mese (la prima settimana è A;
 *  con 5 lunedì si ricomincia da A). Stessa regola del bot (dieta_core.settimana_per_data). */
export function suggestedWeek(date = new Date()) {
  let mondays = 0
  for (let d = 1; d <= date.getDate(); d++) {
    if (new Date(date.getFullYear(), date.getMonth(), d).getDay() === 1) mondays++
  }
  const idx = Math.max(mondays, 1) - 1
  return WEEK_IDS[idx % WEEK_IDS.length]
}

/** 0 = lunedì … 6 = domenica */
export function todayIndex(date = new Date()) {
  return (date.getDay() + 6) % 7
}

/** Somma per ingrediente delle porzioni di due pasti (stessi ingredienti per entrambi). */
export function combineItems(a = [], b = []) {
  const map = new Map()
  // le ricette si espandono nei loro ingredienti (già riscalati sulla porzione)
  const expand = (list) => list.flatMap((it) => (it.isRecipe && it.ingredients?.length ? it.ingredients : [it]))
  for (const it of [...expand(a), ...expand(b)]) {
    const key = `${it.food}|${it.unit}`
    const prev = map.get(key)
    map.set(key, prev ? { ...prev, qty: prev.qty + it.qty } : { food: it.food, unit: it.unit, qty: it.qty })
  }
  return [...map.values()]
}

/** Alimenti del piano che contrastano con le esigenze del profilo. */
export function conflictingFoods(profileId) {
  const found = new Map()
  for (const m of plans[profileId]?.months ?? [])
    for (const w of m.weeks)
      for (const d of w.days)
        for (const meal of Object.values(d.meals))
          for (const it of meal.items.flatMap((x) => [x, ...(x.ingredients ?? [])])) {
            const f = flagsFor(profileId, it.food)
            if (f.length) found.set(it.food, f)
          }
  return [...found.entries()].map(([food, flags]) => ({ food, flags }))
}
