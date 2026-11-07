import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'
import { fileURLToPath } from 'node:url'
import { writeFileSync, renameSync } from 'node:fs'
import { join } from 'node:path'

// data/plans.json alla radice della repo è l'unica fonte di verità dei piani
const dataDir = fileURLToPath(new URL('../data', import.meta.url))
const plansPath = join(dataDir, 'plans.json')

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
          try {
            const raw = Buffer.concat(chunks).toString('utf8')
            const parsed = JSON.parse(raw)        // valida il JSON
            if (!parsed.profili) throw new Error('Campo "profili" mancante: file non valido.')
            // scrittura atomica: evita che Vite legga un file a metà
            const tmp = plansPath + '.tmp'
            writeFileSync(tmp, JSON.stringify(parsed, null, 2), 'utf8')
            renameSync(tmp, plansPath)
            res.writeHead(200, { 'Content-Type': 'application/json' })
            res.end(JSON.stringify({ ok: true }))
          } catch (e) {
            res.writeHead(400, { 'Content-Type': 'application/json' })
            res.end(JSON.stringify({ ok: false, error: String(e.message) }))
          }
        })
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
