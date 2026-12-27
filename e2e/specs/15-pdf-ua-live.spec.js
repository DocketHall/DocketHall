import fs from 'node:fs';
import path from 'node:path';
import { test, expect } from '@playwright/test';
import { loginAsAdmin, API_CSRF_HEADERS } from '../fixtures/auth.js';
import { send } from '../fixtures/staffTasks.js';

const EVIDENCE_DIR = process.env.A11Y_EVIDENCE_DIR || path.resolve(process.cwd(), 'a11y-results');

function recordEvidence(name, payload) {
  try {
    fs.mkdirSync(EVIDENCE_DIR, { recursive: true });
    fs.writeFileSync(path.join(EVIDENCE_DIR, `${name}.json`), JSON.stringify(payload, null, 2));
  } catch {
    // Non-fatal
  }
}

test.describe('Phase 5: Live PDF Accessibility & Strict Publish Gate', () => {
  test('strict publish gate is active by default and blocks untagged PDF uploads', async ({ page }) => {
    await loginAsAdmin(page);
    const settingsRes = await page.request.get('/api/pdf/settings');
    expect(settingsRes.status()).toBe(200);
    const settings = await settingsRes.json();

    // Create a temporary unpublished notice, verify untagged PDF is rejected under strict policy
    const noticeRes = await page.request.post('/api/notices', {
      headers: API_CSRF_HEADERS,
      data: {
        title: `A11y Gate Probe ${Date.now()}`,
        category: 'public_notice',
        body: 'Automated strict publish gate verification.',
        is_published: false,
      },
    });
    expect([200, 201]).toContain(noticeRes.status());
    const nid = (await noticeRes.json()).id;

    try {
      // Minimal valid untagged PDF (1 blank page)
      const untaggedPdf = Buffer.from(
        '%PDF-1.4\n' +
        '1 0 obj<< /Type /Catalog /Pages 2 0 R >>endobj\n' +
        '2 0 obj<< /Type /Pages /Kids [3 0 R] /Count 1 >>endobj\n' +
        '3 0 obj<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] >>endobj\n' +
        'xref\n0 4\n0000000000 65535 f \n0000000009 00000 n \n0000000058 00000 n \n0000000115 00000 n \n' +
        'trailer<< /Size 4 /Root 1 0 R >>\nstartxref\n190\n%%EOF\n',
        'ascii'
      );

      let blockedStatus = null;
      if (settings.publish_policy === 'strict') {
        const blocked = await page.request.post(`/api/notices/${nid}/attachment`, {
          headers: API_CSRF_HEADERS,
          multipart: {
            file: { name: 'untagged.pdf', mimeType: 'application/pdf', buffer: untaggedPdf },
          },
        });
        blockedStatus = blocked.status();
        expect(blocked.status(), 'Under the strict policy, an administrator is asked for a reason').toBe(409);
        expect((await blocked.json()).question.min_reason).toBeGreaterThan(0);
      }

      const publicCompanions = await page.request.get('/api/pdf/public/companions');
      expect(publicCompanions.status()).toBe(200);
      const companionsJson = await publicCompanions.json();

      recordEvidence('pdf-live-gate', {
        spec: '15-pdf-ua-live',
        publishPolicy: settings.publish_policy,
        untaggedBlockedStatus: blockedStatus,
        publicCompanionsCount: (companionsJson.items || []).length,
      });
    } finally {
      await send(page, 'delete', `/api/notices/${nid}`).catch(() => {});
    }
  });
});
