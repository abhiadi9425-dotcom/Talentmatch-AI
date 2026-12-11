import { fileURLToPath } from 'node:url'
import { defineConfig } from '@playwright/test'

const root = fileURLToPath(new URL('../', import.meta.url))
const frontend = fileURLToPath(new URL('./', import.meta.url))
const apiURL = 'http://127.0.0.1:8010'
const frontendURL = 'http://127.0.0.1:5180'

const browserDatabase = process.env.TALENTMATCH_BROWSER_DATABASE_URL

export default defineConfig({
  testIgnore: browserDatabase ? [] : ['**/application-tracking.spec.js', '**/recruiter-acceptance.spec.js'],
  testDir: './e2e',
  workers: 1,
  timeout: 60_000,
  expect: { timeout: 20_000 },
  use: {
    baseURL: frontendURL,
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
  },
  webServer: [
    {
      command: 'backend/.venv/bin/python -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8010',
      cwd: root,
      env: { DATABASE_URL: browserDatabase ?? '', TALENTMATCH_SECURE_COOKIE: '0' },
      url: `${apiURL}/health`,
      reuseExistingServer: false,
    },
    {
      command: 'npm run dev -- --port 5180',
      cwd: frontend,
      env: { TALENTMATCH_API_TARGET: apiURL },
      url: frontendURL,
      reuseExistingServer: false,
    },
  ],
})
