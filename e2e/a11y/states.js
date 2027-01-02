/**
 * Every page and state the WCAG checks open. `18-wcag-checks.spec.js` fails when the site's own menus
 * lead to a page that is not here. `open` brings up a tab or dialog after the page has loaded. `shows` is text that must be there.
 */
const pages = (as, addresses) => addresses.map((url) => ({ id: url, url, as }));
/** Pages of one record. `{permit}` stands for the number of the sample permit: see samples.js. */
const records = (as, addresses) => addresses.map((url) => ({ id: as === 'staff' || as === 'public' ? url : `${as}: ${url}`, url, as, extra: true }));
const dialog = (page) => page.getByRole('dialog').waitFor();
/** One record, or one part of it. `shows` is text that only the record itself has. */
const showing = (as, url, shows) => ({ ...records(as, [url])[0], shows });

/** Has the server ask before it saves automatic late fees. The question is made up, because no sample bill is overdue. */
export const askAboutLateFees = (page) => page.route('**/api/payments/automation-settings', (route) => {
  if (route.request().method() !== 'PUT') return route.fallback();
  const question = {
    key: 'charge_late_fees', seen: 'made up', title: 'Charge late fees automatically?', button: 'Save and charge late fees', danger: true,
    because: ['The next daily run adds late fees of $45.00 in total to 3 overdue bills.', '2 emails will be sent.', 'A late fee cannot be taken off a bill on its own.'],
    reason: '', min_reason: 8, max_reason: 1000,
  };
  return route.fulfill({ status: 409, json: { detail: question.title, question } });
});

/** Has a save on `address` need a password that was typed lately, in a city that signs in with Microsoft 365. */
export async function askToConfirm(page, address) {
  await page.route('**/api/auth/sso-providers', (route) => route.fulfill({ json: { o365_enabled: true } }));
  await page.route(address, (route) => (route.request().method() === 'GET' ? route.fallback()
    : route.fulfill({ status: 403, json: { detail: 'Recent password confirmation required' } })));
}

