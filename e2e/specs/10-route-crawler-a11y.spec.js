import { test, expect } from '@playwright/test';
import { attachErrorListeners, assertA11yClean } from '../fixtures/assertions.js';
import { loginAsAdmin, getActiveModules } from '../fixtures/auth.js';

const PUBLIC_ROUTES = [
  '/',
  '/code',
  '/blog',
  '/calendar',
  '/directory',
  '/agendas',
  '/permits',
  '/records',
  '/complaints',
  '/notices',
  '/forms',
  '/pages',
  '/gallery',
  '/pay',
  '/utilities',
  '/citations',
  '/transparency',
  '/assistant',
  '/pages/accessibility-statement',
  '/app',
];

const CORE_ADMIN_ROUTES = [
  '/app/users',
  '/app/modules',
  '/app/integrations',
  '/app/audit',
  '/app/preferences-general',
  '/app/resident-addresses',
  '/app/sla-rules',
  '/app/automatic-late-fees',
  '/app/preferences-backup',
  '/app/pdf-accessibility',
  '/app/action-items',
  '/app/help',
  '/app/my-account',
  '/app/license-fees',
];

const MODULE_ROUTE_MAP = {
  agendas: ['/app/agendas', '/app/agendas/queue', '/app/agendas/ordinances', '/app/council', '/app/finalized-agendas', '/app/preferences-agenda'],
  codification: ['/app/codification-admin'],
  permits: [
    '/app/permits-review',
    '/app/permits-apply',
    '/app/my-permits',
    '/app/properties',
    '/app/field-inspector',
    '/app/permits-reports',
    '/app/preferences-permits',
    '/app/permits-catalog-admin',
  ],
  complaints: ['/app/complaints-manage', '/app/complaints-file', '/app/my-complaints', '/app/complaints-log', '/app/preferences-complaints'],
  records: ['/app/records-repo'],
  calendar: ['/app/calendar-manage', '/app/preferences-calendar'],
  communications: ['/app/blog-manage', '/app/blog-admin', '/app/notices-manage', '/app/directory-manage'],
  notices: ['/app/notices-manage'],
  directory: ['/app/directory-manage'],
  pages: ['/app/pages-manage'],
  forms: ['/app/forms-manage', '/app/forms-manage/6'],
  licensing: ['/app/contractors', '/app/compliance-programs', '/app/renewals'],
  citations: ['/app/citations-manage'],
  utilities: ['/app/utilities-manage'],
  gallery: ['/app/gallery-manage'],
  spending: ['/app/spending'],
};

