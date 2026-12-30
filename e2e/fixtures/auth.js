import fs from 'node:fs';
import path from 'node:path';
import { expect, test } from '@playwright/test';
import { API_CSRF_HEADERS } from './agree.js';

export { API_CSRF_HEADERS };

const ADMIN_USER = process.env.DOCKETHALL_ADMIN_USER || 'admin';
const ADMIN_PASS = process.env.DOCKETHALL_ADMIN_PASS || 'admin';

// In a file, because Playwright starts a new process after a failed test and when tests run side by side.
// It is in Playwright's output folder, which each run empties first.
const cookieFile = () => path.join(test.info().project.outputDir, 'admin-cookies.json');
const savedCookies = () => { try { return JSON.parse(fs.readFileSync(cookieFile(), 'utf8')); } catch { return null; } };

/**
 * Log in via /api/login once and reuse the session cookies across tests in the
 * worker so repeated test logins do not trip login rate limiting (429).
 */
export async function loginAsAdmin(page) {
  await page.goto('/');
  const cookies = savedCookies();
  if (cookies) {
    await page.context().addCookies(cookies);
    const me = await page.request.get('/api/me');
    if (me.status() === 200) {
      await page.goto('/app');
      await page.waitForLoadState('networkidle');
      return;
    }
  }

  const res = await page.request.post('/api/login', {
    headers: API_CSRF_HEADERS,
    data: { username: ADMIN_USER, password: ADMIN_PASS },
  });
  expect(res.status(), 'Admin /api/login should succeed').toBe(200);
  fs.mkdirSync(path.dirname(cookieFile()), { recursive: true });
  fs.writeFileSync(cookieFile(), JSON.stringify(await page.context().cookies()), { mode: 0o600 });
  await page.goto('/app');
  await page.waitForLoadState('networkidle');
}

/**
 * Fetch enabled module IDs and all core/module navigation routes from the
 * running API so the route crawler adapts to the active deployment.
 */
export async function getActiveModules(page) {
  const res = await page.request.get('/api/modules');
  expect(res.status()).toBe(200);
  const data = await res.json();
  return data.modules || [];
}