export const STATES = [
  ...pages('public', [
    '/', '/codification', '/blog', '/calendar', '/directory', '/agendas', '/permits', '/records', '/complaints', '/notices',
    '/fees', '/forms', '/pages', '/gallery', '/pay', '/utilities', '/citations', '/transparency', '/assistant', '/help', '/reserve',
    '/pages/accessibility-statement',
  ]),
  {
    id: 'sign-in', url: '/', as: 'public',
    open: async (page) => { await page.getByRole('button', { name: 'Sign In' }).first().click(); await dialog(page); },
  },
  {
    id: 'leaving-unsaved', url: '/records', as: 'public',
    open: async (page) => {
      await page.getByRole('button', { name: '+ Request Public Record' }).first().click();
      await page.getByLabel('Records Subject').click();
      await page.keyboard.type('Paving contracts');
      await page.locator('header').getByRole('link').first().click();
      await page.getByRole('dialog', { name: 'Leave without saving?' }).waitFor();
    },
  },
  {
    id: 'failed-load', url: '/directory', as: 'public',
    open: async (page) => {
      await page.route('**/api/directory/**', (route) => route.fulfill({ status: 500, json: { detail: 'The city did not answer.' } }));
      await page.reload({ waitUntil: 'networkidle' });
      await page.getByRole('button', { name: 'Try Again' }).first().waitFor();
    },
  },
  ...pages('staff', [
    '/app/users', '/app/modules', '/app/integrations', '/app/audit', '/app/preferences-general', '/app/sla-rules',
    '/app/preferences-backup', '/app/pdf-accessibility', '/app/action-items', '/app/help', '/app/my-account',
    '/app/resident-addresses', '/app/automatic-late-fees',
    '/app/license-fees', '/app/agendas', '/app/agendas/queue', '/app/agendas/ordinances', '/app/agendas/decisions', '/app/decisions', '/app/council', '/app/finalized-agendas',
    '/app/preferences-agenda', '/app/codification-admin', '/app/permits-review', '/app/permits-apply',
    '/app/my-permits', '/app/properties', '/app/field-inspector', '/app/permits-reports', '/app/preferences-permits',
    '/app/complaints-manage', '/app/complaints-file', '/app/my-complaints', '/app/complaints-log',
    '/app/preferences-complaints', '/app/records-repo', '/app/calendar-manage', '/app/calendar-manage/reservations', '/app/preferences-calendar',
    '/app/blog-manage', '/app/notices-manage', '/app/directory-manage', '/app/pages-manage', '/app/pages-manage/fees', '/app/website-check', '/app/forms-manage',
    '/app/contractors', '/app/compliance-programs', '/app/renewals', '/app/citations-manage',
    '/app/gallery-manage', '/app/spending', '/app/claims', '/app/records-repo/foia', '/app/complaints-manage/work_orders', '/app/complaints-manage/assets', '/app/spots',
    '/app/directory-manage/boards', '/app/directory-manage/faqs', '/app/utilities-manage/accounts', '/app/utilities-manage/batch',
    '/app/utilities-manage/delinquency', '/app/utilities-manage/rates', '/app/utilities-manage/ledger', '/app/citations-manage/create',
    '/app/checks', '/app/citations-manage/contests', '/app/citations-manage/tools', '/app/citations-manage/reconciliation', '/app/calendar-manage/events',
  ]),
  ...records('public', ['/notices/{notice}', '/forms/{form}', '/gallery/{album}']),
  showing('public', '/codification/{section}', 'A sign over 6 square feet needs a permit.'),
  showing('public', '/reserve/dock-season', 'Canoes and kayaks up to 14 feet.'),
  ...records('staff', [
    '/app/permits-review/{permit}', '/app/complaints-manage/{complaint}', '/app/records-repo/{record}', '/app/notices-manage/{notice}',
    '/app/agendas/{agenda}', '/app/agendas/{agenda}/contents', '/app/agendas/{agenda}/live', '/app/agendas/{agenda}/minutes',
    '/app/forms-manage/{form}', '/app/forms-manage/{form}/submissions', '/app/gallery-manage/{album}', '/app/spending/{approval}',
  ]),
  {
    id: 'late-fee-percentage', url: '/app/automatic-late-fees', as: 'staff',
    open: async (page) => {
      await page.getByLabel('Kind of Fee').selectOption('percent');
      await page.getByLabel(/^Late Fee \(%\)/).waitFor();
    },
  },
  {
    id: 'late-fee-warning', url: '/app/automatic-late-fees', as: 'staff',
    open: async (page) => {
      await askAboutLateFees(page);
      await page.getByLabel('Charge late fees automatically every day').check();
      await page.getByRole('button', { name: 'Save Late Fees' }).click();
      await dialog(page);
    },
  },
  {
    id: 'confirm-with-microsoft', url: '/app/automatic-late-fees', as: 'staff',
    open: async (page) => {
      await askToConfirm(page, '**/api/payments/automation-settings');
      await page.getByLabel(/^Late Fee \(\$\)/).fill('5.25');
      await page.getByRole('button', { name: 'Save Late Fees' }).click();
      await page.getByRole('dialog').getByRole('link', { name: /Confirm with Microsoft 365/ }).waitFor();
    },
  },
  // An agenda from its start to its end, as the clerk sees it.
  {
    id: 'new-agenda', url: '/app/agendas', as: 'staff',
    open: async (page) => {
      await page.getByRole('button', { name: 'New Agenda', exact: true }).click();
      await dialog(page);
      await page.getByRole('dialog').getByLabel('Start the Agenda With').waitFor();
    },
  },
  showing('staff', '/app/agendas/{unready}/contents', 'Set the meeting date.'),
  showing('staff', '/app/agendas/{published}', 'Add a Late Item'),
  showing('staff', '/app/agendas/{cancelled}', 'This meeting is cancelled.'),
  {
    id: 'agenda-details-open', url: '/app/agendas/{agenda}', as: 'staff',
    open: async (page) => {
      await page.locator('summary', { hasText: '(change)' }).click();
      await page.locator('summary', { hasText: 'More details (summary' }).click();
      await page.getByLabel('Recommended Motion (optional)').waitFor();
    },
  },
  {
    id: 'agenda-item-menu', url: '/app/agendas/{agenda}', as: 'staff',
    open: async (page) => {
      await page.getByRole('button', { name: 'More actions for item Road repair budget' }).click();
      await page.getByRole('menuitem', { name: /^Remove Item/ }).waitFor();
    },
  },
  {
    id: 'agenda-pdf-menu', url: '/app/agendas/{agenda}', as: 'staff',
    open: async (page) => {
      await page.getByRole('button', { name: 'PDFs' }).click();
      await page.getByRole('dialog', { name: 'Agenda PDFs' }).waitFor();
    },
  },
  {
    id: 'published-agenda-actions', url: '/app/agendas/{published}', as: 'staff',
    open: async (page) => {
      await page.getByRole('button', { name: 'More Actions', exact: true }).click();
      await page.getByRole('button', { name: 'Cancel Meeting' }).waitFor();
    },
  },
  {
    // The server only asks here. Nothing is cancelled until the question is answered.
    id: 'cancel-meeting', url: '/app/agendas/{published}', as: 'staff',
    open: async (page) => {
      await page.getByRole('button', { name: 'More Actions', exact: true }).click();
      await page.getByRole('button', { name: 'Cancel Meeting' }).click();
      await page.getByRole('dialog').getByLabel(/Why the meeting is cancelled/).waitFor();
    },
  },
  {
    id: 'proposal-for-another-date', url: '/app/council', as: 'council',
    open: async (page) => {
      await page.getByLabel('Requested Agenda (optional)').selectOption('other');
      await page.locator('summary', { hasText: 'More details (section' }).click();
      await page.getByLabel('Timing Note (optional)').waitFor();
    },
  },
  // The same app looks different to somebody who may do less.
  ...records('clerk', ['/app', '/app/permits-review', '/app/permits-review/{permit}', '/app/complaints-manage', '/app/complaints-manage/{complaint}', '/app/my-account']),
  ...records('council', ['/app', '/app/council', '/app/finalized-agendas', '/app/my-account']),
  ...records('resident', [
    '/app', '/app/my-account', '/app/permits-apply', '/app/my-permits', '/app/my-permits/{ownPermit}', '/app/complaints-file', '/app/my-complaints', '/app/complaints-log',
  ]),
  showing('resident', '/app/my-account/reservations', 'Family picnic'),
  showing('resident', '/app/my-account/spots', 'View / Pay →'),
  showing('resident', '/app/my-account/bills', 'Parked overnight'),
];
