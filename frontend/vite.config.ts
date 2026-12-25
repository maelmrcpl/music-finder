import vue from '@vitejs/plugin-vue'
import { defineConfig } from 'vitest/config'

const api = process.env.API_URL ?? 'http://127.0.0.1:8000'

export default defineConfig({
  plugins: [vue()],
  test: { environment: 'happy-dom', setupFiles: './src/testing.ts' },
  server: { proxy: { '/api': api } },
})
