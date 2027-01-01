/*
 * Copyright 2026 Ryan Hankins
 * Licensed under GNU AGPLv3 or later.
 */

import React from 'react';
import axe from 'axe-core';
import { afterEach, beforeAll, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import AuthModal from '../../public/AuthModal.jsx';
import ModalDialog from '../ModalDialog.jsx';
import PublicAiAssistant from '../../modules/ai_assistant/PublicAiAssistant.jsx';
import { ToastProvider } from '../toast.jsx';
import UsersPage from '../../admin/users/UsersPage.jsx';
import PdfAccessibilityPage from '../../admin/pdfAccessibility/PdfAccessibilityPage.jsx';
import GeneralPrefsPage from '../../admin/preferences/GeneralPrefsPage.jsx';
import RichTextEditor from '../RichTextEditor.jsx';
import { GlobalSearchBar } from '../../public/PublicHomeWidgets.jsx';
import ComplaintsPublicTab from '../../modules/complaints/ComplaintsPublicTab.jsx';
import CalendarPublicTab from '../../modules/calendar/CalendarPublicTab.jsx';
import PayBillsPublicTab from '../../public/PayBillsPublicTab.jsx';
import NoticesPublicTab from '../../modules/communications/notices/NoticesPublicTab.jsx';
import { FormsPublicTab, PagesPublicTab } from '../../modules/communications/PagesAndFormsPublicTabs.jsx';

beforeAll(() => {
  if (typeof HTMLDialogElement !== 'undefined') {
    if (!HTMLDialogElement.prototype.showModal) {
      HTMLDialogElement.prototype.showModal = function showModal() {
        this.setAttribute('open', '');
      };
    }
    if (!HTMLDialogElement.prototype.close) {
      HTMLDialogElement.prototype.close = function close() {
        this.removeAttribute('open');
      };
    }
  }
});

// Addresses a page asked for that its test does not answer: the page was audited without that data.
let unanswered = [];

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  const missed = unanswered;
  unanswered = [];
  expect(missed, 'requests this test does not answer').toEqual([]);
});

async function expectNoAxeViolations(container, label = 'component') {
  const results = await axe.run(container, {
    runOnly: {
      type: 'tag',
      values: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa'],
    },
    rules: {
      // jsdom does not compute layout or external CSS stylesheets for contrast checks;
      // contrast ratios are verified via theme unit tests and live Chrome audits.
      'color-contrast': { enabled: false },
    },
  });
  const summary = results.violations.map((v) => ({
    id: v.id,
    impact: v.impact,
    help: v.help,
    nodes: v.nodes.map((n) => n.html.slice(0, 140)),
  }));
  expect(summary, `axe-core WCAG 2.2 AA violations in ${label}`).toEqual([]);
}

