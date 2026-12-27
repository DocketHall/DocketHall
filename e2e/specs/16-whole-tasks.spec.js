import { test, expect } from '@playwright/test';
import { attachErrorListeners } from '../fixtures/assertions.js';
import { loginAsAdmin } from '../fixtures/auth.js';
import { ensureBlogCategory, ensureForm, ensurePermitUse } from '../fixtures/cityRecords.js';

/**
 * Whole tasks done only by clicking and typing, as a resident and as city staff.
 * What one of them does is always checked on the screen of the other.
 */

const SIGNED_OUT = { allowedConsolePatterns: [/status of 401 \(Unauthorized\)/] };
const tag = () => Math.random().toString(36).slice(2, 8);
const button = (page, name) => page.getByRole('button', { name });
const tab = (page, name) => page.getByRole('tab', { name });

const daysFromNow = (days) => {
  const d = new Date(Date.now() + days * 86_400_000);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
};

const HOUSE_WATCH_FIELDS = [
  { key: 'property_address', label: 'Property Address', type: 'text', required: true },
  { key: 'departure_date', label: 'Departure Date', type: 'date', required: true },
  { key: 'return_date', label: 'Return Date', type: 'date', required: true },
  { key: 'emergency_contact', label: 'Local emergency contact (name & phone)', type: 'text', required: true },
];

