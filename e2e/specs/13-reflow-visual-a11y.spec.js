import fs from 'node:fs';
import path from 'node:path';
import { test, expect } from '@playwright/test';

const REFLOW_ROUTES = ['/', '/agendas', '/permits', '/records', '/notices', '/pages/accessibility-statement'];
const EVIDENCE_DIR = process.env.A11Y_EVIDENCE_DIR || path.resolve(process.cwd(), 'test-results/a11y');

function recordEvidence(name, payload) {
  try {
    fs.mkdirSync(EVIDENCE_DIR, { recursive: true });
    fs.writeFileSync(path.join(EVIDENCE_DIR, `${name}.json`), JSON.stringify(payload, null, 2));
  } catch {
    // Non-fatal
  }
}

const TEXT_SPACING_CSS = `
  * {
    line-height: 1.5 !important;
    letter-spacing: 0.12em !important;
    word-spacing: 0.16em !important;
  }
  p { margin-bottom: 2em !important; }
`;

async function checkHorizontalOverflow(page) {
  return page.evaluate(() => {
    const docOverflow = document.documentElement.scrollWidth - window.innerWidth;
    const clippedControls = [];
    for (const el of document.querySelectorAll('button, a.btn, input, select')) {
      const st = getComputedStyle(el);
      if (st.display === 'none' || st.visibility === 'hidden') continue;
      const r = el.getBoundingClientRect();
      if (r.width === 0 || r.height === 0) continue;
      if (el.closest('[style*="overflow-x: auto"], .u-scroll-x, .scroll-x, .table-scroll-region, [role="region"]')) continue;
      if (r.right > window.innerWidth + 2) {
        clippedControls.push(`${el.tagName.toLowerCase()}("${(el.innerText || el.getAttribute('aria-label') || '').trim().slice(0, 30)}") right=${Math.round(r.right)} > ${window.innerWidth}`);
      }
    }
    return { scrollWidth: document.documentElement.scrollWidth, innerWidth: window.innerWidth, overflowPx: Math.max(0, docOverflow), clippedControls };
  });
}

test.describe('Phase 3: Reflow, Zoom, Text Spacing, Forced Colors, Reduced Motion & Target Size', () => {
  test('400% zoom (320x640) and 200% zoom (640x480) reflow with zero page-level overflow', async ({ page }) => {
    const results = [];
    for (const vp of [{ width: 320, height: 640, name: '400pct-320px' }, { width: 640, height: 480, name: '200pct-640px' }]) {
      await page.setViewportSize({ width: vp.width, height: vp.height });
      for (const route of REFLOW_ROUTES) {
        await page.goto(route, { waitUntil: 'networkidle' });
        const check = await checkHorizontalOverflow(page);
        results.push({ viewport: vp.name, route, ...check });
        expect(check.overflowPx, `Horizontal overflow (${check.overflowPx}px) on ${route} at ${vp.name}`).toBeLessThanOrEqual(2);
      }
    }
    recordEvidence('reflow-zoom', { spec: '13-reflow-visual-a11y', results });
  });

  test('WCAG 1.4.12 text-spacing overrides cause zero horizontal overflow', async ({ page }) => {
    await page.setViewportSize({ width: 1280, height: 800 });
    const results = [];
    for (const route of REFLOW_ROUTES) {
      await page.goto(route, { waitUntil: 'networkidle' });
      await page.addStyleTag({ content: TEXT_SPACING_CSS });
      await page.waitForTimeout(100);
      const check = await checkHorizontalOverflow(page);
      results.push({ route, ...check });
      expect(check.overflowPx, `Text-spacing overflow (${check.overflowPx}px) on ${route}`).toBeLessThanOrEqual(2);
    }
    recordEvidence('text-spacing', { spec: '13-reflow-visual-a11y', results });
  });

  test('forced-colors (High Contrast) and reduced-motion preferences are honored', async ({ browser }) => {
    const ctx = await browser.newContext({ forcedColors: 'active', reducedMotion: 'reduce', viewport: { width: 1280, height: 800 } });
    const page = await ctx.newPage();
    try {
      await page.goto('/', { waitUntil: 'networkidle' });
      const check = await page.evaluate(() => {
        const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
        const forced = window.matchMedia('(forced-colors: active)').matches;
        const animOff = [];
        for (const el of document.querySelectorAll('a, button, .card, main')) {
          const d = getComputedStyle(el).animationDuration;
          if (d && d !== '0s' && parseFloat(d) > 0.05) {
            animOff.push(`${el.tagName}:${d}`);
          }
        }
        return { reduced, forced, longAnimations: animOff };
      });
      expect(check.reduced).toBe(true);
      expect(check.forced).toBe(true);
      expect(check.longAnimations, 'Unexpected running animations under prefers-reduced-motion: reduce').toEqual([]);
      recordEvidence('forced-colors-reduced-motion', { spec: '13-reflow-visual-a11y', ...check });
    } finally {
      await ctx.close();
    }
  });

  test('mobile interactive targets meet WCAG 2.5.8 minimum size audit (24x24px)', async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    const findings = [];
    for (const route of ['/', '/agendas', '/permits', '/notices']) {
      await page.goto(route, { waitUntil: 'networkidle' });
      const small = await page.evaluate(() => {
        const tooSmall = [];
        for (const el of document.querySelectorAll('button, a.btn, input:not([type="hidden"]), select')) {
          const st = getComputedStyle(el);
          if (st.display === 'none' || st.visibility === 'hidden') continue;
          let r = el.getBoundingClientRect();
          if (r.width === 0 || r.height === 0) continue;
          // Under WCAG 2.5.8, a checkbox/radio's interactive hit area includes its associated <label>.
          if (el.tagName === 'INPUT' && (el.type === 'checkbox' || el.type === 'radio')) {
            const lbl = el.closest('label') || (el.id ? document.querySelector(`label[for="${CSS.escape(el.id)}"]`) : null);
            if (lbl) {
              const lr = lbl.getBoundingClientRect();
              if (lr.width >= 23.5 && lr.height >= 23.5) continue;
              r = lr;
            }
          }
          if (r.width < 23.5 || r.height < 23.5) {
            tooSmall.push({
              tag: el.tagName.toLowerCase(),
              text: (el.innerText || el.getAttribute('aria-label') || '').trim().slice(0, 35),
              width: Math.round(r.width),
              height: Math.round(r.height),
            });
          }
        }
        return tooSmall;
      });
      findings.push({ route, smallCount: small.length, small: small.slice(0, 15) });
    }
    recordEvidence('touch-targets', { spec: '13-reflow-visual-a11y', findings });
    // Report findings strictly via evidence JSON; fail if any page has >0 undersized buttons
    const totalSmall = findings.reduce((acc, f) => acc + f.smallCount, 0);
    expect(totalSmall, `Undersized mobile targets (<24x24px): ${JSON.stringify(findings)}`).toBe(0);
  });
});
