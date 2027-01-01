import { test, expect } from '@playwright/test';
import { CHECKS, prepare, runChecks, USE_CHECKS, useChecks } from '../a11y/checks.js';
import { saveEvidence } from '../a11y/evidence.js';
import { ALSO_GOOD, ALSO_GOOD_IN_USE, FAULTS, FAULTS_IN_USE, GOOD, GOOD_IN_USE } from '../a11y/faults.js';

/** The checks are only worth something if they fail when they should. */
test.describe('WCAG checks find planted faults', () => {
  const show = async (page, html) => {
    await prepare(page.context());
    await page.route('**/planted-fault', (route) => route.fulfill({ contentType: 'text/html', body: html }));
    await page.route('**/planted-late.js', async (route) => {
      await new Promise((done) => { setTimeout(done, 800); });
      await route.fulfill({ contentType: 'text/javascript', body: '' });
    });
    await page.goto('/planted-fault');
  };

  test('a good page passes', async ({ page }) => {
    await show(page, GOOD);
    expect(await runChecks(page)).toEqual([]);
  });

  test('a good page passes while it is used', async ({ page }) => {
    await show(page, GOOD_IN_USE);
    expect(await useChecks(page)).toEqual([]);
  });

  for (const [name, html, check] of [...ALSO_GOOD.map((g) => [...g, runChecks]), ...ALSO_GOOD_IN_USE.map((g) => [...g, useChecks])]) {
    test(`passes: ${name}`, async ({ page }) => {
      await show(page, html);
      expect(await check(page)).toEqual([]);
    });
  }

  for (const [fault, check] of [...FAULTS.map((f) => [f, runChecks]), ...FAULTS_IN_USE.map((f) => [f, useChecks])]) {
    test(`${fault.criterion} ${fault.name}`, async ({ page }) => {
      await show(page, fault.html);
      const found = await check(page);
      const caught = found.some((problem) => problem.criterion === fault.criterion);
      saveEvidence('fault', `${fault.criterion}-${fault.name}`, { criterion: fault.criterion, fault: fault.name, caught });
      expect(caught, `found only ${JSON.stringify(found)}`).toBe(true);
      expect(found.filter((problem) => problem.criterion !== fault.criterion && !fault.also?.includes(problem.criterion)), 'nothing else is wrong with the page').toEqual([]);
    });
  }

  test('every criterion the checks cover has a planted fault', () => {
    const planted = new Set([...FAULTS, ...FAULTS_IN_USE].map((fault) => fault.criterion));
    expect([...CHECKS, ...USE_CHECKS].flatMap((check) => check.criteria).filter((criterion) => !planted.has(criterion))).toEqual([]);
  });
});
