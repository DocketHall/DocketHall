import { test as base, expect } from '@playwright/test';
import { attachErrorListeners } from './assertions.js';
import { API_CSRF_HEADERS, loginAsAdmin } from './auth.js';

/**
 * For tests of whole staff tasks, which run side by side: each makes records with its own `tag`, and changes no
 * setting that another test looks at. `staff` and `visitor` are pages of a signed-in clerk and of the public;
 * the test fails if either page logs an error.
 */
export const test = base.extend({
  // eslint-disable-next-line no-empty-pattern
  tag: async ({}, use) => { await use(Math.random().toString(36).slice(2, 8)); },
  staff: async ({ page }, use) => {
    await loginAsAdmin(page);
    const errors = attachErrorListeners(page);
    await use(page);
    errors.assertClean('the staff pages');
  },
  // The address of a form that the visitor sends with a mistake, for `test.use`.
  refusedOnce: [null, { option: true }],
  visitor: async ({ browser, baseURL, refusedOnce }, use) => {
    const context = await browser.newContext({ baseURL });
    const page = await context.newPage();
    const errors = attachErrorListeners(page, { allowedConsolePatterns: [/status of 401 \(Unauthorized\)/], refusedOnce });
    await use(page);
    errors.assertClean('the public pages');
    await context.close();
  },
});

/**
 * Sends a request as whoever is signed in on `page`, says yes to every question the server asks, as
 * `tests/support/questions.py` does, and returns the last answer. `options` are Playwright's: `data` or `multipart`.
 */
export async function agree(page, method, path, options = {}) {
  const answers = {};
  const once = () => page.request[method](path, {
    ...options, headers: { ...API_CSRF_HEADERS, 'X-Confirmed': encodeURIComponent(JSON.stringify(answers)) },
  });
  let res = await once();
  for (let asked = 0; asked < 5 && res.status() === 409; asked += 1) {
    const { question } = await res.json();
    if (!question) break;
    answers[question.key] = { seen: question.seen, reason: '' };
    res = await once();
  }
  return res;
}

/** The same, to prepare what a test starts from: it must succeed. `form` is for a request with files. */
export async function send(page, method, path, data, form) {
  const res = await agree(page, method, path, form ? { multipart: form } : { data });
  expect(res.ok(), `${method} ${path}: ${res.status()} ${res.ok() ? '' : await res.text()}`).toBe(true);
  return res.json();
}

/** A date in the city's calendar, counted in days from now. */
export function daysFromNow(days) {
  return new Date(Date.now() + days * 86_400_000).toISOString().slice(0, 10);
}

/** The file behind a link, fetched as whoever is signed in on `page`. */
export async function download(page, link) {
  const res = await page.request.get(await link.getAttribute('href'));
  expect(res.status(), 'the file opens').toBe(200);
  return res.body();
}

/** A PDF of this page of HTML, with headings, language and title that a screen reader needs. */
export async function accessiblePdf(browser, title, html) {
  const page = await browser.newPage();
  await page.setContent(`<!doctype html><html lang="en"><head><title>${title}</title></head><body>${html}</body></html>`);
  const pdf = await page.pdf({ tagged: true, outline: true });
  await page.close();
  return pdf;
}

/** The message shown briefly after an action. A screen reader's copy of the same words is elsewhere on the page. */
export function toast(page, text) {
  return page.locator('#toast-container').getByText(text);
}

export { expect };
