/**
 * Every page and state the WCAG checks open. `18-wcag-checks.spec.js` fails when the site's own menus
 * lead to a page that is not here. `open` brings up a tab or dialog after the page has loaded.
 */
const pages = (as, addresses) => addresses.map((url) => ({ id: url, url, as }));
/** Pages of one record. `{permit}` stands for the number of the sample permit: see samples.js. */
const records = (as, addresses) => addresses.map((url) => ({ id: as === 'staff' || as === 'public' ? url : `${as}: ${url}`, url, as, extra: true }));
const dialog = (page) => page.getByRole('dialog').waitFor();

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

export const STATES = [
  ...pages('public', [
    '/', '/codification', '/blog', '/calendar', '/directory', '/agendas', '/permits', '/records', '/complaints', '/notices',
    '/forms', '/pages', '/gallery', '/pay', '/utilities', '/citations', '/transparency', '/assistant', '/help', '/reserve',
    '/pages/accessibility-statement',
  ]),
  {
    id: 'sign-in', url: '/', as: 'public',
    open: async (page) => { await page.getByRole('button', { name: 'Sign In' }).first().click(); await dialog(page); },
  },
  ...pages('staff', [
    '/app/users', '/app/modules', '/app/integrations', '/app/audit', '/app/preferences-general', '/app/sla-rules',
    '/app/preferences-backup', '/app/pdf-accessibility', '/app/action-items', '/app/help', '/app/my-account',
    '/app/resident-addresses', '/app/automatic-late-fees',
    '/app/license-fees', '/app/agendas', '/app/agendas/queue', '/app/council', '/app/finalized-agendas',
    '/app/preferences-agenda', '/app/codification-admin', '/app/permits-review', '/app/permits-apply',
    '/app/my-permits', '/app/properties', '/app/field-inspector', '/app/permits-reports', '/app/preferences-permits',
    '/app/complaints-manage', '/app/complaints-file', '/app/my-complaints', '/app/complaints-log',
    '/app/preferences-complaints', '/app/records-repo', '/app/calendar-manage', '/app/calendar-manage/reservations', '/app/preferences-calendar',
    '/app/blog-manage', '/app/notices-manage', '/app/directory-manage', '/app/pages-manage', '/app/forms-manage',
    '/app/contractors', '/app/compliance-programs', '/app/renewals', '/app/citations-manage',
    '/app/gallery-manage', '/app/records-repo/foia', '/app/complaints-manage/work_orders', '/app/complaints-manage/assets', '/app/spots',
    '/app/directory-manage/boards', '/app/directory-manage/faqs', '/app/utilities-manage/accounts', '/app/utilities-manage/batch',
    '/app/utilities-manage/delinquency', '/app/utilities-manage/rates', '/app/utilities-manage/ledger', '/app/citations-manage/create',
    '/app/citations-manage/contests', '/app/citations-manage/tools', '/app/citations-manage/reconciliation', '/app/calendar-manage/events',
  ]),
  ...records('public', ['/notices/{notice}', '/forms/{form}', '/gallery/{album}']),
  ...records('staff', [
    '/app/permits-review/{permit}', '/app/complaints-manage/{complaint}', '/app/records-repo/{record}', '/app/notices-manage/{notice}',
    '/app/agendas/{agenda}', '/app/agendas/{agenda}/contents', '/app/agendas/{agenda}/live', '/app/agendas/{agenda}/minutes',
    '/app/forms-manage/{form}', '/app/forms-manage/{form}/submissions', '/app/gallery-manage/{album}',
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
  // The same app looks different to somebody who may do less.
  ...records('clerk', ['/app', '/app/permits-review', '/app/permits-review/{permit}', '/app/complaints-manage', '/app/complaints-manage/{complaint}', '/app/my-account']),
  ...records('council', ['/app', '/app/council', '/app/finalized-agendas', '/app/my-account']),
  ...records('resident', [
    '/app', '/app/my-account', '/app/permits-apply', '/app/my-permits', '/app/my-permits/{ownPermit}', '/app/complaints-file', '/app/my-complaints', '/app/complaints-log',
  ]),
];
