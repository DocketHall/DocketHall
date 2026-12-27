import { daysFromNow, download, expect, send, test, toast } from '../fixtures/staffTasks.js';
import { ensurePermitUse } from '../fixtures/cityRecords.js';

/** Staff work on what somebody sent them. */

test('staff work a complaint case, issue a violation notice and print it', async ({ staff, tag }) => {
  const filed = await send(staff, 'post', '/api/complaints', {
    subject_property_address: `12 Elm St ${tag}`, conduct_description: 'Grass is two feet tall', complainant_name: `Neighbor ${tag}`,
  });
  const number = filed.complaint_number;
  const pdfLink = staff.getByRole('link', { name: /^NOV \/ Citation PDF/ });

  await staff.goto('/app/complaints-manage');
  await staff.getByRole('button', { name: number }).click();
  await staff.getByLabel('Assigned Staff').fill('Officer Lee');
  await staff.getByLabel('Ordinance Section').fill('Sec. 4-2');
  await staff.locator('select[data-field=status]').selectOption({ label: 'Investigating' });
  const saved = staff.waitForResponse((res) => res.request().method() === 'PATCH' && res.url().endsWith(`/api/complaints/${filed.id}`));
  await staff.getByRole('button', { name: 'Save Case' }).click();
  expect((await (await saved).json()).status).toBe('investigating');
  await expect(pdfLink).toHaveCount(0);

  await staff.getByRole('button', { name: 'Issue Notice of Violation' }).click();
  await staff.getByLabel(/^Issuing Official/).fill('Officer Lee');
  await staff.getByLabel(/^Date of Violation/).fill(daysFromNow(-1));
  await staff.getByLabel(/^Compliance Deadline/).fill(daysFromNow(14));
  await staff.getByLabel(/^Observed Violation/).fill('Grass over 12 inches');
  await staff.getByLabel(/^Required Compliance Action/).fill('Mow the lawn');
  await staff.getByRole('button', { name: 'Issue This Notice' }).click();
  await staff.getByRole('dialog').getByRole('button', { name: 'Issue Notice' }).click();
  await expect(toast(staff, 'Notice of Violation issued')).toBeVisible();
  expect((await download(staff, pdfLink)).subarray(0, 5).toString()).toBe('%PDF-');

  const stored = await send(staff, 'get', `/api/complaints/${filed.id}`);
  expect([stored.assigned_to, stored.status, stored.nov_observed_violation]).toEqual(['Officer Lee', 'notice_of_violation', 'Grass over 12 inches']);
});

test('staff answer a records request with notes and a file, and the requester gets both', async ({ staff, visitor, tag }) => {
  const made = await send(visitor, 'post', '/api/records/requests/public', { subject: `Well tests ${tag}`, requester_name: 'Pat' });
  const number = made.request_number;

  await staff.goto('/app/records-repo/foia');
  const row = staff.getByRole('row').filter({ hasText: number });
  await row.getByRole('button', { name: `Edit FOIA request ${number}` }).click();
  await staff.getByLabel('Response Notes').fill('Two pages were found.');
  await staff.getByRole('button', { name: 'Save Details' }).click();
  await expect(toast(staff, 'FOIA details saved')).toBeVisible();
  await row.locator('input[type=file]').setInputFiles({ name: `wells-${tag}.txt`, mimeType: 'text/plain', buffer: Buffer.from('Safe to drink') });
  await expect(toast(staff, 'Fulfillment packet uploaded')).toBeVisible();
  await staff.getByLabel(`Status for FOIA request ${number}`).selectOption('fulfilled');
  await expect(toast(staff, 'FOIA request updated')).toBeVisible();

  await visitor.goto('/records');
  await visitor.getByRole('button', { name: /Request Public Record/ }).click();
  await visitor.getByLabel('Track public records request number').fill(number);
  await visitor.getByRole('button', { name: 'Check Status' }).click();
  await expect(visitor.locator('main')).toContainText('Two pages were found.');
  expect((await download(visitor, visitor.getByRole('link', { name: new RegExp(`wells-${tag}`) }))).toString()).toBe('Safe to drink');
});

