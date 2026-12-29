import react from '@vitejs/plugin-react'
import { defineConfig } from 'vitest/config'

// scripts/dev.py sets both ports. Without it, the usual ones are used.
const port = Number(process.env.REPOLENS_PORT ?? 5174)
const apiPort = Number(process.env.REPOLENS_API_PORT ?? 8010)

export default defineConfig({
  plugins: [react()],
  server: {
    port,
    strictPort: true,
    // The browser talks to Vite only, so the backend needs no CORS rules.
    proxy: { '/api': `http://127.0.0.1:${apiPort}` },
  },
  test: { environment: 'jsdom', setupFiles: './src/test/setup.js' },
})
