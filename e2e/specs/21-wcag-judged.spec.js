import { test, expect } from '@playwright/test';
import { emptyForms, holdBack } from '../a11y/actions.js';
import { saveEvidence } from '../a11y/evidence.js';
import { EXAM } from '../a11y/exam.js';
import { answers, fingerprint, gather, judge, QUESTIONS } from '../a11y/judge.js';
import { openState } from '../a11y/open.js';
import { STATES } from '../a11y/states.js';

const criteria = Object.keys(QUESTIONS);

/** Words and pictures that somebody has to read. The judge's answers are in e2e/a11y/answers.json. */
test.describe('WCAG criteria that are judged', () => {
  for (const state of STATES) {
    test(state.id, async ({ page }) => {
      test.setTimeout(90_000);
      await openState(page, state);
      const items = await gather(page);
      if (!state.open) {
        const held = await holdBack(page);
        const { messages } = await emptyForms(page, held);
        const tabs = page.locator('main [role=tab][aria-selected=false]');
        const names = await tabs.allInnerTexts();
        for (const name of names) {
          const tab = page.locator('main').getByRole('tab', { name: name.trim(), exact: true }).first();
          if (!await tab.isVisible()) continue;
          await tab.click();
          await page.waitForLoadState('networkidle');
          items.push(...await gather(page));
        }
        items.push(...messages.filter((m) => m.words).map((m) => ({ criterion: '3.3.3', evidence: `For the field "${m.field}", the message: ${m.words}` })));
      }
      const { problems, waiting, ids } = judge(items);
      // New words need no new answer before they can be merged. Until they have one, the report says so.
      saveEvidence('judge', state.id, { state: state.id, criteria, problems, waiting: [...new Set(waiting.map((item) => item.criterion))], items: waiting, ids });
      expect(problems).toEqual([]);
    });
  }

  test('the judge knows good from bad', () => {
    const known = answers();
    for (const example of EXAM) {
      const answer = known[fingerprint(example)];
      if (example.good) expect(answer?.pass, `${example.evidence} is good`).toBe(true);
      else saveEvidence('fault', `judge-${fingerprint(example)}`, { criterion: example.criterion, way: 'judge', fault: example.evidence, caught: answer?.pass === false });
      if (!example.good) expect(answer?.pass, `${example.evidence} is bad`).toBe(false);
    }
  });
});
