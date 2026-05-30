import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// In dev, proxy /api to the FastAPI sidecar so the browser sees same-origin
// requests (no CORS). In the packaged Tauri app the sidecar runs on
// 127.0.0.1:8000 and the frontend calls it via VITE_API_BASE.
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