test.describe('Whole tasks by clicking', () => {
  let resident;
  let staff;
  let errors;

  test.beforeEach(async ({ browser, baseURL }) => {
    const open = async () => (await browser.newContext({ baseURL })).newPage();
    [resident, staff] = [await open(), await open()];
    await loginAsAdmin(staff);
    errors = [attachErrorListeners(resident, SIGNED_OUT), attachErrorListeners(staff)];
  });

  test.afterEach(async () => {
    errors[0].assertClean('the resident\'s pages');
    errors[1].assertClean('the staff pages');
    await Promise.all([resident.context().close(), staff.context().close()]);
  });

  test('a code complaint becomes a violation notice, and the public log keeps the neighbor out of it', async () => {
    const id = tag();
    await resident.goto('/complaints');
    await button(resident, 'File a Code Complaint').click();
    await resident.getByLabel('Your Name (Private)').fill(`Neighbor ${id}`);
    await resident.getByLabel('Property / Location Involved').fill(`12 Elm St ${id}`);
    await resident.getByLabel(/^Specific Conduct/).fill('Grass is two feet tall');
    await button(resident, /^Submit Complaint/).click();
    const number = (await resident.getByText(/CMP-\d{4}-\d{4}-\w+/).first().textContent()).match(/CMP-[\w-]+/)[0];

    await staff.goto('/app/complaints-manage');
    await button(staff, number).click();
    await staff.getByLabel('Ordinance Section').fill('Sec. 4-2');
    await button(staff, 'Save Case').click();
    await expect(staff.getByText('Complaint updated')).toBeVisible();
    await button(staff, 'Issue Notice of Violation').click();
    await staff.getByLabel(/^Issuing Official/).fill('Officer Lee');
    await staff.getByLabel(/^Date of Violation/).fill('2026-01-05');
    await staff.getByLabel(/^Time of Violation/).fill('14:30');
    await staff.getByLabel(/^Compliance Deadline/).fill(daysFromNow(14));
    await staff.getByLabel(/^Observed Violation/).fill('Grass over 12 inches');
    await staff.getByLabel(/^Required Compliance Action/).fill('Mow the lawn');
    await button(staff, 'Confirm & Issue Notice of Violation').click();
    await expect(staff.getByText('Notice of Violation issued')).toBeVisible();

    await resident.goto('/complaints');
    await button(resident, 'Complaint Log Book').click();
    await button(resident, number).click();
    await expect(resident.getByRole('heading', { name: number })).toBeVisible();
    await expect(resident.locator('main')).toContainText('Notice of Violation');
    await expect(resident.locator('main')).not.toContainText(`Neighbor ${id}`);

    await staff.goto('/app/complaints-log');
    await button(staff, number).click();
    await expect(staff.getByText('Date of Violation: 5 Jan 2026, 14:30')).toBeVisible();
    await expect(staff.locator('main')).not.toContainText(`Neighbor ${id}`);
  });

  test('a resident signs up and applies for a permit, and staff approve it', async () => {
    await ensurePermitUse(staff, 'Conditional Use Permit', 'Home occupation');
    const id = tag();
    await resident.goto('/');
    await button(resident, 'Sign In').first().click();
    await button(resident, /Create an account/).click();
    const dialog = resident.getByRole('dialog');
    await dialog.getByLabel(/^First Name/).fill('Pat');
    await dialog.getByLabel(/^Last Name/).fill('Lee');
    await dialog.getByLabel(/^Email Address/).fill(`pat-${id}@example.com`);
    await dialog.getByLabel(/^Password/).fill('A-long-password-1');
    await button(dialog, 'Create Account').click();
    await expect(dialog).toBeHidden();

    await resident.goto('/app/permits-apply');
    await resident.getByLabel(/^Permit Type/).selectOption({ label: 'Conditional Use Permit' });
    await resident.getByLabel(/^Permit Application \/ Use/).selectOption({ index: 1 });
    await resident.getByLabel(/^Applicant Full Name/).fill(`Pat ${id}`);
    await resident.getByLabel(/^Land Address/).fill(`9 Oak Ave ${id}`);
    await resident.getByRole('checkbox', { name: /^I certify/ }).check();
    await button(resident, 'Check Your Answers').click();
    await expect(resident.getByRole('heading', { name: 'Check Your Answers' })).toBeFocused();
    await expect(resident.getByRole('region', { name: 'Property' })).toContainText(`9 Oak Ave ${id}`);
    await button(resident, 'Submit Permit Application').click();
    await expect(resident).toHaveURL(/my-permits/);
    const row = resident.getByRole('row', { name: new RegExp(id) });
    await expect(row).toContainText('Submitted');
    const number = (await row.textContent()).match(/PRM-\d{4}-\d{4}/)[0];

    await staff.goto('/app/permits-review');
    await staff.getByRole('row', { name: new RegExp(number) }).getByRole('button', { name: number, exact: true }).click();
    await button(staff, 'Approve Application').click();
    await expect(button(staff, 'Issue Permit')).toBeVisible();

    await resident.reload();
    await expect(resident.getByRole('row', { name: new RegExp(number) })).toContainText('Approved');
  });

  test('an agenda is written and finalized, and the public can read it', async () => {
    const title = `Special Meeting ${tag()}`;
    await staff.goto('/app/agendas');
    await tab(staff, /New Agenda/).click();
    await staff.getByLabel(/^Meeting Name/).fill(title);
    await staff.getByLabel(/^Meeting Date/).fill(daysFromNow(10));
    await staff.getByLabel(/^Meeting Time/).fill('18:30');
    await button(staff, 'Create Agenda').click();
    await expect(staff.getByRole('heading', { name: new RegExp(title) }).first()).toBeVisible();

    await resident.goto('/agendas');
    await expect(resident.getByLabel('Search meetings')).toBeVisible();
    await expect(resident.getByText(title)).toHaveCount(0);

    await staff.getByLabel(/^Item Title/).fill('Repair the bridge');
    await button(staff, 'Add Item').click();
    await expect(staff.locator('main')).toContainText('Repair the bridge');
    await staff.getByLabel('Agenda Category').selectOption({ label: 'Finalized Agendas' });
    await staff.getByRole('button', { name: 'Save: Agenda Category' }).click();
    await staff.getByRole('dialog', { name: 'Finalize agenda' }).getByRole('button', { name: 'Finalize' }).click();
    await expect(staff.getByText(/^Posted \/ Finalized:/)).toBeVisible();

    await resident.reload();
    await expect(resident.getByRole('row', { name: new RegExp(title) })).toContainText('18:30');
    const packet = await resident.getByRole('link', { name: new RegExp(`^Full Packet for ${title}`) }).getAttribute('href');
    const file = await resident.request.get(packet);
    expect(file.status()).toBe(200);
    expect((await file.body()).subarray(0, 5).toString()).toBe('%PDF-');
  });

  test('a blog post is published, and residents can read it', async () => {
    const title = `Leaf pickup ${tag()}`;
    await ensureBlogCategory(staff, 'City News');
    await staff.goto('/app/blog-manage');
    await button(staff, 'New Post').click();
    await staff.getByLabel(/^Post Title/).fill(title);
    await staff.getByLabel(/^Lead-In Summary/).fill('Trucks come on Monday');
    await staff.getByLabel(/^Full Post Content/).fill('Rake leaves to the curb by 7 AM.');
    await button(staff, 'Save & Publish Post').click();
    await staff.getByRole('dialog', { name: /^Email \d+ subscribers?\?$/ }).getByRole('button', { name: /^Publish/ }).click();
    await expect(button(staff, `Edit post ${title}`)).toBeVisible();

    await resident.goto('/blog');
    await button(resident, `Read Full Post: ${title}`).click();
    await expect(resident.getByText('Rake leaves to the curb by 7 AM.')).toBeVisible();

    await button(staff, `More actions for post ${title}`).click();
    await staff.getByRole('menuitem', { name: `Unpublish post ${title}`, exact: true }).click();
    await staff.getByRole('dialog', { name: `Unpublish "${title}"?` }).getByRole('button', { name: 'Unpublish', exact: true }).click();
    // The row is drawn again once the post is saved; its menu then offers the opposite action.
    await expect(staff.getByRole('row').filter({ hasText: title }).getByText('Published', { exact: true })).toHaveCount(0);
    await button(staff, `More actions for post ${title}`).click();
    await expect(staff.getByRole('menuitem', { name: `Publish post ${title}`, exact: true })).toBeVisible();
    await staff.keyboard.press('Escape');
    await resident.goto('/blog');
    await expect(resident.getByLabel('Search blog posts')).toBeVisible();
    await expect(resident.getByText(title)).toHaveCount(0);
  });

  test('a resident answers a form, and staff read the answer', async () => {
    await ensureForm(staff, 'Vacation / House Watch Request', HOUSE_WATCH_FIELDS);
    const address = `1 Birch Ln ${tag()}`;
    await resident.goto('/forms');
    await button(resident, /^Open Form: Vacation/).click();
    await resident.getByLabel(/^Property Address/).fill(address);
    await resident.getByLabel(/^Departure Date/).fill(daysFromNow(5));
    await resident.getByLabel(/^Return Date/).fill(daysFromNow(9));
    await resident.getByLabel(/^Local emergency contact/).fill('Sam, 555-0100');
    await button(resident, 'Submit Form').click();
    await expect(resident.locator('main').getByText('Your form has been submitted')).toBeVisible();

    await staff.goto('/app/forms-manage');
    await button(staff, /^Responses for Vacation/).click();
    await expect(staff.getByText(address)).toBeVisible();
  });

  test('a records request is answered, and the requester sees its status', async () => {
    const subject = `Road contracts ${tag()}`;
    await resident.goto('/records');
    await button(resident, /Request Public Record/).click();
    await resident.getByLabel(/^Your Name/).fill('Pat');
    await resident.getByLabel(/^Records Subject/).fill(subject);
    await button(resident, 'Submit Request').click();
    await button(resident, 'Send Request').click();
    const number = (await resident.getByRole('heading', { name: /Your request number is PRR-/ }).textContent()).match(/PRR-[\w-]+/)[0];

    await staff.goto('/app/records-repo/foia');
    await expect(staff.locator('main')).toContainText(subject);
    await button(staff, `Edit FOIA request ${number}`).click();
    await staff.getByLabel('Response Notes').fill('No matching records.');
    await button(staff, 'Save Details').click();
    await expect(staff.getByText('FOIA details saved')).toBeVisible();
    await staff.getByLabel(`Status for FOIA request ${number}`).selectOption('fulfilled');
    await expect(staff.getByText('FOIA request updated')).toBeVisible();

    await resident.getByLabel('Track public records request number').fill(number);
    await button(resident, 'Check Status').click();
    await expect(resident.locator('main')).toContainText(/Fulfilled/i);
  });
});
