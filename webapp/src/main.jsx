import { StrictMode, Suspense, lazy } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
import ErrorBoundary from './components/ErrorBoundary.jsx'

// Import dinamico: se il caricamento/interpretazione di data/plans.json fallisce già
// alla valutazione del modulo, l'errore arriva all'ErrorBoundary invece di lasciare la pagina bianca.
const App = lazy(() =>
  import('./App.jsx').catch((e) => {
    console.error('[dieta] Impossibile caricare l\'app (plans.json non valido?):', e)
    throw e
  }),
)

window.addEventListener('unhandledrejection', (e) => console.error('[dieta] Promise non gestita:', e.reason))

createRoot(document.getElementById('root')).render(
  <StrictMode>
    <ErrorBoundary area="app">
      <Suspense fallback={<p className="muted" style={{ padding: '1rem' }}>Caricamento…</p>}>
        <App />
      </Suspense>
    </ErrorBoundary>
  </StrictMode>,
)
