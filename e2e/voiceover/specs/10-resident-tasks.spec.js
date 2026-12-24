import { test, expect } from '../fixture.js';

/** What a resident hears while doing a whole task with the keyboard. */
test.describe('resident tasks', () => {
  const open = async (page, voiceOver, address, ...buttons) => {
    await page.goto(address, { waitUntil: 'networkidle' });
    for (const name of buttons) await page.getByRole('button', { name }).first().click();
    await voiceOver.navigateToWebContent();
  };
  const press = (page, target, key = 'Enter') => async () => {
    await target.focus();
    await page.keyboard.press(key);
  };
  /** Each of these must be said, whatever else is. */
  const expectHeard = (said, ...wanted) => {
    console.log(JSON.stringify(said));
    for (const words of wanted) expect(said.join(' | '), `VoiceOver should say ${words}`).toMatch(words);
  };

  test('signing in: the dialog, its fields and a wrong password', async ({ page, voiceOver, speech }) => {
    await open(page, voiceOver, '/');
    const opening = await speech.during(press(page, page.getByRole('button', { name: 'Sign In' }).first()));
    expectHeard(opening, /Sign In to/i, /Email or Username/i);
    expect(opening.join(' '), 'nothing is wrong yet').not.toMatch(/invalid/i);
    const dialog = page.getByRole('dialog');
    await dialog.getByLabel('Email or Username').fill('nobody');
    expectHeard(await speech.during(() => page.keyboard.press('Tab')), /Password/i);
    // More than once: a message and a change of focus come together, and one can hide the other.
    for (let round = 1; round <= 5; round++) {
      await page.route('**/api/login', (route) => route.fulfill({ status: 401, json: { detail: `Try ${round} did not match` } }));
      await dialog.getByLabel('Password').fill('wrong');
      await speech.during(() => dialog.getByLabel('Password').focus());
      expectHeard(await speech.during(() => page.keyboard.press('Enter')), new RegExp(`Try ${round} did not match`));
    }
  });

  test('a records request: the missing subject, the confirmation and the number', async ({ page, voiceOver, speech }) => {
    await open(page, voiceOver, '/records', '+ Request Public Record');
    const submit = page.getByRole('button', { name: 'Submit Request' });
    expectHeard(await speech.during(press(page, submit)), /Records Subject/i);
    // A quick server answers while the confirmation is still closing, when a message is easily lost.
    let round = 0;
    await page.route('**/api/records/requests/public', (route) => (round > 1
      ? route.fulfill({ status: 201, json: { request_number: `PRR-${round}`, due_date: '2027-01-03', status: 'Received' } }) : route.continue()));
    for (round = 1; round <= 4; round++) {
      await page.getByLabel('Records Subject').fill('2025 road paving contracts');
      expectHeard(await speech.during(press(page, submit)), /Send this records request/i, /cannot reply/i);
      expectHeard(await speech.during(press(page, page.getByRole('button', { name: 'Send Request' }))), round === 1 ? /Your request number is/i : new RegExp(`number is PRR-${round}`));
    }
  });

  test('asking for an accessible version: the request number, while its window is still open', async ({ page, voiceOver, speech }) => {
    await open(page, voiceOver, '/pages/accessibility-statement', 'Request an accessible version');
    const dialog = page.getByRole('dialog');
    await dialog.getByLabel('Email').fill('resident@example.com');
    expectHeard(await speech.during(press(page, dialog.getByRole('button', { name: 'Submit Request' }))), /request number \d+ received/i, /We aim to answer by/i);
  });

  test('a 311 request: the missing description and the number', async ({ page, voiceOver, speech }) => {
    await open(page, voiceOver, '/complaints', 'Request a City Service');
    const submit = page.getByRole('button', { name: 'Submit 311 Request' });
    expectHeard(await speech.during(press(page, submit)), /Maintenance Issue Description/i);
    await page.getByLabel('Maintenance Issue Description').fill('Deep pothole');
    await page.getByLabel('Location / Nearest Address').fill('12 Test Street');
    expectHeard(await speech.during(press(page, submit)), /Your work order number is/i);
  });

  test('a code complaint: the missing description and the number', async ({ page, voiceOver, speech }) => {
    await open(page, voiceOver, '/complaints', 'File a Code Complaint');
    const submit = page.getByRole('button', { name: 'Submit Complaint' });
    expectHeard(await speech.during(press(page, submit)), /Specific Conduct Complained About/i);
    await page.getByLabel('Specific Conduct Complained About').fill('Brush piled on the sidewalk');
    expectHeard(await speech.during(press(page, submit)), /Complaint .* filed/i);
  });

  test('searching records says how many were found', async ({ page, voiceOver, speech }) => {
    await open(page, voiceOver, '/records');
    const search = page.getByLabel('Search public records');
    expectHeard(await speech.during(() => search.focus()), /Search public records/i);
    expectHeard(await speech.during(() => page.keyboard.type('zzz')), /No |0 /i);
  });
});
