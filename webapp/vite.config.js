import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'
import { fileURLToPath } from 'node:url'

// data/plans.json alla radice della repo è l'unica fonte di verità dei piani
const dataDir = fileURLToPath(new URL('../data', import.meta.url))

// base relativo: la build funziona anche servita da sottocartelle (es. GitHub Pages)
export default defineConfig({
  base: './',
  plugins: [react()],
  resolve: { alias: { '@data': dataDir } },
  server: {
    allowedHosts: true,
    // consente al dev server di leggere ../data (fuori dalla cartella webapp)
    fs: { allow: ['.', dataDir] },
  },
  preview: { allowedHosts: true },
  build: { chunkSizeWarningLimit: 1200 },
})
