import { defineConfig } from '@playwright/test';
export default defineConfig({
  testDir: './web-tests/browser',
  timeout: 45000,
  expect: { timeout: 12000 },
  fullyParallel: false,
  workers: 1,
  reporter: [['list'], ['json', { outputFile: 'test-results/browser-results.json' }]],
  use: { baseURL: process.env.ASTRA_TEST_URL || 'http://localhost:4173', headless: true,
    viewport: { width: 1440, height: 1000 }, screenshot: 'only-on-failure', trace: 'retain-on-failure' },
  webServer: process.env.ASTRA_TEST_URL ? undefined : { command: 'npm run dev', url: 'http://localhost:4173', reuseExistingServer: true },
});
