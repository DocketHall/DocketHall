import { test, expect } from '@playwright/test';
import { attachErrorListeners, assertA11yClean } from '../fixtures/assertions.js';
import { loginAsAdmin, API_CSRF_HEADERS } from '../fixtures/auth.js';

const MINIMAL_PDF = Buffer.from(
  '%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n' +
  '2 0 obj<</Type/Pages/Count 1/Kids[3 0 R]>>endobj\n' +
  '3 0 obj<</Type/Page/MediaBox[0 0 612 792]/Parent 2 0 R>>endobj\n' +
  'xref\n0 4\n0000000000 65535 f \n0000000009 00000 n \n0000000052 00000 n \n' +
  '0000000101 00000 n \ntrailer<</Size 4/Root 1 0 R>>\nstartxref\n167\n%%EOF\n',
  'utf8',
);

test.describe('Oakridge Core Clerk & Resident Workflows + WCAG 2.1 AA', () => {
  test('1. Resident submits permit with PDF -> clerk reviews, adds inspection note, updates status', async ({ page }) => {
    const errors = attachErrorListeners(page, {
      allowedConsolePatterns: [/status of 401 \(Unauthorized\)/],
    });
    await loginAsAdmin(page);

    // Ensure at least one active permit type + use exist
    const catRes = await page.request.get('/api/permits/public/catalog');
    expect(catRes.status()).toBe(200);
    const catalog = await catRes.json();
    let useId = catalog?.uses?.[0]?.id;
    let typeId = catalog?.uses?.[0]?.permit_type_id || catalog?.types?.[0]?.id;
    if (!useId) {
      const pt = await page.request.post('/api/permits/admin/types', {
        headers: API_CSRF_HEADERS,
        data: { name: 'Zoning Permit', description: 'E2E Zoning' },
      });
      const ptJson = await pt.json();
      typeId = ptJson.id;
      const pu = await page.request.post('/api/permits/admin/uses', {
        headers: API_CSRF_HEADERS,
        data: { permit_type_id: typeId, name: 'Sheds (144 sq feet)', fee_amount: '$120.00' },
      });
      useId = (await pu.json()).id;
    }

    // Visit applicant permit page and run axe-core scan
    await page.goto('/app/permits-apply', { waitUntil: 'networkidle' });
    await assertA11yClean(page, '/app/permits-apply');

    // Submit permit application + upload PDF
    const createRes = await page.request.post('/api/permits', {
      headers: API_CSRF_HEADERS,
      data: {
        permit_type_id: typeId,
        permit_use_id: useId,
        property_address: '101 Oakridge Ln',
        applicant_name: 'Jane Resident',
        applicant_email: 'jane@example.com',
        project_description: '10x12 garden shed behind residence',
        accepted_terms: true,
      },
    });
    expect(createRes.status()).toBe(201);
    const permit = await createRes.json();

    const upRes = await page.request.post(`/api/permits/${permit.id}/documents`, {
      headers: API_CSRF_HEADERS,
      multipart: {
        title: 'Site Plan',
        doc_category: 'site_plan',
        file: { name: 'site-plan.pdf', mimeType: 'application/pdf', buffer: MINIMAL_PDF },
      },
    });
    expect(upRes.status()).toBe(201);

    // Clerk opens review queue, runs axe-core scan, adds inspection note, and advances status
    await page.goto('/app/permits-review', { waitUntil: 'networkidle' });
    await assertA11yClean(page, '/app/permits-review');

    const inspRes = await page.request.post(`/api/permits/${permit.id}/inspections`, {
      headers: API_CSRF_HEADERS,
      data: {
        inspection_type: 'Setback Check',
        scheduled_date: '2026-12-28',
        inspector_name: 'Clerk Inspector',
        notes: 'Verified 10 ft rear setback from lot line.',
        result: 'passed',
      },
    });
    expect(inspRes.status()).toBe(201);

    const statusRes = await page.request.patch(`/api/permits/${permit.id}`, {
      headers: API_CSRF_HEADERS,
      data: { status: 'approved', review_notes: 'Approved after site plan & setback check.' },
    });
    expect(statusRes.status()).toBe(200);
    expect((await statusRes.json()).status).toBe('approved');
    errors.assertClean('permit workflow');
  });

  test('2. Clerk creates agenda item -> generates PDF packet with WCAG 2.1 AA check', async ({ page }) => {
    const errors = attachErrorListeners(page, {
      allowedConsolePatterns: [/status of 401 \(Unauthorized\)/],
    });
    await loginAsAdmin(page);

    await page.goto('/app/agendas', { waitUntil: 'networkidle' });
    await assertA11yClean(page, '/app/agendas');

    const agRes = await page.request.post('/api/agendas', {
      headers: API_CSRF_HEADERS,
      data: {
        title: `Oakridge Regular Meeting ${Date.now()}`,
        body: 'City Council',
        meeting_date: '2026-12-29',
        meeting_time: '18:30',
      },
    });
    expect(agRes.status()).toBe(201);
    const agenda = await agRes.json();

    const itemRes = await page.request.post(`/api/agendas/${agenda.id}/items`, {
      headers: API_CSRF_HEADERS,
      data: {
        title: 'Approve Wildwood Park Pavilion Maintenance',
        section: 'New Business',
        description: 'Line 1: Inspect roof shingles.\n\nLine 2: Repaint picnic tables.',
      },
    });
    expect(itemRes.status()).toBe(201);

    await page.goto(`/app/agendas/${agenda.id}`, { waitUntil: 'networkidle' });
    await assertA11yClean(page, `/app/agendas/${agenda.id}`);

    const pdfRes = await page.request.get(`/api/agendas/${agenda.id}/packet.pdf`);
    expect(pdfRes.status()).toBe(200);
    const pdfBuf = await pdfRes.body();
    expect(pdfBuf.subarray(0, 5).toString('utf8')).toBe('%PDF-');
    errors.assertClean('agenda PDF workflow');
  });

  test('3. Resident checks pavilion availability and books a date without double-booking', async ({ page }) => {
    const errors = attachErrorListeners(page, {
      allowedConsolePatterns: [/status of 401 \(Unauthorized\)/],
    });
    await loginAsAdmin(page);

    // Ensure at least one active reservable facility exists
    const pubFacRes = await page.request.get('/api/calendar/public');
    expect(pubFacRes.status()).toBe(200);
    const pubCal = await pubFacRes.json();
    let facId = pubCal?.facilities?.[0]?.id;
    if (!facId) {
      const fRes = await page.request.post('/api/calendar/facilities', {
        headers: API_CSRF_HEADERS,
        data: { name: 'Wildwood Pavilion', daily_fee: '$75.00', capacity: '50', is_active: true },
      });
      expect(fRes.status()).toBe(201);
      facId = (await fRes.json()).id;
    }

    // Public resident visits /calendar and runs axe-core scan
    await page.goto('/calendar', { waitUntil: 'networkidle' });
    await assertA11yClean(page, '/calendar');

    // Pick a unique future date within the 365-day booking horizon
    const dayOffset = 30 + (Math.floor(Math.random() * 300));
    const targetDate = new Date(Date.now() + dayOffset * 86400_000).toISOString().slice(0, 10);

    const book1 = await page.request.post('/api/calendar/reservations/public', {
      headers: API_CSRF_HEADERS,
      data: {
        facility_id: facId,
        event_date: targetDate,
        rental_mode: 'full_day',
        event_title: 'Oakridge Family Picnic',
        requester_name: 'Alex Resident',
        requester_email: 'alex@example.com',
      },
    });
    expect(book1.status()).toBe(201);

    // Second booking on the same facility & date must be rejected (409 Conflict)
    const book2 = await page.request.post('/api/calendar/reservations/public', {
      headers: API_CSRF_HEADERS,
      data: {
        facility_id: facId,
        event_date: targetDate,
        rental_mode: 'full_day',
        event_title: 'Conflicting Picnic',
        requester_name: 'Sam Resident',
        requester_email: 'sam@example.com',
      },
    });
    expect(book2.status()).toBe(409);
    errors.assertClean('pavilion reservation workflow');
  });
});
