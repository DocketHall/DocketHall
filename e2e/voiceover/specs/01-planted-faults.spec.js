import { evidenceFor, note, test, expect } from '../fixture.js';
import { hearControl, hearSkipLink, missing, missingTogether, press } from '../listening.js';

const parts = {
  skip: '<a class="skip-link" href="#main">Skip to main content</a>',
  save: '<button type="button">Save draft</button>',
  box: '<label><input type="checkbox"> Email me</label>',
  tab: '<button type="button" role="tab" aria-selected="true">Bills</button>',
  more: '<button type="button" aria-expanded="false" onclick="this.setAttribute(\'aria-expanded\', \'true\')">Details</button>',
  year: '<label>Year <select><option>2026</option><option>2025</option></select></label>',
  told: '<p id="told" role="status"></p>',
  title: '<h2>Fees</h2>',
  ask: '<button type="button" onclick="asking.showModal()">Remove</button><dialog id="asking" aria-label="Remove this fee?"><button type="button" autofocus>Keep it</button></dialog>',
};
const practice = (changed = {}) => {
  const has = { ...parts, ...changed };
  return `<!doctype html><html lang="en"><title>Practice page</title><body>${has.skip}
<header><a href="/home">Home</a> <a href="/news">News</a></header>
<main id="main" tabindex="-1"><h1>Dog licenses</h1>${has.save}${has.box}<div role="tablist" aria-label="Accounts">${has.tab}</div>${has.title}${has.more}${has.year}${has.ask}
<button type="button" onclick="setTimeout(() => { told.textContent = 'Your request was sent'; }, 500)">Send</button>${has.told}</main></body></html>`;
};

const FAULTS = [
  { criterion: '2.4.1', fault: 'skip link that goes nowhere', html: practice({ skip: '<a class="skip-link" href="#nowhere">Skip to main content</a>' }) },
  { criterion: '4.1.2', fault: 'button without a name', html: practice({ save: '<button type="button"><svg width="16" height="16" aria-hidden="true"><path d="M0 0h16v16H0z"/></svg></button>' }) },
  { criterion: '4.1.2', fault: 'checkbox that never says it was checked', html: practice({ box: '<div role="checkbox" aria-checked="false" tabindex="0" onkeydown="this.firstChild.textContent = \'☑\'"><span aria-hidden="true">☐</span> Email me</div>' }) },
  { criterion: '4.1.2', fault: 'chosen tab that does not say so', html: practice({ tab: '<button type="button" role="tab" aria-selected="false">Bills</button>' }) },
  { criterion: '4.1.2', fault: 'button that does not say it opened something', html: practice({ more: '<button type="button">Details</button>' }) },
  { criterion: '4.1.2', fault: 'title that is not a heading', html: practice({ title: '<p><strong>Fees</strong></p>' }) },
  { criterion: '4.1.2', fault: 'question that does not say it is a dialog', html: practice({ ask: '<button type="button" onclick="asking.hidden = false; asking.firstChild.focus()">Remove</button><div id="asking" hidden><button type="button">Keep it</button></div>' }) },
  { criterion: '4.1.3', fault: 'message in no live region', html: practice({ told: '<p id="told"></p>' }) },
];

/** VoiceOver must notice a fault, or its silence about DocketHall means nothing. */
test.describe('VoiceOver on practice pages', () => {
  /** Every check on one page, and all that was said. */
  const listen = async ({ page, voiceOver, speech }, html) => {
    await page.route('http://practice.test/', (route) => route.fulfill({ contentType: 'text/html', body: html }));
    await page.goto('http://practice.test/');
    await voiceOver.navigateToWebContent();
    const start = speech.phrases.length;
    const main = page.locator('main');
    const [save, more, send] = [main.locator('button').first(), main.locator('button', { hasText: 'Details' }), main.locator('button', { hasText: 'Send' })];
    const box = main.locator('input, [role=checkbox]');
    // Heard first, so that the message comes when VoiceOver has nothing else to say.
    const sent = async () => {
      await speech.during(() => send.focus());
      return speech.during(() => page.keyboard.press('Enter'));
    };
    const problems = [
      ...await hearSkipLink(page, voiceOver, speech),
      ...await hearControl(page, speech, save, /Save draft/i, /button/i),
      ...await hearControl(page, speech, box, /Email me/i, /\bunchecked/i, /checkbox/i),
      ...missingTogether('4.1.2', await speech.during(press(page, box, 'Space')), /\bchecked/i),
      ...await hearControl(page, speech, main.getByRole('tab'), /Bills/i, /\bselected/i, /tab/i),
      ...await hearControl(page, speech, more, /Details/i, /button/i),
      ...missingTogether('4.1.2', await speech.during(press(page, more)), /expanded/i),
      ...await hearControl(page, speech, main.locator('select'), /Year/i, /2026/, /button/i),
      ...missing('4.1.3', await sent(), /Your request was sent/i),
    ];
    const title = main.getByText('Fees', { exact: true });
    await title.evaluate((el) => { el.setAttribute('tabindex', '-1'); });
    problems.push(...await hearControl(page, speech, title, /Fees/i, /heading/i));
    await speech.during(() => main.getByRole('button', { name: 'Remove' }).focus());
    problems.push(...missing('4.1.2', await speech.during(() => page.keyboard.press('Enter')), /Remove this fee/i, /dialog/i));
    return { problems, heard: speech.phrases.slice(start).map((phrase) => phrase.text) };
  };

  test('a page with nothing wrong', {
    annotation: [evidenceFor('2.4.1', '4.1.2', '4.1.3').annotation, note('practice', true)],
  }, async ({ page, voiceOver, speech, report }) => {
    report((await listen({ page, voiceOver, speech }, practice())).problems);
  });

  for (const { criterion, fault, html } of FAULTS) {
    test(`${criterion} ${fault}`, { annotation: note('fault', { criterion, fault }) }, async ({ page, voiceOver, speech }, testInfo) => {
      const { problems, heard } = await listen({ page, voiceOver, speech }, html);
      testInfo.annotations.push(note('heard', heard));
      // Only this fault: the rest of the page was heard well, so VoiceOver was not just silent.
      expect([...new Set(problems.map((problem) => problem.criterion))], JSON.stringify(problems)).toEqual([criterion]);
    });
  }
});
