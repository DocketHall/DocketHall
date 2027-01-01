/**
 * What the tests listen for. Each check returns the problems it heard, as { criterion, what }, and none when all is well.
 * specs/01-planted-faults.spec.js shows that each one hears a fault.
 */

const quote = (said) => (said.length ? said.map((phrase) => `“${phrase}”`).join(' ') : 'nothing');
const wording = (words) => `“${words.source}”`;
const plain = (text) => text.toLowerCase().replace(/[^\p{L}\p{N}]+/gu, '');

/** Wait like a person before the key: pressed the moment the focus arrives, it makes VoiceOver lose about a third of what comes next. */
export const press = (page, target, key = 'Enter') => async () => {
  await target.focus();
  await page.waitForTimeout(250);
  await page.keyboard.press(key);
};

/** For `speech.during`, when a message is due: the app lets VoiceOver finish announcing the focus first, so it can come late. */
export const FOR_A_MESSAGE = { quiet: 3000 };

/** Each of these must be said, whatever else is. */
export const missing = (criterion, said, ...wanted) => wanted
  .filter((words) => !words.test(said.join(' | ')))
  .map((words) => ({ criterion, what: `VoiceOver did not say ${wording(words)}. It said ${quote(said)}` }));

/** The name, role and state must come together, in one phrase. */
export const missingTogether = (criterion, said, ...wanted) => (said.some((phrase) => wanted.every((words) => words.test(phrase)))
  ? [] : [{ criterion, what: `VoiceOver did not say ${wanted.map(wording).join(' with ')}. It said ${quote(said)}` }]);

/** Moving to a control says what it is. `words` are its name, its role and its state. */
export async function hearControl(page, speech, target, ...words) {
  await speech.during(() => page.evaluate(() => /** @type {HTMLElement} */ (document.activeElement)?.blur()));
  return missingTogether('4.1.2', await speech.during(() => target.focus()), ...words);
}

/** Following the skip link moves VoiceOver to where the main content begins, past the menus. */
export async function hearSkipLink(page, voiceOver, speech) {
  const link = page.locator('.skip-link');
  await speech.during(() => page.locator('header a, header button').first().focus());
  const problems = missingTogether('2.4.1', await speech.during(() => link.focus()), /Skip to main content/i, /link/i);
  const begins = await page.locator('main').evaluate((main) => /** @type {HTMLElement} */ (main).innerText
    .split('\n').find((line) => /\p{L}{3}/u.test(line))?.trim() || '');
  const landed = await speech.during(press(page, link));
  // VoiceOver lands on the main part itself or on the first thing in it. One step on reads that thing in the first
  // case, and one step back again reads it in the second.
  const next = await speech.during(() => voiceOver.next({ capture: false }));
  const here = await speech.during(() => voiceOver.previous({ capture: false }));
  const start = plain(begins).slice(0, 15);
  if (!start || !landed.some((phrase) => /\bmain\b(?! content)/i.test(phrase)) || ![next, here].some((said) => plain(said.join(' ')).includes(start))) {
    problems.push({ criterion: '2.4.1', what: `After the skip link, VoiceOver was not at “${begins}”, where the main content begins. It said ${quote(landed)}, then ${quote(next)}, and then ${quote(here)}` });
  }
  return problems;
}
