import { useEffect, useState } from 'react'

/** useState persistito in localStorage (con fallback se non disponibile). */
export function useLocalStorage(key, initial) {
  const [value, setValue] = useState(() => {
    try {
      const raw = localStorage.getItem(key)
      return raw !== null ? JSON.parse(raw) : initial
    } catch {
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
