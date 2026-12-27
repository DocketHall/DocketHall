import { evidenceFor, test, expect } from '../fixture.js';
import { FOR_A_MESSAGE, missing, press } from '../listening.js';

/** What a resident hears while doing a whole task with the keyboard. */
test.describe('resident tasks', evidenceFor('4.1.2', '4.1.3'), () => {
  const open = async (page, voiceOver, address, ...buttons) => {
    await page.goto(address, { waitUntil: 'networkidle' });
    for (const name of buttons) await page.getByRole('button', { name }).first().click();
    await voiceOver.navigateToWebContent();
  };

  test('signing in: the dialog, its fields and a wrong password', async ({ page, voiceOver, speech, report }) => {
    await open(page, voiceOver, '/');
    const opening = await speech.during(press(page, page.getByRole('button', { name: 'Sign In' }).first()));
    report(missing('4.1.2', opening, /Sign In to/i, /Email or Username/i));
    expect(opening.join(' '), 'nothing is wrong yet').not.toMatch(/invalid/i);
    const dialog = page.getByRole('dialog');
    await dialog.getByLabel('Email or Username').fill('nobody');
    report(missing('4.1.2', await speech.during(() => page.keyboard.press('Tab')), /Password/i));
    // More than once: a message and a change of focus come together, and one can hide the other.
    for (let round = 1; round <= 5; round++) {
      await page.route('**/api/login', (route) => route.fulfill({ status: 401, json: { detail: `Try ${round} did not match` } }));
      await dialog.getByLabel('Password').fill('wrong');
      await speech.during(() => dialog.getByLabel('Password').focus());
      report(missing('4.1.3', await speech.during(() => page.keyboard.press('Enter'), FOR_A_MESSAGE), new RegExp(`Try ${round} did not match`)));
    }
  });

  test('a records request: the missing subject, the confirmation and the number', async ({ page, voiceOver, speech, report }) => {
    await open(page, voiceOver, '/records', '+ Request Public Record');
    const submit = page.getByRole('button', { name: 'Submit Request' });
    report(missing('4.1.2', await speech.during(press(page, submit)), /Records Subject/i));
    // A quick server answers while the confirmation is still closing, when what comes next is easily lost.
    let round = 0;
    await page.route('**/api/records/requests/public', (route) => (round > 1
      ? route.fulfill({ status: 201, json: { request_number: `PRR-${round}`, due_date: '2027-01-03', status: 'Received' } }) : route.continue()));
    for (round = 1; round <= 4; round++) {
      await page.getByLabel('Records Subject').fill('2025 road paving contracts');
      report(missing('4.1.2', await speech.during(press(page, submit)), /Send this records request/i, /cannot reply/i));
      report(missing('4.1.3', await speech.during(press(page, page.getByRole('button', { name: 'Send Request' })), FOR_A_MESSAGE), round === 1 ? /Your request number is\W+PRR-\d{4}/i : new RegExp(`number is\\W+PRR-${round}`)));
    }
  });

  test('asking for an accessible version: every field, a missing address, and the request number', async ({ page, voiceOver, speech, report }) => {
    await open(page, voiceOver, '/pages/accessibility-statement');
    const opener = page.getByRole('button', { name: 'Request an accessible version' }).first();
    report(missing('4.1.2', await speech.during(press(page, opener)), /Request an Accessible Version/i, /dialog/i, /Your name \(?optional/i));
    const dialog = page.getByRole('dialog');
    await expect(dialog.getByLabel(/^Your name/), 'where the form begins').toBeFocused();
    await page.keyboard.type('Pat Doe');
    const typeIn = async (label, text, ...words) => {
      const field = dialog.getByLabel(label);
      const said = await speech.during(async () => {
        for (let presses = 0; presses < 6 && !(await field.evaluate((el) => el === document.activeElement)); presses++) await page.keyboard.press('Tab');
      });
      await expect(field, 'Tab reaches it').toBeFocused();
      report(missing('4.1.2', said, ...words));
      if (text) await page.keyboard.type(text);
    };
    const submit = press(page, dialog.getByRole('button', { name: 'Submit Request' }));
    await typeIn('Email', '', /Email/i, /Enter an email address or a phone number/i);
    await typeIn('Phone', '', /Phone/i, /Enter an email address or a phone number/i);
    await typeIn(/^Format or accommodation/, 'Large print', /Format or accommodation details/i, /For example/i);
    report(missing('4.1.3', await speech.during(submit, FOR_A_MESSAGE), /Enter an email address or a phone number/i));
    await expect(dialog.getByLabel('Email'), 'the first field to correct').toBeFocused();
    await page.keyboard.type('resident@example.com');
    report(missing('4.1.3', await speech.during(submit, FOR_A_MESSAGE), /request #?(number )?\d+ received/i, /We aim to answer by/i));
  });

  test('a 311 request: the missing description and the number', async ({ page, voiceOver, speech, report }) => {
    await open(page, voiceOver, '/complaints', 'Request a City Service');
    const submit = page.getByRole('button', { name: 'Submit 311 Request' });
    report(missing('4.1.2', await speech.during(press(page, submit)), /Maintenance Issue Description/i));
    await page.getByLabel('Maintenance Issue Description').fill('Deep pothole');
    await page.getByLabel('Location / Nearest Address').fill('12 Test Street');
    report(missing('4.1.3', await speech.during(press(page, submit), FOR_A_MESSAGE), /Your work order number is\W+WO-\d{4}/i));
  });

  test('a code complaint: the missing description and the number', async ({ page, voiceOver, speech, report }) => {
    await open(page, voiceOver, '/complaints', 'File a Code Complaint');
    const submit = page.getByRole('button', { name: 'Submit Complaint' });
    report(missing('4.1.2', await speech.during(press(page, submit)), /Specific Conduct Complained About/i));
    await page.getByLabel('Specific Conduct Complained About').fill('Brush piled on the sidewalk');
    report(missing('4.1.3', await speech.during(press(page, submit), FOR_A_MESSAGE), /Complaint\W+CMP-\d{4}.* filed/i));
  });

  test('searching records says how many were found', async ({ page, voiceOver, speech, report }) => {
    await open(page, voiceOver, '/records');
    const search = page.getByLabel('Search public records');
    report(missing('4.1.2', await speech.during(() => search.focus()), /Search public records/i));
    report(missing('4.1.3', await speech.during(() => page.keyboard.type('zzz'), FOR_A_MESSAGE), /No |0 /i));
  });
});
