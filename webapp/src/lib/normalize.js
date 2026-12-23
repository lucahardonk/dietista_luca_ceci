// Normalizzazione e validazione di data/plans.json.
// Modulo JS puro (nessun import Vite/React): lo usano sia il frontend (data.js, upload)
// sia il dev server (vite.config.js) per rifiutare un upload con un messaggio chiaro.

export const MEAL_KEYS = ['colazione', 'spuntino_mattina', 'pranzo', 'spuntino_pomeriggio', 'cena']
export const MONTH_KEYS = ['gennaio', 'febbraio', 'marzo', 'aprile', 'maggio', 'giugno', 'luglio', 'agosto', 'settembre', 'ottobre', 'novembre', 'dicembre']
export const WEEK_IDS = ['A', 'B', 'C', 'D']
export const DAY_KEYS = ['lunedi', 'martedi', 'mercoledi', 'giovedi', 'venerdi', 'sabato']
export const RECIPE_UNIT = 'porz.'

const isObj = (v) => v !== null && typeof v === 'object' && !Array.isArray(v)
const num = (v) => {
  const n = Number(v)
  return Number.isFinite(n) ? n : 0
}
const str = (v) => (v === null || v === undefined ? '' : String(v))

/** "150 g" -> { qty: 150, unit: 'g' } */
export function parseQuantita(q) {
  const m = str(q).trim().match(/^(\d+(?:[.,]\d+)?)\s*(.*)$/)
  return m ? { qty: Number(m[1].replace(',', '.')), unit: m[2] || '' } : { qty: 0, unit: str(q) }
}

/** Indice delle ricette (note.ricette) per titolo normalizzato. */
export function buildRecipeIndex(source) {
  const list = Array.isArray(source?.note?.ricette) ? source.note.ricette : []
  const idx = new Map()
  list.forEach((r, i) => {
    if (!isObj(r) || !r.titolo) return
    const ingredienti = (Array.isArray(r.ingredienti) ? r.ingredienti : []).filter(isObj)
    const sum = ingredienti.reduce((s, it) => s + num(it.kcal), 0)
    idx.set(str(r.titolo).trim().toLowerCase(), { id: i + 1, titolo: str(r.titolo), ingredienti, kcalBase: num(r.kcal_base) || sum })
  })
  return idx
}

/** Ingredienti della ricetta riscalati sulle kcal della porzione (kcal / kcal_base). */
function scaledIngredients(recipe, kcal) {
  if (!recipe || !recipe.ingredienti.length) return []
  const f = recipe.kcalBase > 0 && kcal > 0 ? kcal / recipe.kcalBase : 1
  return recipe.ingredienti.map((it) => ({
    food: str(it.nome) || '?',
    qty: Math.round(num(it.quantita_g) * f),
    unit: 'g',
    kcal: Math.round(num(it.kcal) * f * 10) / 10,
  }))
}

/**
 * Converte un singolo elemento di un pasto. Formati accettati:
 *  - {nome, quantita, kcal}            (alimento, formato originale)
 *  - {ricetta, kcal}                   (piatto/ricetta, nuovo formato)
 *  - "testo"                           (alimento senza quantità)
 * Le chiavi sconosciute vengono ignorate. Restituisce null se l'elemento non è utilizzabile.
 */
function normalizeItem(it, recipes) {
  if (typeof it === 'string' || typeof it === 'number') return it === '' ? null : { food: str(it), qty: 0, unit: '', kcal: 0 }
  if (!isObj(it)) return null
  const kcal = num(it.kcal)
  if (it.ricetta !== undefined && it.ricetta !== null && it.ricetta !== '') {
    const title = str(it.ricetta)
    const recipe = recipes?.get(title.trim().toLowerCase())
    return { food: title, qty: 1, unit: RECIPE_UNIT, kcal, isRecipe: true, recipeId: recipe?.id ?? null, ingredients: scaledIngredients(recipe, kcal) }
  }
  const name = it.nome ?? it.alimento ?? it.titolo
  if (name === undefined || name === null || name === '') return null
  const q = it.quantita !== undefined ? parseQuantita(it.quantita) : it.quantita_g !== undefined ? { qty: num(it.quantita_g), unit: 'g' } : { qty: 0, unit: '' }
  return { food: str(name), ...q, kcal, grams: Number.isFinite(Number(it.grammi)) && it.grammi !== undefined ? Number(it.grammi) : undefined }
}

