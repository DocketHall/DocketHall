import { test, expect } from '@playwright/test';
import { CHECKS, prepare, runChecks, USE_CHECKS, useChecks } from '../a11y/checks.js';
import { saveEvidence } from '../a11y/evidence.js';
import { STATES } from '../a11y/states.js';
import { loginAsAdmin } from '../fixtures/auth.js';

const criteriaOf = (checks) => [...new Set(checks.flatMap((check) => check.criteria))];

test.describe('WCAG checks on every page', () => {
  for (const state of STATES) {
    const check = (name, kind, checks, find) => test(name, async ({ page }) => {
      test.setTimeout(120_000);
      await prepare(page.context());
      if (state.as === 'staff') await loginAsAdmin(page);
      await page.goto(state.url, { waitUntil: 'networkidle' });
      // A page that is turned off or gone would pass every check.
      await expect(page.getByRole('heading', { name: 'Page not found' })).toHaveCount(0);
      await state.open?.(page);
      const problems = await find(page);
      saveEvidence('state', `${state.id}${kind}`, { state: name, criteria: criteriaOf(checks), problems });
      expect(problems).toEqual([]);
    });
    check(state.id, '', CHECKS, runChecks);
    if (!state.open) check(`${state.id} in use`, '-use', USE_CHECKS, useChecks);
  }

  test('every page in the menus is on the list', async ({ page }) => {
    const known = new Set(STATES.map((state) => state.url));
    const linked = async (selector) => page.locator(selector).evaluateAll((links) => links.map((a) => new URL(a.href)).filter((u) => u.origin === location.origin).map((u) => u.pathname));
    await page.goto('/', { waitUntil: 'networkidle' });
    const found = await linked('header a[href], nav a[href], footer a[href]');
    await loginAsAdmin(page);
    const full = page.getByRole('button', { name: /full/i }).first();
    if (await full.isVisible()) await full.click();
    const all = page.getByRole('button', { name: 'Expand all' });
    if (await all.isVisible()) await all.click();
    found.push(...await linked('nav a[href]'));
    expect([...new Set(found)].filter((address) => address !== '/app' && !address.startsWith('/api/') && !known.has(address)), 'add these to e2e/a11y/states.js').toEqual([]);
  });
});
