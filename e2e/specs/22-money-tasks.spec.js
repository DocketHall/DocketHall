import { daysFromNow, expect, send, test, toast } from '../fixtures/staffTasks.js';

/** Staff bill, charge and pay back money through the screens. */

const billNow = async (page, ref) => (await send(page, 'get', `/api/payments/bills?q=${ref}`)).find((b) => b.reference_number === ref);

test('staff create a bill, charge a late fee, take the payment and refund part of it', async ({ staff, tag }) => {
  const ref = `LIC-${tag.toUpperCase()}`;
  await staff.goto('/app/license-fees');
  await staff.getByRole('tab', { name: /Create|New/ }).click();
  await staff.getByLabel('Reference # (optional)').fill(ref);
  await staff.getByLabel('Payer Name').fill(`Payer ${tag}`);
  await staff.getByLabel('Total Amount Due (required)').fill('$80.00');
  await staff.getByLabel('Due Date').fill(daysFromNow(10));
  await staff.locator('form').getByRole('button', { name: /Create/ }).click();
  await expect.poll(async () => (await billNow(staff, ref))?.amount_due).toBe('$80.00');
  // On the screens no bill can be made overdue. An import, for the city's older bills, may do it.
  const rows = `reference_number,bill_type,payer_name,amount_due,due_date\n${ref},license,Payer ${tag},80.00,${daysFromNow(-10)}\n`;
  await send(staff, 'post', '/api/payments/bills/import-csv', undefined, { file: { name: 'bills.csv', mimeType: 'text/csv', buffer: Buffer.from(rows) } });

  await staff.getByRole('tab', { name: /Tools|Late/ }).click();
  await staff.getByLabel('Bill Type (required)').selectOption({ label: 'License Renewal' });
  await staff.getByLabel(/^Overdue Late Fee/).fill('12.50');
  await staff.getByRole('button', { name: 'Apply Late Fees to Overdue Bills' }).click();
  await staff.getByRole('dialog', { name: /^Apply .* late fees now\?$/ }).getByRole('button', { name: 'Apply late fees' }).click();
  await expect.poll(async () => (await billNow(staff, ref)).amount_due).toBe('$92.50');

  await staff.getByRole('tab', { name: /Bills|Ledger/ }).click();
  await staff.getByLabel('Search bills and citations').fill(ref);
  const row = staff.getByRole('row').filter({ hasText: ref });
  await expect(row).toContainText('$92.50');
  await row.getByRole('button', { name: `Record Payment for bill ${ref}` }).click();
  await staff.getByRole('dialog').getByRole('button', { name: 'Record Payment', exact: true }).click();
  await expect(row.getByText('Paid', { exact: true })).toBeVisible();

  await row.getByRole('button', { name: `More actions for bill ${ref}` }).click();
  await staff.getByRole('menuitem', { name: 'Refund' }).click();
  const dialog = staff.getByRole('dialog', { name: `Record Refund — ${ref}` });
  await dialog.getByLabel('Refund Amount (required)').fill('12.50');
  await dialog.getByLabel('Refund Reason (optional)').fill('Late fee forgiven');
  await dialog.getByRole('button', { name: /Refund/ }).click();
  await staff.getByRole('dialog', { name: /^Record a refund of \$12\.50 on / }).getByRole('button', { name: /refund/i }).click();
  await expect(dialog).toBeHidden();
  const bill = await billNow(staff, ref);
  const entries = await send(staff, 'get', `/api/payments/bills/${bill.id}/transactions`);
  expect(entries.map((e) => [e.kind, Math.abs(e.amount_cents)]).sort()).toEqual([['payment', 9250], ['refund', 1250]]);
});

test('an account without a parcel ID is left off the tax roll until staff enter one', async ({ staff, tag }) => {
  const number = `UT-${tag.toUpperCase()}`;
  await send(staff, 'post', '/api/utilities/accounts', {
    account_number: number, customer_name: `Owner ${tag}`, service_address: '5 Well St', previous_balance: 70,
  });
  await staff.goto('/app/utilities-manage/delinquency');
  const leftOut = staff.getByRole('table', { name: 'Accounts without a parcel ID' });
  const roll = staff.getByRole('table', { name: 'Delinquent utility accounts' });
  await expect(leftOut).toContainText(number);
  await expect(staff.getByRole('row').filter({ hasText: number })).toHaveCount(1);

  await staff.getByLabel(`Parcel ID for ${number}`).fill(`PAR-${tag}`);
  await leftOut.getByRole('row').filter({ hasText: number }).getByRole('button').click();
  await expect(toast(staff, `${number} now has parcel ID PAR-${tag}`)).toBeVisible();
  await expect(roll).toContainText(number);
  await expect(staff.getByLabel(`Parcel ID for ${number}`)).toHaveCount(0);
});
