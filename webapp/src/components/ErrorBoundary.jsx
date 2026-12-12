import { Component } from 'react'
import { resetLocalState, restorePreviousPlan } from '../lib/recovery'

const IS_DEV = import.meta.env.DEV

/**
 * Error Boundary: se un componente (o il caricamento di plans.json) va in errore
 * mostra un messaggio leggibile invece della pagina bianca.
 */
export default class ErrorBoundary extends Component {
  state = { error: null, restoreMsg: '' }

  static getDerivedStateFromError(error) {
    return { error }
  }

  componentDidCatch(error, info) {
    console.error(`[dieta] Errore di rendering${this.props.area ? ` (${this.props.area})` : ''}:`, error, info?.componentStack)
  }

  async restore() {
    this.setState({ restoreMsg: 'Ripristino in corso…' })
    const r = await restorePreviousPlan()
    this.setState({ restoreMsg: r.ok ? 'Piano precedente ripristinato ✓ — ricarico…' : `Ripristino non riuscito: ${r.error}` })
  }

  render() {
    const { error, restoreMsg } = this.state
    if (!error) return this.props.children
    const compact = this.props.compact
    return (
      <div className={`error-box${compact ? ' compact' : ''}`} role="alert">
        <h2>⚠️ {compact ? 'Questa sezione non può essere mostrata' : "L'app non riesce a mostrare il piano"}</h2>
        <p>
          Probabilmente <code>data/plans.json</code> contiene dati in un formato inatteso. Dettaglio tecnico:
        </p>
        <pre>{String(error?.message || error)}</pre>
        <p className="small muted">Altri dettagli nella console del browser (F12 → Console).</p>
        <div className="error-actions">
          <button type="button" onClick={() => location.reload()}>Ricarica</button>
          <button type="button" onClick={resetLocalState}>Azzera impostazioni locali</button>
          {IS_DEV && (
            <button type="button" onClick={() => this.restore()}>Ripristina piano precedente</button>
          )}
          {compact && (
            <button type="button" onClick={() => this.setState({ error: null })}>Riprova</button>
          )}
        </div>
        {restoreMsg && <p className="small">{restoreMsg}</p>}
      </div>
    )
  }
}
