import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { defineConfig } from '@playwright/test'

const externalURL = process.env.PARKIFY_BROWSER_BASE_URL

export default defineConfig({
  testDir: './e2e',
  testMatch: '**/*.pw.ts',
  outputDir: join(tmpdir(), 'parkify-browser-results'),
  reporter: 'list',
  fullyParallel: true,
  forbidOnly: true,
  retries: 0,
  use: {
    baseURL: externalURL ?? 'http://127.0.0.1:5186',
    browserName: 'chromium',
    serviceWorkers: 'block',
  },
  webServer: externalURL ? undefined : {
    command: 'npx vite --config e2e/vite.config.ts --host 127.0.0.1 --port 5186 --strictPort',
    url: 'http://127.0.0.1:5186',
    reuseExistingServer: false,
  },
})
