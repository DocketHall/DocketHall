import { assertA11yClean, attachErrorListeners } from '../fixtures/assertions.js';
import { API_CSRF_HEADERS, loginAsAdmin } from '../fixtures/auth.js';
import { accessiblePdf, expect, send, test } from '../fixtures/staffTasks.js';

const CHART = '<svg role="img" aria-label="Bar chart of visits" width="200" height="100"><rect width="60" height="90" fill="navy"/></svg>';

test('a web version is published only after a real edit, with each part that did not convert handled', async ({ page: staff, visitor, browser, tag }) => {
  test.setTimeout(90_000);  // the screen first checks every stored file, and other tests add files
  await loginAsAdmin(staff);
  // The screen asks for a web version that is not there yet, and the preview's frame runs no scripts, not even the test's.
  const errors = attachErrorListeners(staff, { allowedConsolePatterns: [/status of 404/, /Blocked script execution in 'about:srcdoc'/] });
  const title = `Library visits ${tag}`;
  const pdf = await accessiblePdf(browser, title, `<h1>${title}</h1><h2>Totals</h2><p>The library had 900 visits in May.</p>${CHART}`);
  const record = await send(staff, 'post', '/api/records', { title, is_public: true });
  const added = await staff.request.post(`/api/records/${record.id}/files`, {
    headers: API_CSRF_HEADERS, multipart: { file: { name: `visits-${tag}.pdf`, mimeType: 'application/pdf', buffer: pdf } },
  });
  expect(added.ok(), await added.text()).toBe(true);

  await staff.goto('/app/pdf-accessibility');
  await staff.getByRole('button', { name: new RegExp(`^Web version: .*${tag}`) }).click();
  const dialog = staff.getByRole('dialog');
  const chart = 'Page 1: a chart or drawing was not copied. Check that its description says what it shows.';
  await expect(dialog.getByText(chart)).toBeVisible();

  // Saved as it came: there is nothing to approve it with, and the server refuses too.
  await dialog.getByRole('button', { name: 'Save as Draft' }).click();
  await expect(dialog.getByText('Nobody has edited this automatic conversion, so it cannot be approved.')).toBeVisible();
  await expect(dialog.getByRole('button', { name: 'Approve & Publish' })).toHaveCount(0);
  const { id } = (await added.json()).files[0];
  const refused = await staff.request.post(`/api/pdf/companions/record/${id}/approve`, {
    headers: API_CSRF_HEADERS,
    data: { numbers_dates_checked: true, headings_tables_order_checked: true, alt_text_checked: true, publication: 'web_only', resolved_gaps: ['drawings-1'] },
  });
  expect(refused.status()).toBe(400);
  expect((await refused.json()).detail).toContain('reads the same as what the automatic conversion produced');
  expect((await visitor.request.get(`/api/pdf/public/companions/record/${id}?format=html`)).status()).toBe(404);

  // The chart's numbers are added by hand.
  await dialog.getByRole('button', { name: 'Edit', exact: true }).click();
  const html = dialog.getByLabel('Web page content (HTML)');
  const made = await html.inputValue();
  expect(made).toContain('<h2>');
  await html.fill(made.replace(/<figure>.*?<\/figure>/s, '<p>The chart shows 900 visits in May and 600 in April.</p>'));
  await dialog.getByRole('button', { name: 'Replace Saved Version' }).click();
  await expect(html, 'the save is finished, which clears the boxes').toHaveCount(0);

  const approve = dialog.getByRole('button', { name: 'Approve & Publish' });
  for (const name of [/^Numbers, dates/, /^Headings, lists/, /^Meaningful images/]) await dialog.getByRole('checkbox', { name }).check();
  await dialog.getByRole('radio', { name: /^Publish as a web page and retire the PDF/ }).check();
  await expect(approve).toHaveAttribute('aria-disabled', 'true');
  await dialog.getByRole('checkbox', { name: chart }).check();
  await approve.click();
  await staff.getByRole('button', { name: 'Publish and retire the PDF', exact: true }).click();
  await expect(dialog.getByText('This is the published web version.')).toBeVisible();

  errors.assertClean('the staff pages');

  await visitor.goto(`/api/pdf/public/companions/record/${id}?format=html`);
  await expect(visitor.getByRole('heading', { level: 1, name: title })).toBeVisible();
  await expect(visitor.getByText('The chart shows 900 visits in May and 600 in April.')).toBeVisible();
  await assertA11yClean(visitor, 'a published web version');
});