function stubPublicFetch(overrides = {}) {
  const fn = vi.fn(async (input) => {
    const url = typeof input === 'string' ? input : String(input?.url || '');
    for (const [pattern, payload] of Object.entries(overrides)) {
      if (url.includes(pattern)) {
        if (typeof payload === 'function') return payload(url);
        return { ok: true, status: 200, json: async () => payload };
      }
    }
    if (url.includes('/api/auth/o365/status')) {
      return { ok: true, status: 200, json: async () => ({ enabled: false }) };
    }
    if (url.includes('/api/ai/public/status')) {
      return { ok: true, status: 200, json: async () => ({ enabled: true, configured: true }) };
    }
    if (url.includes('/api/complaints/public-log')) {
      return {
        ok: true,
        status: 200,
        json: async () => ({
          categories: ['Noise', 'Pothole', 'Streetlight'],
          items: [
            {
              id: 1,
              complaint_number: 'CMP-2026-001',
              category: 'Pothole',
              subject: 'Pothole on Main St',
              location: '100 Main St',
              status: 'open',
              created_at: '2026-06-01T12:00:00Z',
            },
          ],
        }),
      };
    }
    if (url.includes('/api/calendar/facilities/public/1/price')) {
      return { ok: true, status: 200, json: async () => ({ total_cents: 5000, total_text: '$50.00', detail: '' }) };
    }
    if (url.includes('/api/calendar/public')) {
      const now = new Date();
      const ym = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}`;
      return {
        ok: true,
        status: 200,
        json: async () => ({
          items: [
            {
              uid: 'meeting-1',
              kind: 'meeting',
              title: 'City Council Regular Meeting',
              event_date: `${ym}-08`,
              start_time: '18:30',
              location: 'City Hall',
              category: 'meeting',
            },
          ],
          facilities: [
            {
              id: 1,
              name: 'Community Pavilion',
              capacity: 75,
              daily_fee: '$50',
              hourly_fee: '$20',
              description: 'Covered park pavilion',
            },
          ],
          booked_slots: [],
        }),
      };
    }
    if (url.includes('/api/notices/public')) {
      return {
        ok: true,
        status: 200,
        json: async () => [
          {
            id: 1,
            category: 'news',
            title: 'Summer Street Sweeping Schedule',
            summary: 'Sweeping begins Monday morning.',
            body: 'Crews will sweep residential streets starting at 7:00 AM.',
            publish_at: '2026-06-01T12:00:00Z',
          },
        ],
      };
    }
    if (url.includes('/api/forms/public')) {
      return {
        ok: true,
        status: 200,
        json: async () => [
          {
            id: 1,
            form_kind: 'form',
            title: 'House Watch Request',
            description: 'Notify police while away',
            allow_anonymous: false,
            fields: [],
          },
          {
            id: 2,
            form_kind: 'poll',
            title: 'Preferred Park Movie Night',
            description: 'Pick your favorite evening',
            allow_anonymous: true,
            fields: [],
          },
        ],
      };
    }
    if (url.includes('/api/pages/public')) {
      return {
        ok: true,
        status: 200,
        json: async () => ({
          pages: [{ id: 1, slug: 'trash', category: 'Services', title: 'Trash & Recycling', body: 'Pickup is every Tuesday.' }],
          quick_links: [{ id: 1, label: 'Property Tax Information', url: '/tax-info', description: 'County tax portal' }],
        }),
      };
    }
    const other = {
      '/api/auth/sso-providers': { o365_enabled: false },
      '/api/complaints/settings': { code_citation: '', privacy_statute: '', max_compliance_days: 60, ordinance_presets: ['Noise'] },
      '/api/calendar/spots/public': { periods: [] },
      '/api/calendar/programs/public': [],
      '/api/payments/config': { enabled: false, currency: 'usd', external_payment_url: '' },
      '/api/pdf/public/companions': { items: [], updating: [] },
    }[url.split('?')[0]];
    if (other) return { ok: true, status: 200, json: async () => other };
    unanswered.push(url);
    return { ok: false, status: 404, json: async () => ({ detail: 'Not found' }) };
  });
  vi.stubGlobal('fetch', fn);
  return fn;
}

describe('axe-core WCAG 2.2 AA automated audit', () => {
  it('AuthModal passes axe-core in Sign In, Register, and Error Alert states', async () => {
    stubPublicFetch({
      '/api/login': () => ({
        ok: false,
        status: 401,
        json: async () => ({ detail: 'Invalid username or password' }),
      }),
    });

    const { container } = render(
      <main>
        <AuthModal nextUrl="/app" reason="" onClose={() => {}} />
      </main>,
    );

    expect(screen.getByRole('heading', { name: /Sign In/i })).toBeInTheDocument();
    await expectNoAxeViolations(container, 'AuthModal (Sign In)');

    // Trigger form validation / server error alert state
    fireEvent.change(screen.getByLabelText(/^Email or Username/), { target: { value: 'resident1' } });
    fireEvent.change(screen.getByLabelText(/^Password/), { target: { value: 'wrong-pass' } });
    fireEvent.submit(screen.getByRole('button', { name: 'Sign In' }).closest('form'));

    const alert = await screen.findByRole('alert');
    expect(alert).toHaveTextContent('Invalid username or password');
    // The fields are marked in an effect that runs after the message appears.
    await waitFor(() => expect(screen.getByLabelText(/^Email or Username/)).toHaveAttribute('aria-invalid', 'true'));
    expect(screen.getByLabelText(/^Email or Username/)).toHaveAccessibleDescription('Invalid username or password');
    await expectNoAxeViolations(container, 'AuthModal (Error Alert)');

    // Switch to Register mode
    fireEvent.click(screen.getByRole('button', { name: /Create an account/i }));
    await waitFor(() => {
      expect(screen.getByRole('heading', { name: /Create.*Account/i })).toBeInTheDocument();
    });
    await expectNoAxeViolations(container, 'AuthModal (Register)');
  });

  it('ModalDialog passes axe-core with labeled heading and form controls', async () => {
    const { container } = render(
      <ModalDialog ariaLabelledBy="sample-dialog-title" onClose={() => {}}>
        <h2 id="sample-dialog-title">Confirm Submission</h2>
        <label htmlFor="sample-note">Reason</label>
        <input id="sample-note" type="text" />
        <button type="button">Submit</button>
      </ModalDialog>,
    );
    await expectNoAxeViolations(container, 'ModalDialog');
  });

  it('GlobalSearchBar passes axe-core including short-query live status', async () => {
    const { container } = render(
      <main>
        <GlobalSearchBar onSelectTab={() => {}} />
      </main>,
    );
    fireEvent.click(screen.getByRole('button', { name: /Search/i }));
    expect(screen.getByRole('status')).toHaveTextContent(/at least 2 characters/i);
    await expectNoAxeViolations(container, 'GlobalSearchBar');
  });

  it('PublicAiAssistant embedded mode passes axe-core', async () => {
    stubPublicFetch();
    const { container } = render(
      <main>
        <h1>Ask City Hall</h1>
        <PublicAiAssistant activeTab="assistant" embedded />
      </main>,
    );
    await screen.findByLabelText('Ask a question about city services');
    await expectNoAxeViolations(container, 'PublicAiAssistant (embedded)');
  });

  it('ComplaintsPublicTab passes axe-core across Log Book, File a Code Complaint, and 311 views', async () => {
    stubPublicFetch();
    const { container } = render(
      <main>
        <h1>Report an Issue</h1>
        <ComplaintsPublicTab me={null} onRequireAuth={() => {}} features={{}} initialItemId="log" />
      </main>,
    );

    await waitFor(() => {
      expect(screen.getByText(/Ask the city to fix something/i)).toBeInTheDocument();
    });
    await expectNoAxeViolations(container, 'ComplaintsPublicTab (Log Book)');

    fireEvent.click(screen.getByRole('button', { name: /File a Code Complaint/i }));
    await expectNoAxeViolations(container, 'ComplaintsPublicTab (File a Code Complaint)');

    const btn311 = screen.queryByRole('button', { name: /Request a City Service/i });
    if (btn311) {
      fireEvent.click(btn311);
      await expectNoAxeViolations(container, 'ComplaintsPublicTab (311)');
    }
  });

  it('CalendarPublicTab passes axe-core across Calendar and Reserve Facility views', async () => {
    stubPublicFetch();
    const { container } = render(
      <main>
        <h1>City Calendar &amp; Facility Reservations</h1>
        <CalendarPublicTab features={{}} />
      </main>,
    );

    await screen.findByText('City Council Regular Meeting');
    await expectNoAxeViolations(container, 'CalendarPublicTab (Events)');

    const reserveBtn = screen.queryByRole('button', { name: /Reserve/i });
    if (reserveBtn) {
      fireEvent.click(reserveBtn);
      await expectNoAxeViolations(container, 'CalendarPublicTab (Reserve)');
    }
  });

  it('NoticesPublicTab, FormsPublicTab, PagesPublicTab, and PayBillsPublicTab pass axe-core', async () => {
    stubPublicFetch();

    const notices = render(
      <main>
        <h1>News, Notices, Bids &amp; Jobs</h1>
        <NoticesPublicTab features={{}} />
      </main>,
    );
    await screen.findByText('Summer Street Sweeping Schedule');
    await expectNoAxeViolations(notices.container, 'NoticesPublicTab');
    cleanup();

    const forms = render(
      <main>
        <h1>Forms &amp; Opinion Polls</h1>
        <FormsPublicTab />
      </main>,
    );
    await screen.findByText('House Watch Request');
    await expectNoAxeViolations(forms.container, 'FormsPublicTab');
    cleanup();

    const pages = render(
      <main>
        <h1>City Info Pages &amp; Quick Links</h1>
        <PagesPublicTab />
      </main>,
    );
    await screen.findByText('Trash & Recycling');
    await expectNoAxeViolations(pages.container, 'PagesPublicTab');
    cleanup();

    const pay = render(
      <main>
        <h1>Pay Bills</h1>
        <PayBillsPublicTab />
      </main>,
    );
    await expectNoAxeViolations(pay.container, 'PayBillsPublicTab');
  });

  it('Empty states and form error states pass axe-core with aria-invalid linkage', async () => {
    stubPublicFetch({
      '/api/complaints/public-log': { categories: [], items: [] },
      '/api/complaints/public-lookup': () => ({
        ok: false,
        status: 404,
        json: async () => ({ detail: 'Complaint not found' }),
      }),
      '/api/notices/public': [],
      '/api/forms/public': [],
    });

    const comp = render(
      <main>
        <h1>Report an Issue</h1>
        <ComplaintsPublicTab me={null} onRequireAuth={() => {}} features={{}} initialItemId="log" />
      </main>,
    );
    await screen.findByText(/No complaints in the public log/i);
    await expectNoAxeViolations(comp.container, 'ComplaintsPublicTab (empty state)');

    const trackInput = screen.getByLabelText(/^Track complaint by number/);
    fireEvent.change(trackInput, { target: { value: 'COM-9999-0001' } });
    fireEvent.submit(trackInput.closest('form'));
    const errAlert = await screen.findByRole('alert');
    expect(errAlert).toHaveTextContent(/Complaint not found/i);
    expect(trackInput).toHaveAttribute('aria-invalid', 'true');
    expect(trackInput).toHaveAccessibleDescription(/Complaint not found/);
    await expectNoAxeViolations(comp.container, 'ComplaintsPublicTab (lookup error state)');
    cleanup();

    const emptyNotices = render(
      <main>
        <h1>News &amp; Notices</h1>
        <NoticesPublicTab features={{}} />
      </main>,
    );
    await screen.findByText(/No active notices/i);
    await expectNoAxeViolations(emptyNotices.container, 'NoticesPublicTab (empty state)');
    cleanup();

    const emptyForms = render(
      <main>
        <h1>Forms &amp; Polls</h1>
        <FormsPublicTab />
      </main>,
    );
    await screen.findByText(/No active forms/i);
    await expectNoAxeViolations(emptyForms.container, 'FormsPublicTab (empty state)');
  });

  it('Staff UsersPage passes axe-core in Directory and Add User tabs', async () => {
    stubPublicFetch({
      '/api/users': [
        {
          id: 1,
          username: 'admin',
          email: 'admin@city.example',
          title: 'City Clerk',
          role: 'admin',
          is_active: true,
          permissions: ['*'],
          last_login_at: '2026-06-01T12:00:00Z',
        },
      ],
    });

    const { container } = render(
      <ToastProvider>
        <main>
          <UsersPage me={{ id: 1, username: 'admin', role: 'admin', permissions: ['*'] }} permissionsCatalog={[]} />
        </main>
      </ToastProvider>,
    );
    await screen.findByText('admin@city.example');
    await expectNoAxeViolations(container, 'UsersPage (Directory)');

    fireEvent.click(screen.getByRole('tab', { name: /Add User/i }));
    await expectNoAxeViolations(container, 'UsersPage (Add User)');
  });

  it('Staff PdfAccessibilityPage passes axe-core in Audit and Upload tabs', async () => {
    stubPublicFetch({
      '/api/pdf/audit': {
        summary: {
          total: 1, scanned: 1, total_available: 60, next_offset: 1, has_more: true, needs_review: 0, human_reviewed: 0, needs_attention: 0, non_compliant: 1,
          average_score: 40, active_needing_attention: 1, companions_approved: 0, companions_stale: 0, archived_exempt: 0, open_requests: 2,
        },
        items: [{
          source_type: 'record', source_id: 1, module: 'Records', title: 'Budget summary', filename: 'budget.pdf', is_pdf: true, summary: 'Non-Compliant', score: 40,
          triage_status: 'active', exempt_reason: '', companion_status: 'draft', is_finalized: false, has_original: true, human_review: null,
          checks: [{ id: 'title', label: 'Document Title', status: 'fail', detail: 'Missing' }],
        }],
        warnings: ['Add the accessibility contact.'],
      },
    });
    const { container } = render(
      <ToastProvider>
        <main>
          <PdfAccessibilityPage canManageSettings />
        </main>
      </ToastProvider>,
    );
    expect(await screen.findByRole('button', { name: 'Web version: Budget summary' })).toBeInTheDocument();
    await expectNoAxeViolations(container, 'PdfAccessibilityPage (Audit)');

    fireEvent.click(screen.getByRole('tab', { name: 'Check a File' }));
    expect(screen.getByLabelText(/^PDF File/)).toBeInTheDocument();
    await expectNoAxeViolations(container, 'PdfAccessibilityPage (Upload)');
  });

  it('Staff GeneralPrefsPage passes axe-core across Identity, Homepage, and Theme tabs', async () => {
    stubPublicFetch({
      '/api/modules/public': { enabled: [], features: {}, pages: [] },
      '/api/branding': {
        city_title: 'Oakridge', footer_text: 'City Hall', city_timezone: '', city_timezone_effective: 'America/Chicago', has_city_logo: true, has_hero_image: true,
        alert_enabled: true, alert_level: 'danger', alert_title: 'Water main break', alert_message: 'Boil water', home_heading: 'Welcome', home_hidden_cards: [],
        theme_primary: '#1e3a5f', theme_secondary: '#2d5a87', theme_tint: '#e8f0f8', theme_bg: '#f5f7fa', theme_surface: '#ffffff', theme_header_bg: '#1e3a5f',
      },
    });
    const { container } = render(
      <ToastProvider>
        <main>
          <GeneralPrefsPage />
        </main>
      </ToastProvider>,
    );
    expect(await screen.findByDisplayValue('Oakridge')).toBeInTheDocument();
    await expectNoAxeViolations(container, 'GeneralPrefsPage (Identity)');

    fireEvent.click(screen.getByRole('tab', { name: /Homepage/i }));
    await expectNoAxeViolations(container, 'GeneralPrefsPage (Homepage)');

    fireEvent.click(screen.getByRole('tab', { name: /Theme/i }));
    await expectNoAxeViolations(container, 'GeneralPrefsPage (Theme)');
  });

  it('RichTextEditor passes axe-core with labeled toolbar and editor area', async () => {
    const { container } = render(
      <ToastProvider>
        <main>
          <h1>Editor Test</h1>
          <RichTextEditor label="Agenda Item Body" value="<p>Initial text</p>" onChange={() => {}} />
        </main>
      </ToastProvider>,
    );
    await expectNoAxeViolations(container, 'RichTextEditor');
  });
});
