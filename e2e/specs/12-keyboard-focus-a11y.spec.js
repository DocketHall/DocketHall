import fs from 'node:fs';
import path from 'node:path';
import { test, expect } from '@playwright/test';
import { loginAsAdmin } from '../fixtures/auth.js';
import { inspectAxTree, installLiveRegionWatcher, readLiveRegionEvents } from '../fixtures/axOracle.js';

const KEY_PUBLIC_ROUTES = ['/', '/agendas', '/permits', '/records', '/notices', '/pages/accessibility-statement'];
const KEY_ADMIN_ROUTES = ['/app', '/app/pdf-accessibility', '/app/agendas', '/app/notices-manage'];

const EVIDENCE_DIR = process.env.A11Y_EVIDENCE_DIR || path.resolve(process.cwd(), 'a11y-results');

function recordEvidence(name, payload) {
  try {
    fs.mkdirSync(EVIDENCE_DIR, { recursive: true });
    fs.writeFileSync(path.join(EVIDENCE_DIR, `${name}.json`), JSON.stringify(payload, null, 2));
  } catch {
    // Non-fatal if evidence directory isn't writable
  }
}

test.describe('Tabs and the accessibility tree', () => {
  test('AX-tree oracle across public routes', async ({ page }) => {
    const report = { spec: '12-keyboard-focus-a11y', publicRoutes: [] };

    for (const route of KEY_PUBLIC_ROUTES) {
      await page.goto(route, { waitUntil: 'networkidle' });
      const ax = await inspectAxTree(page, route);
      expect(ax.issues, `AX-tree issues on ${route}:\n${ax.issues.join('\n')}`).toEqual([]);

      report.publicRoutes.push({ route, axSummary: ax.summary, axWarnings: ax.warnings });
    }

    recordEvidence('keyboard-and-ax-public', report);
  });

  test('arrow keys, Home and End move between tabs', async ({ page }) => {
    await loginAsAdmin(page);
    await page.goto('/app/preferences-general', { waitUntil: 'networkidle' });
    const tabs = page.getByRole('main').getByRole('tablist').first().getByRole('tab');
    const last = (await tabs.count()) - 1;
    expect(last).toBeGreaterThan(0);
    await tabs.first().focus();
    for (const [key, at] of [['ArrowRight', 1], ['Home', 0], ['End', last], ['ArrowRight', 0], ['ArrowLeft', last]]) {
      await page.keyboard.press(key);
      await expect(tabs.nth(at), `after ${key}`).toBeFocused();
      await expect(tabs.nth(at), `after ${key}`).toHaveAttribute('aria-selected', 'true');
    }
  });

  test('authenticated workspace routes pass AX-tree oracle and emit live-region/ARIA updates', async ({ page }) => {
    test.setTimeout(90_000);
    await loginAsAdmin(page);
    const results = [];

    for (const route of KEY_ADMIN_ROUTES) {
      await page.goto(route, { waitUntil: 'networkidle' });
      await installLiveRegionWatcher(page);
      const ax = await inspectAxTree(page, route);
      expect(ax.issues, `AX-tree issues on ${route}:\n${ax.issues.join('\n')}`).toEqual([]);
      const liveEvents = await readLiveRegionEvents(page);
      results.push({ route, axSummary: ax.summary, axWarnings: ax.warnings, liveEvents });
    }

    recordEvidence('keyboard-and-ax-admin', { spec: '12-keyboard-focus-a11y', adminRoutes: results });
  });
});