/** Un pasto può essere: lista di elementi, un singolo dict, una stringa o assente. */
export function normalizeMeal(raw, recipes, warn = () => {}) {
  if (raw === undefined || raw === null) return []
  const list = Array.isArray(raw) ? raw : [raw]
  const out = []
  list.forEach((it, i) => {
    const n = normalizeItem(it, recipes)
    if (n) out.push(n)
    else warn(`elemento ${i + 1} ignorato (formato non riconosciuto: ${JSON.stringify(it)?.slice(0, 80)})`)
  })
  return out
}

/** Note di un pasto: lista di {testo, data} o di stringhe, oppure un singolo valore. */
export function normalizeNotes(raw) {
  if (raw === undefined || raw === null) return []
  const list = Array.isArray(raw) ? raw : [raw]
  return list
    .map((n) => (typeof n === 'string' ? { testo: n } : isObj(n) && n.testo !== undefined ? { testo: str(n.testo), data: n.data ? str(n.data) : undefined } : null))
    .filter(Boolean)
}

/**
 * Valida la struttura complessiva del piano.
 * errors   → il file non è utilizzabile (upload rifiutato)
 * warnings → dati ignorati/adattati, il file resta utilizzabile
 */
export function validatePlan(source) {
  const errors = []
  const warnings = []
  if (!isObj(source)) return { ok: false, errors: ['Il file deve contenere un oggetto JSON ({ ... }).'], warnings }
  if (!isObj(source.profili)) {
    errors.push('Campo "profili" mancante o non valido: deve essere un oggetto, es. { "luca": {...}, "cecilia": {...} }.')
    return { ok: false, errors, warnings }
  }
  const ids = Object.keys(source.profili)
  if (!ids.length) errors.push('"profili" è vuoto: serve almeno un profilo.')
  const recipes = buildRecipeIndex(source)
  for (const id of ids) {
    const p = source.profili[id]
    if (!isObj(p)) {
      errors.push(`Profilo "${id}": deve essere un oggetto.`)
      continue
    }
    if (!isObj(p.piani)) {
      errors.push(`Profilo "${id}": campo "piani" mancante o non valido.`)
      continue
    }
    let days = 0
    for (const mk of MONTH_KEYS)
      for (const wk of WEEK_IDS)
        for (const dk of DAY_KEYS) {
          const d = p.piani?.[mk]?.[wk]?.[dk]
          if (d === undefined) continue
          if (!isObj(d)) {
            warnings.push(`${id} · ${mk} ${wk} ${dk}: il giorno non è un oggetto, ignorato.`)
            continue
          }
          days++
          for (const meal of MEAL_KEYS) {
            const raw = d[meal]
            if (raw !== undefined && raw !== null && !Array.isArray(raw) && !isObj(raw) && typeof raw !== 'string')
              warnings.push(`${id} · ${mk} ${wk} ${dk} · ${meal}: tipo non valido (${typeof raw}), ignorato.`)
            normalizeMeal(raw, recipes, (w) => warnings.push(`${id} · ${mk} ${wk} ${dk} · ${meal}: ${w}`))
            if (isObj(raw) && raw.ricetta && !recipes.has(str(raw.ricetta).trim().toLowerCase()))
              warnings.push(`${id} · ${mk} ${wk} ${dk} · ${meal}: ricetta "${raw.ricetta}" non trovata in note.ricette.`)
          }
        }
    if (!days) errors.push(`Profilo "${id}": nessun giorno valido in "piani" (atteso piani.<mese>.<A|B|C|D>.<lunedi…sabato>).`)
  }
  return { ok: errors.length === 0, errors, warnings }
}

/** Messaggio leggibile (italiano) per l'utente a partire dal risultato di validatePlan. */
export function describeValidation({ errors, warnings }, maxLines = 5) {
  const lines = []
  if (errors.length) lines.push(...errors.slice(0, maxLines), ...(errors.length > maxLines ? [`…e altri ${errors.length - maxLines} errori.`] : []))
  if (warnings.length) lines.push(`${warnings.length} avvisi (dettagli nella console F12). Primo: ${warnings[0]}`)
  return lines.join(' ')
}
