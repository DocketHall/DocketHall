import { test, expect } from '@playwright/test';
import { CHECKS, prepare, runChecks } from '../a11y/checks.js';
import { saveEvidence } from '../a11y/evidence.js';
import { FAULTS, GOOD } from '../a11y/faults.js';

/** The checks are only worth something if they fail when they should. */
test.describe('WCAG checks find planted faults', () => {
  const show = async (page, html) => {
    await prepare(page.context());
    await page.route('**/planted-fault', (route) => route.fulfill({ contentType: 'text/html', body: html }));
    await page.goto('/planted-fault');
  };

  test('a good page passes', async ({ page }) => {
    await show(page, GOOD);
    expect(await runChecks(page)).toEqual([]);
  });

  for (const fault of FAULTS) {
    test(`${fault.criterion} ${fault.name}`, async ({ page }) => {
      await show(page, fault.html);
      const found = await runChecks(page);
      const caught = found.some((problem) => problem.criterion === fault.criterion);
      saveEvidence('fault', `${fault.criterion}-${fault.name}`, { criterion: fault.criterion, fault: fault.name, caught });
      expect(caught, `found only ${JSON.stringify(found)}`).toBe(true);
      expect(found.filter((problem) => problem.criterion !== fault.criterion), 'nothing else is wrong with the page').toEqual([]);
    });
  }

  test('every criterion the checks cover has a planted fault', () => {
    const planted = new Set(FAULTS.map((fault) => fault.criterion));
    expect(CHECKS.flatMap((check) => check.criteria).filter((criterion) => !planted.has(criterion))).toEqual([]);
  });
});
