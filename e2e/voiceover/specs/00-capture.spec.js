import { test, expect } from '../fixture.js';

const ROUNDS = 20;

// The case that asking VoiceOver for its last phrase loses: focus and a status at the same moment.
test('every phrase is captured when a heading and a status message come together', async ({ page, voiceOver, speech }) => {
  await page.setContent(`<!doctype html><html lang="en"><title>Capture</title><main>
    <h1>Capture test</h1><button type="button">Save</button>
    <h2 tabindex="-1">Results</h2><div role="status"></div></main></html>`);
  await voiceOver.navigateToWebContent();

  const heard = [];
  for (let round = 1; round <= ROUNDS; round++) {
    await speech.during(() => page.locator('button').focus());
    const said = await speech.during(() => page.evaluate((n) => {
      document.querySelector('h2').textContent = `Results ${n}`;
      document.querySelector('h2').focus();
      document.querySelector('[role=status]').textContent = `Saved item ${n}`;
    }, round));
    heard.push(said);
    console.log(round, JSON.stringify(said));
  }
  const lost = heard.flatMap((said, i) => [`Results ${i + 1}`, `Saved item ${i + 1}`]
    .filter((words) => !said.some((phrase) => phrase.toLowerCase().includes(words.toLowerCase()))));
  expect(lost, 'phrases that were not heard').toEqual([]);
});
