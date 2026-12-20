import fs from 'node:fs';
import path from 'node:path';
import { test, expect } from '@playwright/test';
import { auditCompositedContrast } from '../fixtures/axOracle.js';

const EVIDENCE_DIR = process.env.A11Y_EVIDENCE_DIR || path.resolve(process.cwd(), 'test-results/a11y');
const CONTRAST_ROUTES = ['/', '/portal', '/agendas', '/permits', '/records', '/notices', '/pages/accessibility-statement'];

function recordEvidence(name, payload) {
  try {
    fs.mkdirSync(EVIDENCE_DIR, { recursive: true });
    fs.writeFileSync(path.join(EVIDENCE_DIR, `${name}.json`), JSON.stringify(payload, null, 2));
  } catch {
    // Non-fatal
  }
}

test.describe('Phase 4: Dynamic Theme & Composited Contrast Fuzzer', () => {
  test('live routes meet WCAG AA composited foreground-vs-background contrast', async ({ page }) => {
    const results = [];
    for (const route of CONTRAST_ROUTES) {
      await page.goto(route, { waitUntil: 'networkidle' });
      const res = await auditCompositedContrast(page, route);
      results.push(res);
    }
    recordEvidence('contrast-live-routes', { spec: '14-theme-contrast-fuzz', results });
    const failing = results.filter((r) => r.failureCount > 0);
    expect(
      failing,
      `Contrast failures found:\n${failing.map((f) => `${f.label}: ${JSON.stringify(f.failures.slice(0, 5))}`).join('\n')}`
    ).toEqual([]);
  });

  test('synthetic high-contrast-safe brand palettes keep readable contrast', async ({ page }) => {
    const palettes = [
      { name: 'civic-navy', primary: '#1e3a8a', accent: '#0f766e' },
      { name: 'forest', primary: '#14532d', accent: '#1d4ed8' },
      { name: 'burgundy', primary: '#7f1d1d', accent: '#334155' },
    ];
    const results = [];
    await page.goto('/', { waitUntil: 'networkidle' });
    for (const p of palettes) {
      await page.evaluate((pal) => {
        document.documentElement.style.setProperty('--cd-primary', pal.primary);
        document.documentElement.style.setProperty('--cd-accent', pal.accent);
      }, p);
      await page.waitForTimeout(50);
      const res = await auditCompositedContrast(page, `palette:${p.name}`);
      results.push(res);
    }
    recordEvidence('contrast-palette-fuzz', { spec: '14-theme-contrast-fuzz', results });
    const failing = results.filter((r) => r.failureCount > 0);
    expect(failing, `Palette fuzz contrast failures: ${JSON.stringify(failing)}`).toEqual([]);
  });
});
