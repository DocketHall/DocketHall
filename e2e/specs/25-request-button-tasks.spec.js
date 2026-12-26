import { API_CSRF_HEADERS } from '../fixtures/auth.js';
import { ensurePermitUse } from '../fixtures/cityRecords.js';
import { accessiblePdf, expect, send, test } from '../fixtures/staffTasks.js';

/** A resident can ask for an accessible version wherever a public page links to a PDF. */

const asking = (page) => page.getByRole('dialog', { name: 'Request an Accessible Version' });

/** Opens the form beside a PDF. The button names the document, so one of many can be told apart. */
async function openForm(page, title) {
  await page.getByRole('button', { name: `Request an accessible version of ${title}`, exact: true }).click();
  await expect(asking(page)).toBeVisible();
}

/** Sends the form, and returns what staff then see of the request. */
async function sendForm(page, staff) {
  await asking(page).getByLabel('Phone').fill('555-0100');
  await asking(page).getByRole('button', { name: 'Submit Request' }).click();
  const receipt = await asking(page).getByText(/^Accessibility request #\d+ received/).innerText();
  await asking(page).getByRole('button', { name: 'Close', exact: true }).click();
  await staff.goto('/app/pdf-accessibility/requests');
  return staff.locator('main .panel').filter({ has: staff.getByRole('button', { name: `Start request ${receipt.match(/#(\d+)/)[1]}`, exact: true }) });
}

test('beside the PDF of a permit, in the list and on the open permit, which asks which paper is meant', async ({ staff, visitor: applicant, tag }) => {
  await ensurePermitUse(staff, `Fence ${tag}`, 'New fence');
  const { types, uses } = await send(staff, 'get', '/api/permits/public/catalog');
  const type = types.find((t) => t.name === `Fence ${tag}`).id;
  await send(applicant, 'post', '/api/register', { first_name: 'Pat', last_name: 'Doe', email: `pat-${tag}@example.com`, password: 'A-long-password-1' });
  const permit = await send(applicant, 'post', '/api/permits', {
    permit_type_id: type, permit_use_id: uses.find((u) => u.permit_type_id === type).id,
    applicant_name: 'Pat Doe', property_address: '4 New St', accepted_terms: true,
  });
  const number = permit.permit_number;

  await applicant.goto('/app/my-permits');
  await openForm(applicant, `Permit ${number}`);
  await applicant.keyboard.press('Escape');

  await applicant.goto(`/app/my-permits/${permit.id}`);
  await openForm(applicant, `permit ${number} PDFs`);
  await asking(applicant).getByLabel(/^Which document/).selectOption({ label: 'Receipt or fee statement' });
  await expect(await sendForm(applicant, staff)).toContainText(`Receipt or fee statement for permit ${number}`);
});

test('beside each public PDF of a complaint, in the log book and on the public page', async ({ staff, visitor, browser, tag }) => {
  const complaint = await send(staff, 'post', '/api/complaints', {
    complainant_name: 'Kim Doe', complainant_email: 'kim@example.com', subject_property_address: '14 Test Street', conduct_description: `Brush ${tag}`,
  });
  await send(staff, 'patch', `/api/complaints/${complaint.id}`, { status: 'investigating' });  // a new one is not public yet
  const attach = async (name, mimeType, buffer, confidential) => {
    const res = await staff.request.post(`/api/complaints/${complaint.id}/documents`, {
      multipart: { file: { name, mimeType, buffer }, doc_category: 'report', is_confidential: String(confidential) }, headers: API_CSRF_HEADERS,
    });
    expect(res.ok(), await res.text()).toBe(true);
  };
  const pdf = await accessiblePdf(browser, `Report ${tag}`, '<h1>Report</h1><p>The brush was removed.</p>');
  await attach(`report-${tag}.pdf`, 'application/pdf', pdf, false);
  await attach(`secret-${tag}.pdf`, 'application/pdf', pdf, true);
  await attach(`note-${tag}.txt`, 'text/plain', Buffer.from('Removed'), false);
  const title = `report-${tag}.pdf (complaint ${complaint.complaint_number})`;

  await staff.goto('/app/complaints-log');
  await staff.getByLabel(/^Search complaint #/).fill(complaint.complaint_number);
  await staff.getByRole('button', { name: new RegExp(complaint.complaint_number) }).first().click();
  await openForm(staff, title);
  await staff.keyboard.press('Escape');

  await visitor.goto('/complaints/log');
  await visitor.getByLabel('Search complaints').fill(complaint.complaint_number);
  await visitor.getByRole('button', { name: new RegExp(complaint.complaint_number) }).first().click();
  await expect(visitor.getByRole('link', { name: new RegExp(`note-${tag}`) })).toBeVisible();
  await expect(visitor.getByRole('button', { name: /^Request an accessible version of/ })).toHaveCount(1);
  await expect(visitor.locator('main')).not.toContainText(`secret-${tag}`);
  await openForm(visitor, title);
  await expect(await sendForm(visitor, staff)).toContainText(title);
});

test('beside the receipt of a public bill', async ({ staff, visitor, tag }) => {
  const ref = `CIT-${tag.toUpperCase()}`;
  await send(staff, 'post', '/api/payments/bills', { reference_number: ref, bill_type: 'citation', payer_name: 'Pat Sample', amount_due: '80.00', description: 'Parking' });
  await visitor.goto(`/pay?ref=${ref}`);
  await visitor.getByLabel('Second detail from your bill').fill('Sample');
  await visitor.getByRole('button', { name: 'Look Up Balance' }).click();
  const row = visitor.getByRole('row').filter({ hasText: ref });
  await expect(row.getByRole('link', { name: /PDF|receipt|bill/i }).first()).toBeVisible();
  // One button under the list serves every bill in it.
  const button = visitor.getByRole('button', { name: /^Request an accessible version of/ });
  const title = (await button.innerText()).replace(/\s+/g, ' ').replace('Request an accessible version of ', '').trim();
  expect(title).toContain(ref);
  await button.click();
  await expect(await sendForm(visitor, staff)).toContainText(title);
});
