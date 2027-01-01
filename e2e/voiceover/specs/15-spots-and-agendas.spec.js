import { evidenceFor, test, expect } from '../fixture.js';
import { FOR_A_MESSAGE, hearControl, missing, missingTogether, press } from '../listening.js';
import { signIn } from '../sign-in.js';
import { askToConfirm } from '../../a11y/states.js';
import { newAgenda, newPastAgenda, send } from '../staff-records.js';
import { day } from '../../fixtures/days.js';

// The app's service worker answers requests itself, past the answers these tests make up.
test.use({ serviceWorkers: 'block' });

const open = async (page, voiceOver, address) => {
  await page.goto(address, { waitUntil: 'networkidle' });
  await voiceOver.navigateToWebContent();
};

test.describe('reserving a spot', evidenceFor('4.1.2', '4.1.3'), () => {
  test('a place, a spot, a wrong email and every step to the end', async ({ page, voiceOver, speech, report }) => {
    await open(page, voiceOver, '/reserve/dock-season');
    try {
      const place = page.getByLabel('Location');
      report(await hearControl(page, speech, place, /Location/i, /North dock/i, /button|menu/i));
      await place.selectOption({ label: 'South dock' });

      const spot = page.getByRole('button', { name: /^Spot 2-4 / });
      report(await hearControl(page, speech, spot, /Spot 2.4 open/i, /button/i));
      report(missing('4.1.3', await speech.during(press(page, spot), FOR_A_MESSAGE), /Selected: South dock 2.4/i, /90/));

      const hold = page.getByRole('button', { name: /^Continue and hold/ });
      report(missing('4.1.2', await speech.during(press(page, hold)), /Your name/i));
      await page.getByLabel('Your name').fill('Pat Doe');
      const email = page.getByLabel('Email');
      report(await hearControl(page, speech, email, /Email/i, /edit text|text field|email field/i));
      await email.fill('pat@example');  // the browser lets this through, and the server does not
      report(missing('4.1.3', await speech.during(press(page, hold), FOR_A_MESSAGE), /Email/i, /valid|invalid/i));
      await expect(email, 'focus goes to the field to fix').toBeFocused();
      await email.fill('pat@example.com');
      report(missing('4.1.2', await speech.during(press(page, hold), FOR_A_MESSAGE), /Your details/i, /heading/i));

      const agree = page.getByRole('checkbox', { name: /I accept this agreement/ });
      report(await hearControl(page, speech, agree, /I accept this agreement/i, /\bunchecked/i, /checkbox/i));
      await speech.during(press(page, agree, 'Space'));
      report(missing('4.1.2', await speech.during(press(page, page.getByRole('button', { name: 'Continue', exact: true })), FOR_A_MESSAGE), /Check your reservation/i, /heading/i));
      report(missing('4.1.2', await speech.during(press(page, page.getByRole('button', { name: /^I will pay/ })), FOR_A_MESSAGE), /Reserved\. Pay/i, /heading/i));
    } finally {
      const number = await page.evaluate(() => sessionStorage.getItem('dockethall_spot_order'));
      if (number) await send(page, 'DELETE', `/api/calendar/spots/public/orders/${number}`);
    }
  });
});

test.describe('leaving, trying again and confirming', evidenceFor('4.1.2', '4.1.3'), () => {
  test('leaving a records request that is not sent', async ({ page, voiceOver, speech, report }) => {
    await page.goto('/records', { waitUntil: 'networkidle' });
    await page.getByRole('button', { name: '+ Request Public Record' }).first().click();
    await voiceOver.navigateToWebContent();
    const subject = page.getByLabel('Records Subject');
    await subject.focus();
    await page.keyboard.type('Paving contracts');
    const away = page.locator('header').getByRole('link').first();
    report(missing('4.1.2', await speech.during(press(page, away)), /Leave without saving/i, /dialog/i));
    await speech.during(press(page, page.getByRole('button', { name: 'Keep editing' })));
    await expect(subject, 'the words are still there').toHaveValue('Paving contracts');
    expect(await page.evaluate(() => document.activeElement?.tagName), 'focus is not lost when the question closes').not.toBe('BODY');
  });

  test('a page that does not load, and trying again', async ({ page, voiceOver, speech, report }) => {
    let fails = true;
    await page.route('**/api/directory/public**', (route) => (fails
      ? route.fulfill({ status: 500, json: { detail: 'The city did not answer' } }) : route.continue()));
    await open(page, voiceOver, '/directory');
    const again = page.getByRole('button', { name: 'Try Again' }).first();
    report(await hearControl(page, speech, again, /Try Again/i, /button/i));
    // It fails once more, and then loads.
    report(missing('4.1.3', await speech.during(press(page, again), FOR_A_MESSAGE), /The city did not answer/i));
    fails = false;
    report(missing('4.1.2', await speech.during(press(page, again), FOR_A_MESSAGE), /heading/i));
    await expect(again).toHaveCount(0);
    expect(await page.evaluate(() => document.activeElement?.tagName), 'focus is not lost when the button goes').not.toBe('BODY');
  });

  test('confirming with Microsoft 365 before a save', async ({ page, voiceOver, speech, report }) => {
    await signIn(page);
    await askToConfirm(page, '**/api/payments/automation-settings');
    await open(page, voiceOver, '/app/automatic-late-fees');
    await page.getByLabel(/^Late Fee \(\$\)/).fill('5.25');
    const save = page.getByRole('button', { name: 'Save Late Fees' });
    report(missing('4.1.2', await speech.during(press(page, save), FOR_A_MESSAGE), /Confirm your password/i, /dialog/i));
    const confirm = page.getByRole('dialog').getByRole('link', { name: /Confirm with Microsoft 365/ });
    report(await hearControl(page, speech, confirm, /Confirm with Microsoft 365/i, /opens in new tab/i, /link/i));
    report(missingTogether('4.1.2', await speech.during(() => page.keyboard.press('Escape')), /Save Late Fees/i, /button/i));
  });
});

