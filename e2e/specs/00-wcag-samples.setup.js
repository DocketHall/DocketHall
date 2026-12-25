import { test as setup } from '@playwright/test';
import { makeSamples } from '../a11y/samples.js';
import { loginAsAdmin } from '../fixtures/auth.js';

setup('sample records and accounts', async ({ page, browser, baseURL }) => {
  setup.setTimeout(90_000);
  await loginAsAdmin(page);
  await makeSamples(page, browser, baseURL);
});
