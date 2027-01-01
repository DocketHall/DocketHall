import { evidenceFor, test, expect } from '../fixture.js';
import { FOR_A_MESSAGE, hearControl, missing, missingTogether, press } from '../listening.js';
import { signIn } from '../sign-in.js';
import { askAboutLateFees } from '../../a11y/states.js';
import { newAgenda, newBill, newComplaint, newPermit, turnOffLateFees } from '../staff-records.js';

// The app's service worker answers requests itself, past the answers these tests make up.
test.use({ serviceWorkers: 'block' });

/**
 * What a staff member hears while doing a whole task with the keyboard. After each press, only what comes by itself
 * counts: nothing here moves VoiceOver to go and look for the result.
 */
test.describe('staff tasks', evidenceFor('4.1.2', '4.1.3'), () => {
  const open = async (page, voiceOver, address) => {
    await page.goto(address, { waitUntil: 'networkidle' });
    await voiceOver.navigateToWebContent();
  };
  /** A heading takes no focus of its own, so give it one before moving VoiceOver to it. */
  const heading = async (page, speech, name) => {
    const title = page.getByRole('heading', { name }).first();
    await title.evaluate((el) => { el.setAttribute('tabindex', '-1'); });
    return hearControl(page, speech, title, name, /heading/i);
  };

  test('permit review: the status, a missing reason and saving', async ({ page, voiceOver, speech, report }) => {
    await signIn(page);
    const permit = await newPermit(page);
    await open(page, voiceOver, `/app/permits-review/${permit.id}`);
    report(await heading(page, speech, new RegExp(permit.permit_number, 'i')));

    const menu = page.getByRole('button', { name: 'More permit actions' });
    // For a closed menu button VoiceOver says "menu pop up button", and not "collapsed".
    report(await hearControl(page, speech, menu, /More permit actions/i, /menu pop.?up button/i));
    report(missing('4.1.2', await speech.during(press(page, menu)), /menu/i));
    report(missingTogether('4.1.2', await speech.during(() => page.keyboard.press('Escape')), /More permit actions/i));

    const ask = page.getByRole('button', { name: 'Ask Applicant for Changes' });
    await speech.during(press(page, ask));
    const send = page.getByRole('button', { name: 'Send Request' });
    report(missing('4.1.2', await speech.during(press(page, send), FOR_A_MESSAGE), /What must the applicant change/i));
    await speech.during(press(page, page.getByRole('button', { name: 'Cancel' }).first()));

    const more = page.locator('summary', { hasText: 'More details (status, fee, dates)' });
    report(await hearControl(page, speech, more, /More details/i, /collapsed/i));
    await speech.during(press(page, more));
    const status = page.getByRole('combobox', { name: 'Status', exact: true });
    report(await hearControl(page, speech, status, /Status/i, /Submitted/i, /button|menu/i));
    await status.selectOption('under_review');
    const save = page.getByRole('button', { name: 'Save Review' });
    report(missing('4.1.3', await speech.during(press(page, save), FOR_A_MESSAGE), new RegExp(`Updated ${permit.permit_number}`, 'i')));
    await expect(save, 'focus stays on the button').toBeFocused();
  });

  test('code complaint case: a note, the status and a refused save', async ({ page, voiceOver, speech, report }) => {
    await signIn(page);
    const complaint = await newComplaint(page);
    await open(page, voiceOver, `/app/complaints-manage/${complaint.id}`);
    report(await heading(page, speech, new RegExp(complaint.complaint_number, 'i')));
    const status = page.getByRole('combobox', { name: 'Status', exact: true });
    report(await hearControl(page, speech, status, /Status/i, /button|menu/i));
    const save = page.getByRole('button', { name: 'Save Case' });
    await status.selectOption({ index: 1 });
    await page.getByLabel(/Internal Staff Notes/).fill('Visited the property');
    report(missing('4.1.3', await speech.during(press(page, save), FOR_A_MESSAGE), /Complaint updated/i));

    await page.route(`**/api/complaints/${complaint.id}`, (route) => (route.request().method() === 'PATCH'
      ? route.fulfill({ status: 409, json: { detail: 'Somebody else changed this case' } }) : route.continue()));
    await page.getByLabel(/Internal Staff Notes/).fill('Visited again');
    report(missing('4.1.3', await speech.during(press(page, save), FOR_A_MESSAGE), /Somebody else changed this case/i));
    await expect(page.getByRole('alert').filter({ hasText: 'Somebody else' }), 'focus goes to the message').toBeFocused();

    const messages = page.locator('summary', { hasText: 'Messages' });
    report(await hearControl(page, speech, messages, /Messages/i, /collapsed/i));
    await speech.during(press(page, messages));
    await page.getByLabel(/Write an update/).fill('Called the owner');
    await page.getByRole('checkbox', { name: /Internal note/ }).check();
    report(missing('4.1.3', await speech.during(press(page, page.getByRole('button', { name: 'Send Message' })), FOR_A_MESSAGE), /Internal note added/i));
  });

  test('agenda item: adding, editing, moving and saving the meeting', async ({ page, voiceOver, speech, report }) => {
    await signIn(page);
    const agenda = await newAgenda(page, 'Listening meeting', 'Minutes');
    await open(page, voiceOver, `/app/agendas/${agenda.id}`);
    report(await heading(page, speech, /Listening meeting/i));

    const add = page.getByRole('button', { name: 'Add Item' });
    report(missing('4.1.2', await speech.during(press(page, add)), /Item Title/i));
    await page.getByLabel('Item Title (required)').fill('Street paving');
    report(missing('4.1.3', await speech.during(press(page, add), FOR_A_MESSAGE), /Street paving/i));

    const title = page.getByRole('button', { name: /^Street paving\./ });
    report(await hearControl(page, speech, title, /Street paving/i, /button/i));
    await speech.during(press(page, title));
    await page.keyboard.type('Road paving');
    report(missingTogether('4.1.2', await speech.during(() => page.keyboard.press('Enter'), FOR_A_MESSAGE), /Road paving/i, /button/i));

    const up = page.getByRole('button', { name: 'Move item "Road paving" up' });
    report(await hearControl(page, speech, up, /Move item .*Road paving.* up/i, /button/i));
    report(missing('4.1.3', await speech.during(press(page, up), FOR_A_MESSAGE), /Road paving moved to position 1 of 2/i));
    await expect(up, 'focus stays with the item that moved').toBeFocused();

    const more = page.getByRole('button', { name: 'More actions for item Road paving' });
    report(await hearControl(page, speech, more, /More actions for item Road paving/i, /menu pop.?up button/i));
    report(missing('4.1.2', await speech.during(press(page, more)), /menu/i));
    const revised = page.getByRole('menuitem', { name: 'Mark as Revised: Road paving' });
    report(missing('4.1.3', await speech.during(press(page, revised), FOR_A_MESSAGE), /Road paving: Mark as Revised/i));

    await speech.during(press(page, more));
    const remove = page.getByRole('menuitem', { name: 'Remove Item: Road paving' });
    report(missing('4.1.2', await speech.during(press(page, remove)), /Delete the item .*Road paving/i, /dialog/i));
    report(missingTogether('4.1.2', await speech.during(() => page.keyboard.press('Escape')), /More actions for item Road paving/i, /button/i));
  });

  test('utility billing: a payment that is refused, then recorded', async ({ page, voiceOver, speech, report }) => {
    await signIn(page);
    const bill = await newBill(page);
    await open(page, voiceOver, '/app/utilities-manage/batch');
    report(await heading(page, speech, /Meter Reader/i));

    const row = page.getByRole('row').filter({ hasText: bill.reference_number });
    const first = row.getByRole('button', { name: `Record Payment for bill ${bill.reference_number}` });
    report(await hearControl(page, speech, first, /Record Payment for bill/i, /button/i));
    report(missing('4.1.2', await speech.during(press(page, first)), /Record Payment/i, /heading/i));
    await page.getByLabel(/^Amount \(\$\)/).fill('abc');
    const confirm = page.getByRole('button', { name: 'Confirm Payment' });
    report(missing('4.1.3', await speech.during(press(page, confirm), FOR_A_MESSAGE), /Enter a dollar amount/i));
    await page.getByLabel(/^Amount \(\$\)/).fill('10.00');
    const said = await speech.during(press(page, confirm), FOR_A_MESSAGE);
    report(missing('4.1.3', said, /Recorded payment on/i));
    expect.soft(await page.evaluate(() => document.activeElement?.tagName), 'focus is not lost when the form closes').not.toBe('BODY');
  });

  test('automatic late fees: the settings, a refused value and saving', async ({ page, voiceOver, speech, report }) => {
    await signIn(page);
    await turnOffLateFees(page);
    await open(page, voiceOver, '/app/automatic-late-fees');
    report(await heading(page, speech, /Automatic Late Fees/i));
    const daily = page.getByRole('checkbox', { name: 'Charge late fees automatically every day' });
    report(await hearControl(page, speech, daily, /Charge late fees automatically/i, /\bunchecked/i, /checkbox/i));
    report(await hearControl(page, speech, page.getByLabel('Kind of Fee'), /Kind of Fee/i, /Flat dollar fee/i, /button|menu/i));

    const save = page.getByRole('button', { name: 'Save Late Fees' });
    await page.getByLabel(/^Late Fee \(\$\)/).fill('abc');
    report(missing('4.1.3', await speech.during(press(page, save), FOR_A_MESSAGE), /Late Fee/i, /amount|number|dollar/i));
    await expect(page.getByLabel(/^Late Fee \(\$\)/), 'focus goes to the field').toBeFocused();
    await page.getByLabel(/^Late Fee \(\$\)/).fill('5.00');
    report(missing('4.1.3', await speech.during(press(page, save), FOR_A_MESSAGE), /Saved\. Automatic late fees are off/i));

    // The server asks before it charges anybody. Nothing is saved.
    await askAboutLateFees(page);
    await speech.during(press(page, daily, 'Space'));
    report(missing('4.1.2', await speech.during(press(page, save)), /Charge late fees automatically\?/i, /dialog/i));
    report(missingTogether('4.1.2', await speech.during(() => page.keyboard.press('Escape')), /Save Late Fees/i, /button/i));
  });
});
