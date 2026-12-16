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
import PublicAiAssistant from '../PublicAiAssistant.jsx';
import { GlobalSearchBar } from '../../public/PublicHomeWidgets.jsx';
import ComplaintsPublicTab from '../../public/ComplaintsPublicTab.jsx';
import CalendarPublicTab from '../../public/CalendarPublicTab.jsx';
import PayBillsPublicTab from '../../public/PayBillsPublicTab.jsx';
import { NoticesPublicTab } from '../../public/DirectoryAndNoticesPublicTabs.jsx';
import { FormsPublicTab, PagesPublicTab } from '../../public/PagesAndFormsPublicTabs.jsx';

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

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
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
    return { ok: true, status: 200, json: async () => ({}) };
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
        <AuthModal open nextUrl="/app" reason="" onClose={() => {}} />
      </main>,
    );

    expect(screen.getByRole('heading', { name: /Sign In/i })).toBeInTheDocument();
    await expectNoAxeViolations(container, 'AuthModal (Sign In)');

    // Trigger form validation / server error alert state
    fireEvent.change(screen.getByLabelText('Username'), { target: { value: 'resident1' } });
    fireEvent.change(screen.getByLabelText('Password'), { target: { value: 'wrong-pass' } });
    fireEvent.submit(screen.getByRole('button', { name: 'Sign In' }).closest('form'));

    const alert = await screen.findByRole('alert');
    expect(alert).toHaveTextContent('Invalid username or password');
    expect(screen.getByLabelText('Username')).toHaveAttribute('aria-invalid', 'true');
    expect(screen.getByLabelText('Username')).toHaveAttribute('aria-describedby', 'auth-error-msg');
    await expectNoAxeViolations(container, 'AuthModal (Error Alert)');

    // Switch to Register mode
    fireEvent.click(screen.getByRole('button', { name: /Register/i }));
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
        <GlobalSearchBar heroMode onSelectTab={() => {}} />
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

  it('ComplaintsPublicTab passes axe-core across Log Book, File a Complaint, and 311 views', async () => {
    stubPublicFetch();
    const { container } = render(
      <main>
        <h1>Complaints</h1>
        <ComplaintsPublicTab me={null} onRequireAuth={() => {}} features={{}} />
      </main>,
    );

    await waitFor(() => {
      expect(screen.getByRole('heading', { name: /Administrative & Code Complaints/i })).toBeInTheDocument();
    });
    await expectNoAxeViolations(container, 'ComplaintsPublicTab (Log Book)');

    fireEvent.click(screen.getByRole('button', { name: /File a Complaint/i }));
    await expectNoAxeViolations(container, 'ComplaintsPublicTab (File a Complaint)');

    const btn311 = screen.queryByRole('button', { name: /311 Service Request/i });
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
});
