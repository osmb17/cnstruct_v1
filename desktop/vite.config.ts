import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// In dev, proxy /api to the local FastAPI backend so the browser sees
// same-origin requests (no CORS). Production builds skip the proxy and call
// the hosted API via VITE_API_BASE (.env.production / Vercel project env).
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5180,
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
      },
    },
  },
})
