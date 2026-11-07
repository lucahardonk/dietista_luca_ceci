import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// base relativo: la build funziona anche servita da sottocartelle (es. GitHub Pages)
export default defineConfig({
  base: './',
  plugins: [react()],
  server: { allowedHosts: true },
  preview: { allowedHosts: true },
  build: { chunkSizeWarningLimit: 800 },
})
