import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'
import { fileURLToPath } from 'node:url'
import { writeFileSync, renameSync, copyFileSync, existsSync } from 'node:fs'
import { join } from 'node:path'
import { validatePlan, describeValidation } from './src/lib/normalize.js'

// data/plans.json alla radice della repo è l'unica fonte di verità dei piani
const dataDir = fileURLToPath(new URL('../data', import.meta.url))
const plansPath = join(dataDir, 'plans.json')
// copia dell'ultimo plans.json prima di ogni "Carica": permette di tornare indietro
const prevPath = join(dataDir, 'plans.prev.json')

const sendJson = (res, code, body) => {
  res.writeHead(code, { 'Content-Type': 'application/json' })
  res.end(JSON.stringify(body))
}

/** Plugin Vite: espone POST /api/upload-plans solo in modalità dev.
 *  Riceve il corpo JSON, lo valida e lo scrive su data/plans.json
 *  (il watcher di Vite triggera poi l'aggiornamento a caldo). */
function uploadPlansPlugin() {
  return {
    name: 'upload-plans',
    configureServer(server) {
      server.middlewares.use('/api/upload-plans', (req, res) => {
        if (req.method !== 'POST') {
          res.writeHead(405); res.end('Method Not Allowed'); return
        }
        const chunks = []
        req.on('data', (c) => chunks.push(c))
        req.on('end', () => {
          let parsed
          try {
            parsed = JSON.parse(Buffer.concat(chunks).toString('utf8'))
          } catch (e) {
            console.error('[upload-plans] rifiutato: JSON malformato:', e.message)
            return sendJson(res, 400, { ok: false, error: `JSON malformato (${e.message}).` })
          }
          const report = validatePlan(parsed) // stessa validazione del frontend
          if (report.warnings.length) console.warn(`[upload-plans] ${report.warnings.length} avvisi, es.: ${report.warnings.slice(0, 3).join(' | ')}`)
          if (!report.ok) {
            console.error('[upload-plans] rifiutato:', report.errors.join(' | '))
            return sendJson(res, 400, { ok: false, error: describeValidation(report) })
          }
          try {
            if (existsSync(plansPath)) copyFileSync(plansPath, prevPath)
            // scrittura atomica: evita che Vite legga un file a metà
            const tmp = plansPath + '.tmp'
            writeFileSync(tmp, JSON.stringify(parsed, null, 2), 'utf8')
            renameSync(tmp, plansPath)
            console.log(`[upload-plans] plans.json aggiornato (copia precedente in plans.prev.json, ${report.warnings.length} avvisi)`)
            sendJson(res, 200, { ok: true, warnings: report.warnings.length })
          } catch (e) {
            console.error('[upload-plans] scrittura fallita:', e)
            sendJson(res, 500, { ok: false, error: `Scrittura di plans.json fallita: ${e.message}` })
          }
        })
      })
      // Ripristina la copia fatta prima dell'ultimo "Carica" (bottone nella schermata d'errore)
      server.middlewares.use('/api/restore-plans', (req, res) => {
        if (req.method !== 'POST') {
          res.writeHead(405); res.end('Method Not Allowed'); return
        }
        try {
          if (!existsSync(prevPath)) return sendJson(res, 404, { ok: false, error: 'Nessuna copia precedente (data/plans.prev.json) disponibile.' })
          const tmp = plansPath + '.tmp'
          copyFileSync(prevPath, tmp)
          renameSync(tmp, plansPath)
          console.log('[upload-plans] plans.json ripristinato da plans.prev.json')
          sendJson(res, 200, { ok: true })
        } catch (e) {
          console.error('[upload-plans] ripristino fallito:', e)
          sendJson(res, 500, { ok: false, error: `Ripristino fallito: ${e.message}` })
        }
      })
    },
  }
}

// base relativo: la build funziona anche servita da sottocartelle (es. GitHub Pages)
export default defineConfig({
  base: './',
  plugins: [react(), uploadPlansPlugin()],
  resolve: { alias: { '@data': dataDir } },
  server: {
    allowedHosts: true,
    // consente al dev server di leggere ../data (fuori dalla cartella webapp)
    fs: { allow: ['.', dataDir] },
    // in Docker: VITE_USE_POLLING=1 forza il watcher a polling se i cambi
    // di data/plans.json sul volume non vengono rilevati
    watch: { usePolling: process.env.VITE_USE_POLLING === '1' },
  },
  preview: { allowedHosts: true },
  build: { chunkSizeWarningLimit: 1200 },
})
