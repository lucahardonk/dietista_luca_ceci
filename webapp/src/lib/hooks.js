import { useEffect, useState } from 'react'

/**
 * useState persistito in localStorage (con fallback se non disponibile).
 * `isValid` (opzionale) scarta i valori salvati corrotti o non più validi
 * (es. un profilo rimosso da plans.json) tornando al valore iniziale.
 */
export function useLocalStorage(key, initial, isValid) {
  const [value, setValue] = useState(() => {
    try {
      const raw = localStorage.getItem(key)
      if (raw === null) return initial
      const parsed = JSON.parse(raw)
      if (isValid && !isValid(parsed)) {
        console.warn(`[dieta] localStorage "${key}" non valido (${raw}): uso il default.`)
        return initial
      }
      return parsed
    } catch (e) {
      console.warn(`[dieta] localStorage "${key}" illeggibile: uso il default.`, e)
      return initial
    }
  })
  useEffect(() => {
    try {
      localStorage.setItem(key, JSON.stringify(value))
    } catch {
      /* localStorage non disponibile: lo stato resta in memoria */
    }
  }, [key, value])
  return [value, setValue]
}
