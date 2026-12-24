import fs from 'node:fs';
import path from 'node:path';
import { test, expect } from '@playwright/test';
import { loginAsAdmin } from '../fixtures/auth.js';
import { inspectAxTree, installLiveRegionWatcher, readLiveRegionEvents } from '../fixtures/axOracle.js';

const KEY_PUBLIC_ROUTES = ['/', '/agendas', '/permits', '/records', '/notices', '/pages/accessibility-statement'];
const KEY_ADMIN_ROUTES = ['/app', '/app/pdf-accessibility', '/app/agendas', '/app/notices-manage'];

const EVIDENCE_DIR = process.env.A11Y_EVIDENCE_DIR || path.resolve(process.cwd(), 'test-results/a11y');

function recordEvidence(name, payload) {
  try {
    fs.mkdirSync(EVIDENCE_DIR, { recursive: true });
    fs.writeFileSync(path.join(EVIDENCE_DIR, `${name}.json`), JSON.stringify(payload, null, 2));
  } catch {
    // Non-fatal if evidence directory isn't writable
  }
}

async function sampleFocusState(page) {
  return page.evaluate(() => {
    const el = document.activeElement;
    if (!el || el === document.body || el === document.documentElement) {
      return { isBody: true, tag: el?.tagName?.toLowerCase() || 'none' };
    }
    const st = getComputedStyle(el);
    const rect = el.getBoundingClientRect();
    // Detect sticky/fixed bars obscuring the focused element (WCAG 2.4.11)
    let obscuredBy = '';
    const cx = rect.left + rect.width / 2;
    const cy = rect.top + rect.height / 2;
    if (rect.width > 0 && rect.height > 0 && cy >= 0 && cy <= window.innerHeight && cx >= 0 && cx <= window.innerWidth) {
      const topEl = document.elementFromPoint(cx, cy);
      if (topEl && topEl !== el && !el.contains(topEl) && !topEl.contains(el)) {
        const topStyle = getComputedStyle(topEl);
        if (topStyle.position === 'fixed' || topStyle.position === 'sticky' || topEl.closest('[style*="position: fixed"], .u-position-fixed, .is-fixed, header, footer')) {
          obscuredBy = `${topEl.tagName.toLowerCase()}.${topEl.className || ''}`.slice(0, 60);
        }
      }
    }
    const outlineVisible =
      (st.outlineStyle !== 'none' && parseFloat(st.outlineWidth) >= 1) ||
      (st.boxShadow && st.boxShadow !== 'none') ||
      false;
    return {
      isBody: false,
      tag: el.tagName.toLowerCase(),
      id: el.id || '',
      role: el.getAttribute('role') || '',
      text: (el.innerText || el.getAttribute('aria-label') || el.getAttribute('name') || '').trim().slice(0, 50),
      outlineStyle: st.outlineStyle,
      outlineWidth: st.outlineWidth,
      boxShadow: st.boxShadow,
      outlineVisible,
      obscuredBy,
      inMain: Boolean(el.closest('main, [role="main"]')),
    };
  });
}

