import { evidenceFor, test, expect } from '../fixture.js';
import { FOR_A_MESSAGE, hearControl, missing, press } from '../listening.js';
import { signIn } from '../sign-in.js';
import { newAgenda, newHeldAgenda, newPermit, newUser, newWorkOrder } from '../staff-records.js';

// The app's service worker answers requests itself, past the answers these tests make up.
test.use({ serviceWorkers: 'block' });

/** Screens that say what happened in their own way: a line beside the button, a menu that saves at once, or a dialog that closes. */
test.describe('staff messages beside the button', evidenceFor('4.1.3'), () => {
  const open = async (page, voiceOver, address) => {
    await page.goto(address, { waitUntil: 'networkidle' });
    await voiceOver.navigateToWebContent();
  };

  test('permit preferences: saving the portal settings', async ({ page, voiceOver, speech, report }) => {
    await signIn(page);
    await open(page, voiceOver, '/app/preferences-permits/portal');
    await page.getByLabel('General Instructions').fill('Bring two copies of your plans.');
    const save = page.getByRole('button', { name: 'Save Portal Settings' });
    report(missing('4.1.3', await speech.during(press(page, save), FOR_A_MESSAGE), /Portal settings saved/i));
  });

  test('agenda: saving the meeting details', async ({ page, voiceOver, speech, report }) => {
    await signIn(page);
    const agenda = await newAgenda(page, 'Details meeting');
    await open(page, voiceOver, `/app/agendas/${agenda.id}`);
    await speech.during(press(page, page.locator('summary', { hasText: '(change)' })));
    const save = page.getByRole('button', { name: 'Save Details' });
    report(missing('4.1.3', await speech.during(press(page, save), FOR_A_MESSAGE), /No changes to save/i));
    await page.getByLabel('Meeting Time').fill('18:30');
    report(missing('4.1.3', await speech.during(press(page, save), FOR_A_MESSAGE), /Meeting details saved/i));
  });

  test('work orders: a status that saves at once, and a dialog that saves and closes', async ({ page, voiceOver, speech, report }) => {
    await signIn(page);
    const order = await newWorkOrder(page);
    await open(page, voiceOver, '/app/complaints-manage/work_orders');
    const status = page.getByRole('combobox', { name: `Status for work order ${order.work_order_number}` });
    await speech.during(() => status.focus());
    report(missing('4.1.3', await speech.during(() => status.selectOption('assigned'), FOR_A_MESSAGE), /Work order updated/i));

    const edit = page.getByRole('button', { name: `Edit work order ${order.work_order_number}` });
    report(missing('4.1.2', await speech.during(press(page, edit)), /Edit Work Order/i, /dialog/i));
    await page.getByLabel('Assigned Crew').fill('Street crew');
    report(missing('4.1.3', await speech.during(press(page, page.getByRole('button', { name: 'Save Details' })), FOR_A_MESSAGE), /Work order details saved/i));
    await expect(edit, 'focus goes back to the button that opened the dialog').toBeFocused();
  });

  for (const [name, address, button, saved] of [
    ['general preferences', '/app/preferences-general', /^Save/, /General preferences saved/i],
    ['agenda preferences', '/app/preferences-agenda', 'Save Preferences', /Preferences saved/i],
  ]) {
    test(`${name}: saving with nothing changed, and saving`, async ({ page, voiceOver, speech, report }) => {
      await signIn(page);
      await open(page, voiceOver, address);
      const save = page.getByRole('button', { name: button }).first();
      report(missing('4.1.3', await speech.during(press(page, save), FOR_A_MESSAGE), /No changes to save/i));
      // Answer the save here, so that no setting of the throwaway copy changes.
      await page.route(/\/api\/(branding|agendas\/preferences)$/, async (route) => (route.request().method() === 'GET'
        ? route.continue() : route.fulfill({ json: await (await page.request.get(route.request().url())).json() })));
      await page.getByRole('textbox').first().press('End');
      await page.keyboard.type(' x');
      report(missing('4.1.3', await speech.during(press(page, save), FOR_A_MESSAGE), saved));
    });
  }

  test('minutes: saving the attendance, and an item with the button and by itself', async ({ page, voiceOver, speech, report }) => {
    await signIn(page);
    const agenda = await newAgenda(page, 'Minutes meeting', 'Call to order');
    await open(page, voiceOver, `/app/agendas/${agenda.id}/minutes`);
    const attendance = page.getByRole('button', { name: 'Save Attendance & Notes' });
    report(missing('4.1.3', await speech.during(press(page, attendance), FOR_A_MESSAGE), /No changes to save/i));
    const item = page.getByRole('button', { name: 'Save Item Minutes: item 1' });
    report(missing('4.1.3', await speech.during(press(page, item), FOR_A_MESSAGE), /No changes to save/i));
    await page.getByLabel('Minutes / Discussion Notes').fill('Opened at 6:30');
    report(missing('4.1.3', await speech.during(press(page, item), FOR_A_MESSAGE), /Saved/i));
    // Typing stops, and the notes are saved without a press.
    const notes = page.getByLabel('Minutes / Discussion Notes');
    await speech.during(() => notes.focus());
    await page.keyboard.press('End');
    report(missing('4.1.3', await speech.during(() => page.keyboard.type(' by the mayor'), { quiet: 5000 }), /Minutes saved for item 1/i));
  });

  test('agenda item: archiving it to public records', async ({ page, voiceOver, speech, report }) => {
    await signIn(page);
    const agenda = await newHeldAgenda(page, 'Archive meeting', 'Road contract');
    await open(page, voiceOver, `/app/agendas/${agenda.id}`);
    await speech.during(press(page, page.locator('summary', { hasText: 'After the Vote' })));
    const part = page.locator('summary', { hasText: 'Archive to Public Records' });
    await speech.during(press(page, part));
    const archive = page.getByRole('button', { name: 'Archive to Public Records', exact: true });
    report(missing('4.1.3', await speech.during(press(page, archive), FOR_A_MESSAGE), /Archived .*Road contract/i));
  });

  test('users: a type chosen from a menu with its own button', async ({ page, voiceOver, speech, report }) => {
    await signIn(page);
    const email = await newUser(page);
    await open(page, voiceOver, '/app/users');
    const type = page.getByRole('combobox', { name: `User type for ${email}` });
    await speech.during(() => type.focus());
    await type.selectOption('council_member');
    const change = page.getByRole('button', { name: `Change: User type for ${email}` });
    report(missing('4.1.2', await speech.during(press(page, change)), /Change .*Council Member/i, /dialog/i));
    const confirm = page.getByRole('button', { name: 'Change User Type' });
    // No message is shown here: the new type is read as focus returns to the menu.
    report(missing('4.1.2', await speech.during(press(page, confirm), FOR_A_MESSAGE), /Council Member/i));
    await expect(type, 'focus goes back to the menu').toBeFocused();
  });

  test('permit queue: a search that finds nothing', async ({ page, voiceOver, speech, report }) => {
    await signIn(page);
    await newPermit(page);
    await open(page, voiceOver, '/app/permits-review');
    const search = page.getByLabel('Search Permits');
    report(missing('4.1.2', await speech.during(() => search.focus()), /Search Permits/i));
    report(missing('4.1.3', await speech.during(() => page.keyboard.type('zzz'), FOR_A_MESSAGE), /\bNo\b|\b0\b/i));
  });
});

