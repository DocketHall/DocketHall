import { defineConfig, devices } from '@playwright/test';

const baseURL = (process.env.DOCKETHALL_LIVE_URL || 'http://localhost:8080').replace(/\/+$/, '');

const WCAG = /(1[89]|2[0-9])-wcag-.*\.spec\.js/;
const TASKS = /2\d-(?!wcag-).*\.spec\.js/;

export default defineConfig({
  testDir: './specs',
  fullyParallel: false,
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 1 : 0,  // the summary of the job names the tests that needed it
  workers: 1,
  timeout: 30_000,
  expect: {
    timeout: 10_000,
  },
  reporter: [
    ['list'],
    ['html', { open: 'never', outputFolder: 'playwright-report' }],
    ['./retried-tests-reporter.js'],
  ],
  use: {
    baseURL,
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
    video: 'retain-on-failure',
  },
  projects: [
    {
      name: 'chromium-desktop',
      testIgnore: [WCAG, TASKS],
      use: {
        ...devices['Desktop Chrome'],
        viewport: { width: 1440, height: 900 },
      },
    },
    {
      name: 'chromium-mobile',
      testMatch: /0(1|6)-.*\.spec\.js/,
      use: {
        ...devices['Pixel 5'],
        viewport: { width: 390, height: 844 },
      },
    },
    { name: 'wcag-samples', testMatch: /00-wcag-samples\.setup\.js/, use: { ...devices['Desktop Chrome'] } },
    {
      // Each test makes its own records, so they may run side by side: npx playwright test --project tasks --workers 4
      name: 'tasks',
      testMatch: TASKS,
      fullyParallel: true,
      use: { ...devices['Desktop Chrome'], viewport: { width: 1440, height: 900 } },
    },
    {
      // Only reads pages, so its tests may run side by side: npx playwright test --project wcag --workers 4
      name: 'wcag',
      testMatch: WCAG,
      dependencies: ['wcag-samples'],
      fullyParallel: true,
      use: { ...devices['Desktop Chrome'], trace: 'off', video: 'off', screenshot: 'off' },  // problems are listed in words
    },
  ],
});
