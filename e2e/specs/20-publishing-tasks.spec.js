import { accessiblePdf, download, expect, send, test, toast } from '../fixtures/staffTasks.js';

/** Staff publish something through the screens, and the public reads it. */

test('staff write a section of the city code, and the public reads the new text', async ({ staff, visitor, tag }) => {
  const chapter = await send(staff, 'post', '/api/codification/chapters', { code_prefix: `E${tag}`, title: `Animals ${tag}`, is_published: true });
  await send(staff, 'post', '/api/codification/sections', {
    chapter_id: chapter.id, section_number: `${tag}.10`, title: `Dogs ${tag}`, body: 'Dogs must be on a leash.', is_published: true,
  });

  await staff.goto('/app/codification-admin');
  await staff.getByLabel('Search City Code').fill(tag);
  await staff.getByRole('button', { name: `Edit / Codify section ${tag}.10` }).click();
  await staff.getByLabel('Codified Text').fill('Dogs must be on a leash no longer than six feet.');
  await staff.getByRole('button', { name: 'Save Section' }).click();
  await expect(toast(staff, `Saved Section ${tag}.10`)).toBeVisible();

  await visitor.goto('/code');
  await visitor.getByRole('button', { name: new RegExp(`Dogs ${tag}`) }).first().click();
  await expect(visitor.getByText('no longer than six feet')).toBeVisible();
});

test('staff import a PDF into the city code, and the public reads its text', async ({ staff, visitor, browser, tag }) => {
  const number = String(Math.floor(Math.random() * 90_000) + 10_000);
  const chapter = await send(staff, 'post', '/api/codification/chapters', { code_prefix: `I${tag}`, title: `Lots ${tag}`, is_published: true });
  const pdf = await accessiblePdf(browser, `Lots ${tag}`,
    `<h1>Section ${number}. Lots ${tag}</h1><p>Every lot must be at least fifty feet wide.</p>`);

  await staff.goto('/app/codification-admin');
  await staff.getByRole('tab', { name: /Import/ }).click();
  await staff.locator('#codification-bulk-files').setInputFiles({ name: `${number} Lots.pdf`, mimeType: 'application/pdf', buffer: pdf });
  await staff.getByLabel('Target Chapter').selectOption({ value: String(chapter.id) });
  await staff.getByLabel('Publish immediately').check();
  await staff.getByRole('button', { name: 'Bulk Import & Codify Now' }).click();
  await staff.getByRole('dialog', { name: 'Publish the sections you import?' }).getByRole('button', { name: 'Import and Publish' }).click();
  await expect(toast(staff, /^Imported 1 PDF/)).toBeVisible({ timeout: 20_000 });

  await visitor.goto('/code');
  await visitor.getByRole('button', { name: new RegExp(`Lots ${tag}`) }).first().click();
  await expect(visitor.getByText('at least fifty feet wide').first()).toBeVisible();
});

test('staff publish a record with its file, and the public opens the file', async ({ staff, visitor, browser, tag }) => {
  const title = `Road contract ${tag}`;
  const pdf = await accessiblePdf(browser, title, `<h1>${title}</h1><p>The road is paved by June.</p>`);

  await staff.goto('/app/records-repo');
  await staff.getByRole('tab', { name: '+ Add Record' }).click();
  await staff.getByLabel(/^Title/).fill(title);
  await staff.getByLabel('Publish to public repository endpoint').check();
  await staff.getByRole('button', { name: 'Save Record' }).click();
  await staff.getByRole('dialog', { name: `Publish the record "${title}"?` }).getByRole('button', { name: /^Publish/ }).click(); // the file is added next
  await expect(toast(staff, 'Record created')).toBeVisible();
  await staff.getByLabel('Upload record files').setInputFiles({ name: `contract-${tag}.pdf`, mimeType: 'application/pdf', buffer: pdf });
  await expect(staff.getByRole('button', { name: `Remove file contract-${tag}.pdf` })).toBeVisible();

  await visitor.goto('/records');
  const card = visitor.getByRole('region', { name: 'Public contracts, resolutions, and records' });
  await expect(card).toContainText(title);
  expect(await download(visitor, card.getByRole('link', { name: new RegExp(`contract-${tag}`) }).first())).toEqual(pdf);
});

test('staff write a notice, and the public sees it only while it is published', async ({ staff, visitor, tag }) => {
  const title = `Street sweeping ${tag}`;
  await staff.goto('/app/notices-manage');
  await staff.getByRole('button', { name: '+ Create Post' }).click();
  await staff.getByLabel(/^Title/).fill(title);
  await staff.getByLabel(/^Short Summary/).fill(`Move your car on Tuesday ${tag}`);
  await staff.getByLabel('Full Details').fill('The sweeper starts at 7 AM.');
  await staff.getByLabel('Published on Public Portal').uncheck();
  await staff.getByRole('button', { name: 'Publish Post' }).click();
  await staff.getByLabel('Search posts').fill(title);
  await expect(staff.getByRole('row').filter({ hasText: title })).toContainText('Draft');

  await visitor.goto('/notices', { waitUntil: 'networkidle' });
  await expect(visitor.getByRole('heading', { level: 1 })).toBeVisible();
  await expect(visitor.getByText(title)).toHaveCount(0);

  await staff.getByRole('button', { name: `More actions for notice ${title}` }).click();
  await staff.getByRole('menuitem', { name: `Publish notice ${title}`, exact: true }).click();
  await staff.getByRole('dialog', { name: `Publish "${title}"?` }).getByRole('button', { name: /^Publish/ }).click();
  await expect(staff.getByRole('row').filter({ hasText: title })).toContainText('Published');
  await visitor.reload();
  await expect(visitor.getByText(title)).toBeVisible();
  await expect(visitor.getByText(`Move your car on Tuesday ${tag}`)).toBeVisible();
});

test('staff enter the office address and phone, and the city keeps them', async ({ staff, tag }) => {
  await staff.goto('/app/preferences-general');
  // At once, as a quick clerk would: the page must keep what is typed while it still asks for the saved settings.
  await staff.getByLabel('Office Address').fill(`1 Main St ${tag}`);
  await staff.getByLabel('Office Phone').fill('555-010-0199');
  const saved = staff.waitForResponse((res) => res.request().method() === 'PUT' && res.url().endsWith('/api/branding'));
  await staff.getByRole('button', { name: 'Save General Preferences' }).click();
  expect((await saved).status()).toBe(200);
  await staff.reload();
  await expect(staff.getByLabel('Office Address')).toHaveValue(`1 Main St ${tag}`);
  await expect(staff.getByLabel('Office Phone')).toHaveValue('555-010-0199');
});
