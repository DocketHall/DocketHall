import { screenReaderConfig } from '@guidepup/playwright';
import { defineConfig, devices } from '@playwright/test';

const browser = process.env.VOICEOVER_BROWSER || 'webkit';

export default defineConfig({
  ...screenReaderConfig,  // one test at a time, in a visible browser
  testDir: './specs',
  testIgnore: process.env.VOICEOVER_APP_URL ? [] : /1\d-/,  // these need the app
  forbidOnly: !!process.env.CI,
  timeout: 240_000,
  reporter: [['list'], ['html', { open: 'never', outputFolder: 'playwright-report' }], ['./save-results.js']],
  use: { ...screenReaderConfig.use, baseURL: process.env.VOICEOVER_APP_URL || undefined, actionTimeout: 20_000, trace: 'retain-on-failure', screenshot: 'only-on-failure' },
  projects: [{
    name: browser,
    use: browser === 'webkit' ? devices['Desktop Safari'] : devices['Desktop Chrome'],
  }],
});
