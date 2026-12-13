import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  plugins: [react()],
  // The API is the Docker service; set API_PORT when it isn't on 3000 (e.g. API_PORT=3080 npm run dev).
  server: { proxy: { '/api': `http://localhost:${process.env.API_PORT || 3000}` } },
  build: { outDir: 'dist' },
})