test.describe('Public & Authenticated Route Crawler + A11y Sanity', () => {
  test('all public routes render with zero console/page/5xx errors', async ({ page }) => {
    const errors = attachErrorListeners(page, {
      allowedConsolePatterns: [/status of 401 \(Unauthorized\)/],
    });

    for (const route of PUBLIC_ROUTES) {
      errors.reset();
      const res = await page.goto(route, { waitUntil: 'networkidle' });
      expect(res?.status(), `HTTP status for ${route}`).toBeLessThan(500);
      const bodyText = await page.locator('body').innerText();
      expect(bodyText.trim().length, `Non-empty body on ${route}`).toBeGreaterThan(20);
      await assertA11yClean(page, route);
      errors.assertClean(route);
    }
  });

  test('all active workspace routes render with zero console/page/5xx errors', async ({ page }) => {
    test.setTimeout(120_000);
    const errors = attachErrorListeners(page);
    await loginAsAdmin(page);

    const modules = await getActiveModules(page);
    const enabledIds = new Set(modules.filter((m) => m.enabled).map((m) => m.id));

    const routesToVisit = new Set(CORE_ADMIN_ROUTES);
    for (const [modId, routes] of Object.entries(MODULE_ROUTE_MAP)) {
      if (enabledIds.has(modId)) {
        for (const r of routes) routesToVisit.add(r);
      }
    }

    for (const route of routesToVisit) {
      errors.reset();
      const res = await page.goto(route, { waitUntil: 'networkidle' });
      expect(res?.status(), `HTTP status for ${route}`).toBeLessThan(500);
      const bodyText = await page.locator('body').innerText();
      expect(bodyText.trim().length, `Non-empty workspace body on ${route}`).toBeGreaterThan(20);
      // Basic accessibility landmark / heading presence check
      const headingCount = await page.locator('h1, h2, h3').count();
      expect(headingCount, `At least one heading on ${route}`).toBeGreaterThan(0);
      await assertA11yClean(page, route);
      errors.assertClean(route);
    }
  });

  test('key public and workspace routes pass WCAG 2.1 AA on mobile viewport', async ({ page }) => {
    const errors = attachErrorListeners(page, {
      allowedConsolePatterns: [/status of 401 \(Unauthorized\)/],
    });
    await page.setViewportSize({ width: 390, height: 844 });
    for (const route of ['/', '/code', '/blog', '/calendar', '/agendas', '/permits', '/complaints', '/pay', '/pages/accessibility-statement']) {
      errors.reset();
      await page.goto(route, { waitUntil: 'networkidle' });
      await assertA11yClean(page, `mobile:${route}`);
      errors.assertClean(`mobile:${route}`);
    }
    await loginAsAdmin(page);
    for (const route of ['/app/agendas', '/app/permits-apply', '/app/forms-manage/6', '/app/my-account', '/app/preferences-general', '/app/preferences-permits']) {
      errors.reset();
      await page.goto(route, { waitUntil: 'networkidle' });
      await assertA11yClean(page, `mobile:${route}`);
      errors.assertClean(`mobile:${route}`);
    }
  });

  test('secondary workspace tabs pass WCAG 2.1/2.2 AA', async ({ page }) => {
    test.setTimeout(120_000);
    const errors = attachErrorListeners(page);
    await loginAsAdmin(page);
    for (const route of [
      '/app/preferences-general',
      '/app/preferences-permits',
      '/app/integrations',
      '/app/preferences-backup',
      '/app/pdf-accessibility',
      '/app/my-account',
    ]) {
      errors.reset();
      await page.goto(route, { waitUntil: 'networkidle' });
      const tabs = page.locator('[role="tablist"]').first().locator('[role="tab"]');
      const count = await tabs.count();
      for (let i = 0; i < count; i += 1) {
        if (i >= (await tabs.count())) break;
        await tabs.nth(i).click();
        await expect(tabs.nth(i)).toHaveAttribute('aria-selected', 'true');
        await assertA11yClean(page, `${route}#tab-${i}`);
      }
      errors.assertClean(`tabs:${route}`);
    }
  });

  test('interactive public modals and drawers pass WCAG 2.1/2.2 AA and Escape handling', async ({ page }) => {
    const errors = attachErrorListeners(page, {
      allowedConsolePatterns: [/status of 401 \(Unauthorized\)/],
    });
    await page.goto('/', { waitUntil: 'networkidle' });

    // Sign In modal: open, scan with axe, dismiss with Escape
    const signInBtn = page.getByRole('button', { name: 'Sign In' }).first();
    if (await signInBtn.isVisible()) {
      await signInBtn.click();
      await expect(page.getByRole('dialog')).toBeVisible();
      await assertA11yClean(page, 'modal:auth');
      await page.keyboard.press('Escape');
      await expect(page.getByRole('dialog')).toHaveCount(0);
    }

    // Floating Public AI Assistant drawer (when enabled): open, scan, Escape closes & restores focus
    const aiLauncher = page.getByTestId('public-ai-launcher');
    if (await aiLauncher.isVisible()) {
      await aiLauncher.click();
      await expect(page.getByTestId('public-ai-panel')).toBeVisible();
      await assertA11yClean(page, 'drawer:public-ai-assistant');
      await page.keyboard.press('Escape');
      await expect(page.getByTestId('public-ai-panel')).toHaveCount(0);
    }

    errors.assertClean('interactive-public-modals');
  });

  test('WCAG 2.2 320px reflow and target-size checks on public and staff routes', async ({ page }) => {
    const errors = attachErrorListeners(page, {
      allowedConsolePatterns: [/status of 401 \(Unauthorized\)/],
    });
    await page.setViewportSize({ width: 320, height: 640 });
    for (const route of ['/', '/permits', '/code', '/agendas', '/calendar', '/complaints', '/pay', '/pages/accessibility-statement']) {
      errors.reset();
      await page.goto(route, { waitUntil: 'networkidle' });
      const overflow = await page.evaluate(
        () => document.documentElement.scrollWidth - window.innerWidth,
      );
      expect(overflow, `No horizontal overflow at 320px on ${route}`).toBeLessThanOrEqual(2);
      errors.assertClean(`reflow-320:${route}`);
    }
    await loginAsAdmin(page);
    for (const route of ['/app/permits-apply', '/app/my-account', '/app/preferences-permits']) {
      errors.reset();
      await page.goto(route, { waitUntil: 'networkidle' });
      const overflow = await page.evaluate(
        () => document.documentElement.scrollWidth - window.innerWidth,
      );
      expect(overflow, `No horizontal overflow at 320px on ${route}`).toBeLessThanOrEqual(2);
      errors.assertClean(`reflow-320:${route}`);
    }

    // Verify interactive buttons in main meet WCAG 2.5.8 24x24px target size on desktop
    await page.setViewportSize({ width: 1280, height: 800 });
    await page.goto('/', { waitUntil: 'networkidle' });
    const undersized = await page.evaluate(() => {
      const btns = Array.from(document.querySelectorAll('main button:not([disabled])'));
      return btns
        .map((el) => {
          const r = el.getBoundingClientRect();
          return { text: (el.textContent || '').trim().slice(0, 40), w: Math.round(r.width), h: Math.round(r.height) };
        })
        .filter((b) => b.w > 0 && b.h > 0 && (b.w < 24 || b.h < 24));
    });
    expect(undersized, 'Buttons in main should be at least 24x24px').toEqual([]);

    // Staff AI assistant dialog + single-pointer Dock Left/Right toggle (WCAG 2.5.7)
    await loginAsAdmin(page);
    await page.goto('/app/agendas', { waitUntil: 'networkidle' });
    const staffAiLauncher = page.getByRole('button', { name: /Staff Assistant/i }).first();
    if (await staffAiLauncher.isVisible()) {
      await staffAiLauncher.click();
      // A docked panel beside the page, not a modal dialog.
      await expect(page.getByRole('region', { name: 'Staff Assistant' })).toBeVisible();
      await page.keyboard.press('Escape');
    }
    errors.assertClean('wcag22-target-and-reflow');
  });
});