/** Forms that keep a line of their own on screen once saved: what their controls say, a refused save, and a save. */
test.describe('staff forms that say they saved', evidenceFor('4.1.2', '4.1.3'), () => {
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

  test('proposed agenda item: a refused title, submitting and editing', async ({ page, voiceOver, speech, report }) => {
    await signIn(page);
    await open(page, voiceOver, '/app/council');
    report(await heading(page, speech, /Propose Agenda Item/i));

    const title = page.getByLabel('Item Title (required)');
    report(await hearControl(page, speech, title, /Item Title/i, /required/i, /edit text|text field/i));
    report(await hearControl(page, speech, page.getByLabel('Requested Agenda (optional)'), /Requested Agenda/i, /Any upcoming agenda/i, /button|menu/i));
    report(await hearControl(page, speech, page.locator('#cs-drop-zone'), /Attachments/i, /button/i));
    const submit = page.getByRole('button', { name: 'Submit Item' });
    report(await hearControl(page, speech, submit, /Submit Item/i, /button/i));

    // Spaces fail the blank-field check, announce the error and focus the field to fix.
    await title.fill('   ');
    report(missing('4.1.3', await speech.during(press(page, submit), FOR_A_MESSAGE), /Item Title: This is required/i));
    await expect(title, 'focus goes to the field to fix').toBeFocused();

    const name = `Listening proposal ${Date.now()}`;
    await title.fill(name);
    report(missing('4.1.3', await speech.during(press(page, submit), FOR_A_MESSAGE), /Submitted to staff/i));
    await expect(submit, 'focus stays on the button').toBeFocused();

    const edit = page.getByRole('button', { name: `Edit submission ${name}` });
    report(missing('4.1.2', await speech.during(press(page, edit)), /Edit Proposed Agenda Item/i, /heading/i));
    await page.getByLabel('Requested Agenda (optional)').selectOption('other');
    await page.getByLabel('Timing Note (optional)').fill('Next meeting');
    const save = page.getByRole('button', { name: 'Save Changes' });
    report(missing('4.1.3', await speech.during(press(page, save), FOR_A_MESSAGE), /Submission updated/i));
  });

  test('document template: creating one, a refused name and saving it', async ({ page, voiceOver, speech, report }) => {
    await signIn(page);
    await open(page, voiceOver, '/app/preferences-agenda/templates');
    report(await heading(page, speech, /Document Templates/i));

    const part = page.locator('summary', { hasText: 'Create New Document Template' });
    report(await hearControl(page, speech, part, /Create New Document Template/i, /collapsed/i));
    await speech.during(press(page, part));
    const newName = page.getByLabel('Template Name (required)');
    report(await hearControl(page, speech, newName, /Template Name/i, /required/i, /edit text|text field/i));
    report(await hearControl(page, speech, page.locator('#agendaprefspage-kind-2'), /Kind/i, /resolution/i, /button|menu/i));
    // A template of its own, so that the built-in ones stay as they are.
    const name = `Listening template ${Date.now()}`;
    await newName.fill(name);
    await page.locator('#agendaprefspage-template-body-2').fill('BE IT RESOLVED');
    const create = page.getByRole('button', { name: 'Create Template' });
    report(await hearControl(page, speech, create, /Create Template/i, /button/i));
    report(missing('4.1.3', await speech.during(press(page, create), FOR_A_MESSAGE), /Created document template/i));
    await expect(create, 'focus stays on the button').toBeFocused();

    const edit = page.getByRole('button', { name: `Edit ${name}` });
    report(await hearControl(page, speech, edit, /Edit Listening template/i, /button/i));
    report(missing('4.1.2', await speech.during(press(page, edit)), /Edit Listening template/i, /heading/i));
    const field = page.getByLabel('Name (required)', { exact: true });
    report(await hearControl(page, speech, field, /Name/i, /required/i, /edit text|text field/i));
    const save = page.getByRole('button', { name: 'Save Template' });
    report(await hearControl(page, speech, save, /Save Template/i, /button/i));

    await field.fill('   ');
    report(missing('4.1.3', await speech.during(press(page, save), FOR_A_MESSAGE), /Name: This is required/i));
    await expect(field, 'focus goes to the field to fix').toBeFocused();
    await field.fill(name);
    report(missing('4.1.3', await speech.during(press(page, save), FOR_A_MESSAGE), /Saved .*Listening template/i));
    await expect(edit, 'focus goes back to the button that opened the form').toBeFocused();
  });
});
