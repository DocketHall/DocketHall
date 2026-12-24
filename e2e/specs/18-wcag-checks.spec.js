import { test, expect } from '@playwright/test';
import { CHECKS, prepare, runChecks } from '../a11y/checks.js';
import { saveEvidence } from '../a11y/evidence.js';
import { STATES } from '../a11y/states.js';
import { loginAsAdmin } from '../fixtures/auth.js';

const criteria = [...new Set(CHECKS.flatMap((check) => check.criteria))];

test.describe('WCAG checks on every page', () => {
  for (const state of STATES) {
    test(state.id, async ({ page }) => {
      test.setTimeout(90_000);
      await prepare(page.context());
      if (state.as === 'staff') await loginAsAdmin(page);
      await page.goto(state.url, { waitUntil: 'networkidle' });
      await state.open?.(page);
      const problems = await runChecks(page);
      saveEvidence('state', state.id, { state: state.id, criteria, problems });
      expect(problems).toEqual([]);
    });
  }

  test('every page in the menus is on the list', async ({ page }) => {
    const known = new Set(STATES.map((state) => state.url));
    const linked = async (selector) => page.locator(selector).evaluateAll((links) => links.map((a) => new URL(a.href)).filter((u) => u.origin === location.origin).map((u) => u.pathname));
    await page.goto('/', { waitUntil: 'networkidle' });
    const found = await linked('header a[href], nav a[href], footer a[href]');
    await loginAsAdmin(page);
    const full = page.getByRole('button', { name: /full/i }).first();
    if (await full.isVisible()) await full.click();
    found.push(...await linked('nav a[href]'));
    expect([...new Set(found)].filter((address) => address !== '/app' && !address.startsWith('/api/') && !known.has(address)), 'add these to e2e/a11y/states.js').toEqual([]);
  });
});
