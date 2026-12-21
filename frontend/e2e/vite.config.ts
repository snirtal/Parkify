import { fileURLToPath } from 'node:url'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// Browser regressions use mocked HTTP responses, no proxy and no project .env.
export default defineConfig({
  plugins: [react()],
  envDir: fileURLToPath(new URL('.', import.meta.url)),
})
