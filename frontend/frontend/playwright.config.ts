
import { defineConfig } from '@playwright/test';

export default defineConfig({
  testDir: './tests',

  timeout: 30000,

  reporter: 'list',

  use: {
    baseURL: 'http://127.0.0.1:5173',
    headless: true,
    browserName: 'chromium',
  },

  webServer: {
    command: 'bun run dev -- --host 0.0.0.0',
    url: 'http://127.0.0.1:5173',
    reuseExistingServer: !process.env.CI,
    timeout: 60000,
  },
});
