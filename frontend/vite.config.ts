import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

export default defineConfig(({ isSsrBuild }) => ({
  plugins: [react(), tailwindcss()],
  build: isSsrBuild ? {} : { rollupOptions: { output: { manualChunks: { leaflet: ['leaflet'], markers: ['react-dom/server'] } } } },
  server: { proxy: { '/api': 'http://127.0.0.1:8765' } },
}))
