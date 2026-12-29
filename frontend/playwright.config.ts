import { defineConfig, devices } from '@playwright/test';

export default defineConfig({
  testDir: './e2e',
  fullyParallel: false,
  workers: 1,
  retries: process.env.CI ? 1 : 0,
  reporter: [['list'], ['html', { open: 'never' }]],
  use: {
    baseURL: 'http://127.0.0.1:15173',
    trace: 'on-first-retry',
  },
  projects: [
    {
      name: 'chromium',
      use: { ...devices['Desktop Chrome'] },
    },
  ],
  webServer: [
    {
      command:
        'sh -c "cd ../backend && PROVLOG_DATA_DIR=/tmp/medialens-e2e-data $( [ -x ../.venv/bin/python ] && echo ../.venv/bin/python || echo python3 ) -m uvicorn app.main:app --host 127.0.0.1 --port 18000"',
      url: 'http://127.0.0.1:18000/api/health',
      reuseExistingServer: false,
      timeout: 30_000,
    },
    {
      command:
        'MEDIALENS_API_URL=http://127.0.0.1:18000 npm run dev -- --host 127.0.0.1 --port 15173',
      url: 'http://127.0.0.1:15173',
      reuseExistingServer: false,
      timeout: 30_000,
    },
  ],
});
