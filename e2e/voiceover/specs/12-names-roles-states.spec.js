import { evidenceFor, test } from '../fixture.js';
import { hearControl, missing, missingTogether, press } from '../listening.js';
import { signIn } from '../sign-in.js';

/** One of each kind of control, on the pages where residents and staff meet it. None of these tests saves anything. */
test.describe('names, roles and states', evidenceFor('4.1.2'), () => {
  const open = async (page, voiceOver, address) => {
    await page.goto(address, { waitUntil: 'networkidle' });
    await voiceOver.navigateToWebContent();
  };

  test('home page: a button that opens the search', async ({ page, voiceOver, speech, report }) => {
    await open(page, voiceOver, '/');
    const search = page.locator('header button[aria-expanded]').first();
    report(await hearControl(page, speech, search, /Search city services/i, /collapsed/i, /button/i));
    // The search keeps the focus while it is open, so the button is heard as it is pressed and once the search is closed.
    report(missingTogether('4.1.2', await speech.during(press(page, search)), /Close search/i, /expanded/i, /button/i));
    report(missingTogether('4.1.2', await speech.during(() => page.keyboard.press('Escape')), /Search city services/i, /collapsed/i, /button/i));
  });

  test('complaints page: the chosen form and a checkbox', async ({ page, voiceOver, speech, report }) => {
    await open(page, voiceOver, '/complaints');
    const file = page.getByRole('button', { name: 'File a Code Complaint' });
    report(await hearControl(page, speech, file, /File a Code Complaint/i, /button/i));
    await speech.during(press(page, file));
    report(await hearControl(page, speech, file, /File a Code Complaint/i, /\b(selected|pressed|on)\b/i, /button/i));
    const box = page.getByRole('checkbox', { name: 'File anonymously' });
    report(await hearControl(page, speech, box, /File anonymously/i, /\bunchecked/i, /checkbox/i));
    report(missingTogether('4.1.2', await speech.during(press(page, box, 'Space')), /\bchecked/i));
  });

  test('records page: a menu of choices', async ({ page, voiceOver, speech, report }) => {
    await open(page, voiceOver, '/records');
    const menu = page.getByLabel('Filter by Category');
    const chosen = await menu.evaluate((select) => /** @type {HTMLSelectElement} */ (select).selectedOptions[0].text);
    report(await hearControl(page, speech, menu, /Filter by Category/i, new RegExp(chosen, 'i'), /button|menu/i));
  });

  test('staff users page: tabs, a menu of choices, a part that opens and a checkbox', async ({ page, voiceOver, speech, report }) => {
    await signIn(page);
    await open(page, voiceOver, '/app/users');
    report(await hearControl(page, speech, page.getByRole('tab', { name: 'Users Directory' }), /Users Directory/i, /\bselected/i, /tab/i));
    report(await hearControl(page, speech, page.getByLabel('Filter by user type'), /Filter by user type/i, /All User Types/i, /button|menu/i));
    report(missingTogether('4.1.2', await speech.during(press(page, page.getByRole('tab', { name: 'Users Directory' }), 'ArrowRight')), /Add User/i, /\bselected/i, /tab/i));
    const more = page.locator('summary', { hasText: 'Customize' });
    report(await hearControl(page, speech, more, /Customize/i, /collapsed/i));
    await speech.during(press(page, more));
    report(await hearControl(page, speech, more, /Customize/i, /expanded/i));
    const box = page.getByRole('tabpanel').getByRole('checkbox').first();
    const name = await box.evaluate((input) => /** @type {HTMLInputElement} */ (input).labels[0].innerText.trim());
    report(await hearControl(page, speech, box, new RegExp(name.replace(/[^\w\s]+/g, '.*'), 'i'), /\bunchecked/i, /checkbox/i));
    report(missingTogether('4.1.2', await speech.during(press(page, box, 'Space')), /\bchecked/i));
  });

  test('staff modules page: a button that opens a list, its checkboxes and a dialog', async ({ page, voiceOver, speech, report }) => {
    await signIn(page);
    await open(page, voiceOver, '/app/modules');
    const more = page.getByRole('button', { name: /capabilities/ }).first();
    report(await hearControl(page, speech, more, /capabilities/i, /collapsed/i, /button/i));
    report(missingTogether('4.1.2', await speech.during(press(page, more)), /expanded/i));
    report(await hearControl(page, speech, page.getByRole('checkbox', { checked: true }).first(), /\bchecked/i, /checkbox/i));
    const off = page.getByRole('button', { name: /^Disable / }).first();
    report(missing('4.1.2', await speech.during(press(page, off)), /Disable .*\bdialog/i, /button/i));
    report(missingTogether('4.1.2', await speech.during(() => page.keyboard.press('Escape')), /Disable /i, /button/i));
  });
});
