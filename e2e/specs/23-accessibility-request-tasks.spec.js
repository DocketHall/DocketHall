import { expect, test } from '../fixtures/staffTasks.js';

/** A resident asks for an accessible version, and staff answer, with the keyboard alone. */

/** Presses Tab until the control has focus, so a control that the keyboard cannot reach fails the test. */
async function tabTo(page, control) {
  await expect(control).toBeVisible();
  for (let presses = 0; presses < 100; presses++) {
    if (await control.evaluate((el) => el === document.activeElement)) return;
    await page.keyboard.press('Tab');
  }
  await expect(control, 'Tab never reached it').toBeFocused();
}

// Sent once with no way to reply.
test.use({ refusedOnce: /\/api\/pdf\/public\/remediation-requests$/ });

test('a resident asks for an accessible version and staff answer, by keyboard alone', async ({ staff, visitor, tag }) => {
  const title = `Budget ${tag}`;
  await visitor.goto(`/pages/accessibility-statement?${new URLSearchParams({ document: title, document_url: '/code' })}`);
  const opener = visitor.getByRole('button', { name: `Request an accessible version of ${title}` });
  await tabTo(visitor, opener);
  await visitor.keyboard.press('Enter');

  const dialog = visitor.getByRole('dialog', { name: 'Request an Accessible Version' });
  await expect(dialog.locator(':focus')).toHaveCount(1);
  await visitor.keyboard.press('Escape');
  await expect(dialog).toHaveCount(0);
  await expect(opener).toBeFocused();
  await visitor.keyboard.press('Enter');

  // Sent with no way to reply: the message is an alert, and focus moves to the first field it blames.
  const submit = dialog.getByRole('button', { name: 'Submit Request' });
  await tabTo(visitor, submit);
  await visitor.keyboard.press('Enter');
  await expect(dialog.getByRole('alert')).toContainText('Enter an email address or a phone number');
  const email = dialog.getByRole('textbox', { name: 'Email' });
  await expect(email).toBeFocused();
  await expect(email).toHaveAttribute('aria-invalid', 'true');

  const phone = dialog.getByRole('textbox', { name: 'Phone' });
  await tabTo(visitor, phone);
  await expect(phone).toHaveAccessibleDescription(/Enter an email address or a phone number/);
  await visitor.keyboard.type('555-0100');
  await tabTo(visitor, submit);
  await visitor.keyboard.press('Enter');

  const confirmation = dialog.getByText(/^Accessibility request #\d+ received\. We aim to answer by/);
  await expect(confirmation).toBeFocused();
  const number = (await confirmation.innerText()).match(/#(\d+)/)[1];
  await tabTo(visitor, dialog.getByRole('button', { name: 'Close', exact: true }));
  await visitor.keyboard.press('Enter');
  await expect(dialog).toHaveCount(0);
  await expect(opener).toBeFocused();

  await staff.goto('/app/pdf-accessibility/requests');
  await tabTo(staff, staff.getByRole('button', { name: `Start request ${number}`, exact: true }));
  await staff.keyboard.press('Enter');
  const result = staff.getByRole('status').filter({ hasText: `Request #${number} is now` });
  await expect(result).toHaveText(`Request #${number} is now: In Progress.`);

  // There is no web version of this document, so the note has to say where to get the copy.
  await tabTo(staff, staff.getByRole('textbox', { name: `Resolution note for request ${number}` }));
  await staff.keyboard.type('Pick up a large-print copy at City Hall.');
  await tabTo(staff, staff.getByRole('button', { name: `Mark Fulfilled request ${number}`, exact: true }));
  await staff.keyboard.press('Enter');
  const confirm = staff.getByRole('dialog', { name: 'Mark this request fulfilled?' });
  await tabTo(staff, confirm.getByRole('button', { name: 'Mark fulfilled' }));
  await staff.keyboard.press('Enter');
  await expect(result).toHaveText(`Request #${number} is now: Fulfilled. No email was sent.`);
  await expect(staff.getByRole('heading', { name: 'Requests for Accessible Versions' })).toBeFocused();
});
