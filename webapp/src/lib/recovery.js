// Azioni di recupero usate dalla schermata d'errore e dal footer.

/** Cancella solo le chiavi dell'app (dieta:*) dal localStorage e ricarica la pagina. */
export function resetLocalState() {
  try {
    Object.keys(localStorage)
      .filter((k) => k.startsWith('dieta:'))
      .forEach((k) => localStorage.removeItem(k))
  } catch (e) {
    console.error('[dieta] Impossibile azzerare il localStorage:', e)
  }
  location.reload()
}

/** Ripristina data/plans.prev.json (copia automatica fatta prima dell'ultimo "Carica"). Solo dev server. */
export async function restorePreviousPlan() {
  try {
    const r = await fetch('/api/restore-plans', { method: 'POST' })
    const data = await r.json().catch(() => ({}))
    if (!data.ok) throw new Error(data.error || `HTTP ${r.status}`)
    setTimeout(() => location.reload(), 600)
    return { ok: true }
  } catch (e) {
    console.error('[dieta] Ripristino del piano precedente fallito:', e)
    return { ok: false, error: e.message }
  }
}