/** An agenda from its start to its end, as the clerk hears it. */
test.describe('agenda from start to end', evidenceFor('4.1.2', '4.1.3'), () => {
  test('starting an agenda: the dialog and its fields', async ({ page, voiceOver, speech, report }) => {
    await signIn(page);
    await open(page, voiceOver, '/app/agendas');
    const opener = page.getByRole('button', { name: 'New Agenda', exact: true });
    report(missing('4.1.2', await speech.during(press(page, opener)), /New Agenda/i, /dialog/i));
    report(await hearControl(page, speech, page.getByRole('dialog').getByLabel('Start the Agenda With'), /Start the Agenda With/i, /button|menu/i));
    report(missingTogether('4.1.2', await speech.during(() => page.keyboard.press('Escape')), /New Agenda/i, /button/i));
  });

  test('publishing: what is missing, the date, the question and the result', async ({ page, voiceOver, speech, report }) => {
    await signIn(page);
    const agenda = await newPastAgenda(page, 'Listening publish', 'Bridge repair');
    await open(page, voiceOver, `/app/agendas/${agenda.id}/contents`);
    const fix = page.getByRole('button', { name: /^Set the date/ });
    report(await hearControl(page, speech, fix, /Set the date/i, /button/i));
    // WebKit reads the first part of a date field, its month, and leaves out the label.
    report(missing('4.1.2', await speech.during(press(page, fix)), /month/i, /date/i));
    await expect(page.getByLabel('Meeting Date'), 'focus goes to what is missing').toBeFocused();
    await page.getByLabel('Meeting Date').fill(day(20));
    report(missing('4.1.3', await speech.during(press(page, page.getByRole('button', { name: 'Save Details' })), FOR_A_MESSAGE), /Meeting details saved/i));

    await page.getByText(/^Nothing is missing/).waitFor();
    report(missing('4.1.2', await speech.during(press(page, page.getByRole('button', { name: 'Publish Agenda' }))), /Publish the agenda/i, /dialog/i));
    const yes = page.getByRole('dialog').getByRole('button', { name: /^Publish/ });
    report(missing('4.1.3', await speech.during(press(page, yes), FOR_A_MESSAGE), /Agenda published/i));
    await expect(page.getByRole('heading', { name: 'Published', exact: true }), 'focus goes to the result').toBeFocused();
  });

  test('a published agenda: a late item and cancelling the meeting', async ({ page, voiceOver, speech, report }) => {
    await signIn(page);
    const agenda = await newAgenda(page, 'Listening cancel', 'Bridge repair');
    const { categories } = await send(page, 'GET', '/api/agendas/preferences');
    await send(page, 'PATCH', `/api/agendas/${agenda.id}`, { status: categories.find((c) => c.warn_on_leave || /final/i.test(c.name)).name });
    await open(page, voiceOver, `/app/agendas/${agenda.id}`);
    report(missing('4.1.2', await speech.during(press(page, page.getByRole('button', { name: 'Add a Late Item' }))), /Add a Late Item/i, /heading/i));
    await page.getByLabel('Item Title (required)').fill('Emergency repair');
    report(missing('4.1.2', await speech.during(press(page, page.getByRole('button', { name: 'Add Late Item' })), FOR_A_MESSAGE), /dialog/i));
    await speech.during(() => page.keyboard.press('Escape'));

    const more = page.getByRole('button', { name: 'More Actions', exact: true });
    report(await hearControl(page, speech, more, /More Actions/i, /button/i));
    await speech.during(press(page, more));
    report(missing('4.1.2', await speech.during(press(page, page.getByRole('button', { name: 'Cancel Meeting' }))), /Cancel/i, /dialog/i));
    const question = page.getByRole('dialog');
    await question.getByLabel(/Why the meeting is cancelled/).fill('No quorum');
    report(missing('4.1.3', await speech.during(press(page, question.getByRole('button', { name: /^Cancel (the )?Meeting/ })), FOR_A_MESSAGE), /Meeting cancelled/i));
  });
});
