import { expect } from '@playwright/test';
import AxeBuilder from '@axe-core/playwright';

/**
 * Run an axe-core WCAG 2.1 / 2.2 AA accessibility scan on the current page and fail
 * on any WCAG 2.1/2.2 AA violations across all impact levels.
 */
export async function assertA11yClean(page, contextLabel = 'page') {
  // Wait for finite CSS transitions (e.g. .btn color/background changes on route/tab switch)
  // so axe-core evaluates resting colors rather than mid-transition frames.
  await page.evaluate(() => Promise.all(
    document.getAnimations({ subtree: true })
      .filter((a) => a.effect?.getComputedTiming?.().iterations !== Infinity)
      .map((a) => a.finished.catch(() => {})),
  )).catch(() => {});
  const results = await new AxeBuilder({ page })
    .withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa'])
    .analyze();
  const violations = results.violations;
  const summary = violations
    .map((v) => `[${v.impact}] ${v.id}: ${v.help} (${v.nodes.length} node(s))`)
    .join('\n');
  expect(violations, `WCAG 2.1/2.2 AA violation(s) on ${contextLabel}:\n${summary}`).toEqual([]);
}

// The browser logs each question the server asks (`api/app/saving/ask_first.py`) as an error. The page shows it.
const ASKS_FIRST = /status of 409 \(Conflict\)/;

/**
 * Attach runtime error listeners to a Playwright page so every spec fails on
 * uncaught JS errors, console errors, or HTTP 5xx API/page responses.
 * `refusedOnce` is the address of a form that the test sends with a mistake: one answer 400 from it is accepted.
 */
export function attachErrorListeners(page, { allowedConsolePatterns = [], allowedStatusPatterns = [], refusedOnce = null } = {}) {
  let refusalsLeft = refusedOnce ? 1 : 0;
  const consoleErrors = [];
  const pageErrors = [];
  const serverErrors = [];

  page.on('console', (msg) => {
    if (msg.type() === 'error') {
      const text = msg.text();
      if (refusalsLeft && /status of 400 \(Bad Request\)/.test(text) && refusedOnce.test(msg.location().url)) {
        refusalsLeft -= 1;
        return;
      }
      if (![ASKS_FIRST, ...allowedConsolePatterns].some((re) => re.test(text))) {
        consoleErrors.push(text);
      }
    }
  });

  page.on('pageerror', (err) => {
    pageErrors.push(String(err));
  });

  page.on('response', (res) => {
    const status = res.status();
    if (status >= 500) {
      const url = res.url();
      if (!allowedStatusPatterns.some((re) => re.test(url))) {
        serverErrors.push(`${status} ${res.request().method()} ${url}`);
      }
    }
  });

  return {
    consoleErrors,
    pageErrors,
    serverErrors,
    assertClean(contextLabel = 'page') {
      expect(pageErrors, `Uncaught pageerror(s) on ${contextLabel}`).toEqual([]);
      expect(consoleErrors, `Console error(s) on ${contextLabel}`).toEqual([]);
      expect(serverErrors, `HTTP 5xx response(s) on ${contextLabel}`).toEqual([]);
    },
    reset() {
      consoleErrors.length = 0;
      pageErrors.length = 0;
      serverErrors.length = 0;
    },
  };
}