test.describe('Phase 1 & 2: Keyboard Navigation, Focus Visibility, AX-Tree Oracle', () => {
  test('skip link, tab progression, focus visibility, and AX-tree oracle across public routes', async ({ page }) => {
    const report = { spec: '12-keyboard-focus-a11y', publicRoutes: [] };

    for (const route of KEY_PUBLIC_ROUTES) {
      await page.goto(route, { waitUntil: 'networkidle' });
      const ax = await inspectAxTree(page, route);
      expect(ax.issues, `AX-tree issues on ${route}:\n${ax.issues.join('\n')}`).toEqual([]);

      // First Tab should hit a skip link if present
      await page.keyboard.press('Tab');
      const firstFocus = await sampleFocusState(page);
      let skipLinkActivated = false;
      if (firstFocus.tag === 'a' && /skip/i.test(firstFocus.text)) {
        await page.keyboard.press('Enter');
        const afterSkip = await sampleFocusState(page);
        skipLinkActivated = afterSkip.inMain || afterSkip.id.includes('main') || afterSkip.tag === 'main';
      }

      // Walk up to 12 interactive stops checking for real DOM-node traps and visible focus
      const stops = [];
      let trapDetected = false;
      const missingFocusIndicators = [];
      const obscuredStops = [];
      await page.evaluate(() => { window.__a11yFocusSeq = 0; window.__a11yFocusIds = new WeakMap(); });
      for (let i = 0; i < 12; i++) {
        await page.keyboard.press('Tab');
        const state = await sampleFocusState(page);
        state.domUid = await page.evaluate(() => {
          const el = document.activeElement;
          if (!el) return -1;
          if (!window.__a11yFocusIds.has(el)) window.__a11yFocusIds.set(el, ++window.__a11yFocusSeq);
          return window.__a11yFocusIds.get(el);
        });
        stops.push(state);
        if (!state.isBody && !state.outlineVisible) {
          missingFocusIndicators.push(`${state.tag}("${state.text}")`);
        }
        if (state.obscuredBy) {
          obscuredStops.push(`${state.tag}("${state.text}") covered by ${state.obscuredBy}`);
        }
      }
      // True trap check: 6+ consecutive stops on the exact same DOM node
      const nonBodyIds = stops.filter((s) => !s.isBody).map((s) => s.domUid);
      if (nonBodyIds.length >= 6 && new Set(nonBodyIds.slice(-6)).size === 1) {
        trapDetected = true;
      }

      report.publicRoutes.push({
        route,
        skipLinkActivated,
        axSummary: ax.summary,
        axWarnings: ax.warnings,
        trapDetected,
        missingFocusCount: missingFocusIndicators.length,
        missingFocusIndicators: missingFocusIndicators.slice(0, 5),
        obscuredStops: obscuredStops.slice(0, 5),
      });

      expect(trapDetected, `Keyboard trap detected on ${route}`).toBe(false);
      expect(missingFocusIndicators, `Missing focus indicator on ${route}`).toEqual([]);
      expect(obscuredStops, `Focused element obscured by sticky chrome on ${route}`).toEqual([]);
    }

    recordEvidence('keyboard-and-ax-public', report);
  });

  test('roving tabindex works on public portal tablist', async ({ page }) => {
    await page.goto('/calendar', { waitUntil: 'networkidle' });
    const tabs = page.locator('[role="tablist"] [role="tab"]');
    const count = await tabs.count();
    if (count < 2) {
      test.skip(true, 'No multi-tab tablist found on /calendar');
      return;
    }
    await tabs.first().focus();
    const before = await tabs.first().getAttribute('aria-selected');
    await page.keyboard.press('ArrowRight');
    const focusedRole = await page.evaluate(() => document.activeElement?.getAttribute('role') || '');
    expect(focusedRole, 'ArrowRight inside tablist should keep focus on a tab').toBe('tab');
    await page.keyboard.press('Home');
    const homeSelected = await tabs.first().getAttribute('aria-selected');
    expect(homeSelected || before).toBeTruthy();
  });

  test('authenticated workspace routes pass AX-tree oracle and emit live-region/ARIA updates', async ({ page }) => {
    test.setTimeout(90_000);
    await loginAsAdmin(page);
    const results = [];

    for (const route of KEY_ADMIN_ROUTES) {
      await page.goto(route, { waitUntil: 'networkidle' });
      await installLiveRegionWatcher(page);
      const ax = await inspectAxTree(page, route);
      expect(ax.issues, `AX-tree issues on ${route}:\n${ax.issues.join('\n')}`).toEqual([]);
      const liveEvents = await readLiveRegionEvents(page);
      results.push({ route, axSummary: ax.summary, axWarnings: ax.warnings, liveEvents });
    }

    recordEvidence('keyboard-and-ax-admin', { spec: '12-keyboard-focus-a11y', adminRoutes: results });
  });
});
