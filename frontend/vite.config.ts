import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      '/ws': { target: 'http://127.0.0.1:8000', ws: true },
      '/events': { target: 'http://127.0.0.1:8000' },
      '/ai': { target: 'http://127.0.0.1:8000' },
      '/stats': { target: 'http://127.0.0.1:8000' },
      '/health': { target: 'http://127.0.0.1:8000' },
    },
  },
})