test('a council member removes a wrong file, and staff open the other one and decline with a reason', async ({ staff, visitor: member, tag }) => {
  const account = await send(member, 'post', '/api/register', {
    first_name: 'Sam', last_name: 'Seat', email: `member-${tag}@example.com`, password: 'A-long-password-1',
  });
  const users = await send(staff, 'get', '/api/users');
  const id = account.id ?? users.find((u) => u.email === `member-${tag}@example.com`).id;
  await send(staff, 'patch', `/api/users/${id}`, { role: 'council_member' });
  const title = `Dog park ${tag}`;
  const file = (name, text) => ({ name, mimeType: 'text/plain', buffer: Buffer.from(text) });

  await member.goto('/app/council');
  await member.getByLabel('Item Title (required)').fill(title);
  await member.locator('#cs-files').setInputFiles([file('plan.txt', 'A fence and a gate'), file('wrong.txt', 'My shopping list')]);
  await member.getByRole('button', { name: 'Submit Item' }).click();
  await expect(toast(member, 'Submitted to staff')).toBeVisible();
  await member.getByRole('button', { name: `Remove wrong.txt from ${title}` }).click();
  await member.getByRole('dialog', { name: 'Delete the file wrong.txt?' }).getByRole('button', { name: 'Delete' }).click();
  await expect(toast(member, 'Removed "wrong.txt"')).toBeVisible();

  await staff.goto('/app/agendas/queue');
  const row = staff.getByRole('row').filter({ hasText: title });
  await expect(row).not.toContainText('wrong.txt');
  expect((await download(staff, row.getByRole('link', { name: /plan\.txt/ }))).toString()).toBe('A fence and a gate');
  await row.getByRole('button', { name: /^Decline/ }).click();
  const dialog = staff.getByRole('dialog', { name: `Decline the proposal "${title}"?` });
  await dialog.getByLabel(/^Reason/).fill('The budget is closed.');
  await dialog.getByRole('button', { name: 'Decline' }).click();
  await expect(toast(staff, `Declined "${title}"`)).toBeVisible();

  await member.reload();
  await expect(member.getByRole('row').filter({ hasText: title })).toContainText('The budget is closed.');
});

test('staff issue a certificate of occupancy before the inspections passed only with a reason', async ({ staff, tag }) => {
  await ensurePermitUse(staff, `Building ${tag}`, 'House');
  const catalog = await send(staff, 'get', '/api/permits/public/catalog');
  const type = catalog.types.find((t) => t.name === `Building ${tag}`);
  const permit = await send(staff, 'post', '/api/permits', {
    permit_type_id: type.id, permit_use_id: catalog.uses.find((u) => u.permit_type_id === type.id).id,
    applicant_name: `Builder ${tag}`, property_address: '4 New St', accepted_terms: true,
  });
  await send(staff, 'patch', `/api/permits/${permit.id}`, { status: 'approved' });
  await send(staff, 'patch', `/api/permits/${permit.id}`, { status: 'issued' });

  await staff.goto('/app/permits-review');
  await staff.getByLabel('Search Permits').fill(permit.permit_number);
  await staff.getByRole('button', { name: 'Search All Permits' }).click();
  await staff.getByRole('button', { name: permit.permit_number, exact: true }).click();
  await staff.getByRole('button', { name: 'More permit actions' }).click();
  await staff.getByRole('menuitem', { name: 'Certificate of Completion PDF' }).click();
  const dialog = staff.getByRole('dialog', { name: `Issue the certificate for permit ${permit.permit_number} anyway?` });
  const reason = dialog.getByLabel('Reason for issuing it');
  const issue = dialog.getByRole('button', { name: 'Issue Certificate' });
  await reason.fill('Fine');
  await issue.click();
  expect(await reason.evaluate((box) => box.validationMessage)).toBe('Write at least 8 characters.');
  const certificate = `/api/permits/${permit.id}/certificate-of-occupancy`;
  expect((await staff.request.get(certificate)).status()).not.toBe(200);

  const opened = staff.waitForEvent('popup');
  await reason.fill('The county inspected it.');
  await issue.click();
  await opened;
  const file = await staff.request.get(certificate);
  expect((await file.body()).subarray(0, 5).toString()).toBe('%PDF-');
  const log = await send(staff, 'get', `/api/audit?q=${permit.permit_number}`);
  expect(JSON.stringify(log)).toContain('The county inspected it.');
});
