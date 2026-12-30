import { test, expect } from '@playwright/test';
import { attachErrorListeners } from '../fixtures/assertions.js';
import { loginAsAdmin, API_CSRF_HEADERS } from '../fixtures/auth.js';
import { ensurePermitUse } from '../fixtures/cityRecords.js';

/**
 * Money and records paths, through the screens. The city takes no online payments here, so staff
 * record what was paid at City Hall. Publishing an agenda is in 16-whole-tasks.spec.js.
 */

const tag = () => Math.random().toString(36).slice(2, 8);

async function get(page, path) {
  const res = await page.request.get(path);
  expect(res.status(), `GET ${path}`).toBe(200);
  return res.json();
}

async function post(page, path, data) {
  const res = await page.request.post(path, { data, headers: API_CSRF_HEADERS });
  expect(res.status(), `POST ${path}`).toBe(201);
  return res.json();
}

// Reservations is off on a new install, so the program test turns it on and back off.
async function setReservations(page, enabled) {
  const res = await page.request.patch('/api/modules/admin/reservations', {
    data: { enabled, features: { programs: enabled } },
    headers: API_CSRF_HEADERS,
  });
  expect(res.status(), 'PATCH the reservations module').toBe(200);
}

test.describe('Money and records', () => {
  test('staff add a fee to a permit and record its payment', async ({ page }) => {
    await loginAsAdmin(page);
    const errors = attachErrorListeners(page);
    await ensurePermitUse(page, 'E2E Fee Permit', 'Fee check');
    const catalog = await get(page, '/api/permits/public/catalog');
    const type = catalog.types.find((t) => t.name === 'E2E Fee Permit');
    const use = catalog.uses.find((u) => u.permit_type_id === type.id);
    const permit = await post(page, '/api/permits', {
      permit_type_id: type.id,
      permit_use_id: use.id,
      applicant_name: `Payer ${tag()}`,
      property_address: '4 Fee St',
      accepted_terms: true,
    });
    const balance = async () => (await get(page, `/api/permits/${permit.id}`)).fee_summary.balance_due_cents;

    await page.goto('/app/permits-review');
    await page.getByLabel('Search Permits').fill(permit.permit_number);
    await page.getByRole('row', { name: new RegExp(permit.permit_number) })
      .getByRole('button', { name: permit.permit_number, exact: true }).click();
    await page.getByRole('tab', { name: /^Fees & Escrow/ }).click();

    await page.getByLabel('Description (required)').fill('Application fee');
    await page.getByLabel('Amount ($) (required)').fill('50');
    await page.getByRole('button', { name: '+ Add Fee / Entry' }).click();
    await expect(page.getByRole('table', { name: 'Permit fees' })).toContainText('Application fee');
    expect(await balance()).toBe(5000);

    await page.getByLabel('Entry Type').selectOption({ label: 'Payment Received' });
    await page.getByLabel('Description (required)').fill('Paid at City Hall');
    await page.getByLabel('Amount ($) (required)').fill('50');
    await page.getByLabel('Payment Method').selectOption({ label: 'Check' });
    await page.getByRole('button', { name: '+ Add Fee / Entry' }).click();
    await expect(page.getByRole('table', { name: 'Permit fees' })).toContainText('Paid at City Hall');
    expect(await balance()).toBe(0);
    errors.assertClean('the permit fee ledger');
  });

  test('staff record the payment of a bill', async ({ page }) => {
    await loginAsAdmin(page);
    const errors = attachErrorListeners(page);
    const bill = await post(page, '/api/payments/bills', {
      bill_type: 'license', payer_name: `Payer ${tag()}`, description: 'Dog license', amount_due: '$75.00',
    });
    const ref = bill.reference_number;

    await page.goto('/app/license-fees');
    await page.getByLabel('Search bills and citations').fill(ref);
    await page.getByRole('button', { name: `Record Payment for bill ${ref}` }).click();
    const dialog = page.getByRole('dialog', { name: new RegExp(`^Record Payment . ${ref}`) });
    await expect(dialog.getByLabel('Payment Amount (required)')).toHaveValue('75.00');
    await dialog.getByRole('button', { name: 'Record Payment', exact: true }).click();
    await expect(dialog).toBeHidden();

    const row = page.getByRole('row', { name: new RegExp(ref) });
    await expect(row.getByText('Paid', { exact: true })).toBeVisible();
    await expect(row.getByRole('button', { name: `Record Payment for bill ${ref}` })).toHaveCount(0);
    errors.assertClean('/app/license-fees');
  });

  test('a resident registers for a program, and staff have the registration', async ({ page, browser, baseURL }) => {
    await loginAsAdmin(page);
    await setReservations(page, true);
    const id = tag();
    const nextMonth = new Date(Date.now() + 30 * 86_400_000).toISOString().slice(0, 10);
    const program = await post(page, '/api/calendar/programs', {
      title: `Art Class ${id}`, start_date: nextMonth, capacity: 5, fee_amount: '$0.00',
    });

    const context = await browser.newContext({ baseURL });
    const resident = await context.newPage();
    const errors = attachErrorListeners(resident, { allowedConsolePatterns: [/status of 401 \(Unauthorized\)/] });
    await resident.goto(`/reserve/program-${program.id}`);
    await resident.getByLabel(/^Participant Name/).fill(`Kid ${id}`);
    await resident.getByLabel('Contact Email').fill(`parent-${id}@example.com`);
    await resident.getByRole('button', { name: 'Complete Registration' }).click();
    const sent = resident.locator('.form-success').filter({ hasText: `Kid ${id}` });
    await expect(sent).toContainText(/REG-\d{4}-/);
    await expect(sent.getByRole('heading')).toBeFocused();
    errors.assertClean('the program page');
    await context.close();

    const registrations = await get(page, `/api/calendar/programs/${program.id}/registrations`);
    expect(JSON.stringify(registrations)).toContain(`Kid ${id}`);
    await setReservations(page, false);
  });

  // Last in the last file: restoring signs everyone out.
  test('a downloaded backup restores the city to how it was', async ({ page }, testInfo) => {
    test.setTimeout(120_000);
    // A new sign-in, because download and restore ask for a recently confirmed password.
    const signIn = async () => {
      const res = await page.request.post('/api/login', {
        headers: API_CSRF_HEADERS,
        data: {
          username: process.env.DOCKETHALL_ADMIN_USER || 'admin',
          password: process.env.DOCKETHALL_ADMIN_PASS || 'admin',
        },
      });
      expect(res.status(), 'Admin /api/login should succeed').toBe(200);
    };
    const newBill = (payer) => post(page, '/api/payments/bills', { bill_type: 'misc', payer_name: payer, amount_due: '$1.00' });
    const id = tag();

    await page.goto('/');
    await signIn();
    const before = await newBill(`Before ${id}`);

    await page.goto('/app/preferences-backup');
    const downloading = page.waitForEvent('download');
    await page.getByRole('button', { name: 'Download Full Archive (.zip)' }).click();
    const archive = testInfo.outputPath('city.zip');
    await (await downloading).saveAs(archive);
    const after = await newBill(`After ${id}`);

    await page.getByLabel(/^Restore from Archive/).setInputFiles(archive);
    await page.getByRole('button', { name: 'Restore Archive' }).click();
    // The first answer is the question.
    const restored = page.waitForResponse((res) => res.url().endsWith('/api/backup/import') && res.status() !== 409, { timeout: 90_000 });
    await page.getByRole('dialog', { name: 'Replace everything with this archive?' })
      .getByRole('button', { name: 'Replace Everything' }).click();
    expect((await restored).status()).toBe(200);

    await signIn();
    const references = (await get(page, '/api/payments/bills?limit=500')).map((b) => b.reference_number);
    expect(references).toContain(before.reference_number);
    expect(references).not.toContain(after.reference_number);
  });
});
