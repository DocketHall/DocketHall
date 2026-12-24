import fs from 'node:fs';
import path from 'node:path';
import { test, expect } from '@playwright/test';

const EVIDENCE_DIR = process.env.A11Y_EVIDENCE_DIR || path.resolve(process.cwd(), 'a11y-results');

function recordEvidence(name, payload) {
  try {
    fs.mkdirSync(EVIDENCE_DIR, { recursive: true });
    fs.writeFileSync(path.join(EVIDENCE_DIR, `${name}.json`), JSON.stringify(payload, null, 2));
  } catch {
    // Non-fatal
  }
}

test.describe('Forced colors and reduced motion', () => {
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
});
