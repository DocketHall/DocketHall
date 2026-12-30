import { test, expect } from '@playwright/test';
import { prepare } from '../a11y/checks.js';
import { saveEvidence } from '../a11y/evidence.js';
import { FORM_TASKS } from '../a11y/formTasks.js';
import { comparePages, GOOD_PAGES, PAGE_FAULTS, TASKS } from '../a11y/tasks.js';
import { loginAsAdmin } from '../fixtures/auth.js';

/** Criteria that show only while somebody does something, or from one page to the next. */
test.describe('WCAG checks on whole tasks', () => {
  const start = async (page, as) => {
    await prepare(page.context());
    if (as === 'staff') await loginAsAdmin(page);
  };

  for (const { id, as, criteria, run, faults } of [...TASKS, ...FORM_TASKS]) {
    test(id, async ({ page }) => {
      test.setTimeout(300_000);  // one of them opens every staff page in turn, which takes a busy computer minutes
      await start(page, as);
      const problems = await run(page);
      saveEvidence('state', `task-${id}`, { state: `task: ${id}`, criteria, problems });
      expect(problems).toEqual([]);
    });

    for (const fault of faults) {
      test(`${id} finds: ${fault.criterion} ${fault.name}`, async ({ page }) => {
        test.setTimeout(60_000);
        await start(page, as);
        await fault.plant?.(page);
        const found = await (fault.run || run)(page);
        const caught = found.some((problem) => problem.criterion === fault.criterion);
        saveEvidence('fault', `${fault.criterion}-${fault.name}`, { criterion: fault.criterion, fault: fault.name, caught });
        expect(caught, `found only ${JSON.stringify(found)}`).toBe(true);
      });
    }
  }

  test('pages that agree with each other pass', () => {
    expect(comparePages(GOOD_PAGES)).toEqual([]);
  });

  for (const fault of PAGE_FAULTS) {
    test(`${fault.criterion} ${fault.name}`, () => {
      const found = comparePages(fault.pages);
      const caught = found.length > 0 && found.every((problem) => problem.criterion === fault.criterion);
      saveEvidence('fault', `${fault.criterion}-${fault.name}`, { criterion: fault.criterion, fault: fault.name, caught });
      expect(caught, `found ${JSON.stringify(found)}`).toBe(true);
    });
  }
});
