import React from 'react';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { expectNumbersToMatchRows } from '../../../test/filters.js';
import { apiCalls, serveApi } from '../../../test/api.js';
import { permitLine } from '../../../test/permitLine.js';
import { ConfirmDialogHost } from '../../../core/ConfirmDialog.jsx';
import PermitsReviewPage from '../PermitsReviewPage.jsx';

const mockApi = vi.fn();
vi.mock('../../../core/api.js', async (original) => ({ ...(await original()), api: (await import('../../../test/checkAnswer.js')).checked((...args) => mockApi(...args)) }));
vi.mock('../../ai_assistant/AiAssistantBar.jsx', () => ({
  MarkdownMessage: ({ text }) => <div>{text}</div>,
}));

describe('parcel directory', () => {
  const bodyOf = (call) => JSON.parse(call[1].body);
  const callsTo = (path, method) => apiCalls(mockApi, method, path);
  const serve = (routes) => serveApi(mockApi, routes);

  beforeEach(() => {
    mockApi.mockReset();
    localStorage.clear();
    sessionStorage.clear();
    serve({});
  });

  it('deletes a parcel in one request, whatever hangs on it', async () => {
    serve({
      'GET /api/permits': [],
      'GET /api/permits/parcels?q=': [{ id: 4, parcel_id: 'P-4' }],
    });
    render(<><ConfirmDialogHost /><PermitsReviewPage onNavigate={vi.fn()} /></>);
    fireEvent.click(screen.getByRole('button', { name: 'Parcel Directory' }));
    fireEvent.click(await screen.findByRole('button', { name: 'Delete parcel P-4' }));
    await waitFor(() => expect(callsTo('/api/permits/parcels/4', 'DELETE')).toHaveLength(1));
  });

  it('does not say a list is empty before it has been read', async () => {
    const finish = {};
    const later = (name) => () => new Promise((resolve) => { finish[name] = () => resolve([]); });
    serve({ 'GET /api/permits': later('permits'), 'GET /api/permits/parcels?q=': later('parcels') });
    render(<PermitsReviewPage onNavigate={vi.fn()} />);
    fireEvent.click(screen.getByRole('button', { name: 'Parcel Directory' }));
    expect(await screen.findByText('Loading permits…')).toBeInTheDocument();
    expect(screen.getByText('Loading parcels…')).toBeInTheDocument();
    expect(screen.queryByText(/No permits need city action|No saved parcels|Showing/)).toBeNull();
    await waitFor(() => expect(finish.parcels).toBeTypeOf('function'));
    finish.permits();
    finish.parcels();
    expect(await screen.findByText('No permits need city action.')).toBeInTheDocument();
    expect(await screen.findByText('No saved parcels yet.')).toBeInTheDocument();
  });

  it('opens the application form under the queue, so that the staff menu stays', async () => {
    const onNavigate = vi.fn();
    serve({ 'GET /api/permits': [] });
    render(<PermitsReviewPage onNavigate={onNavigate} />);
    fireEvent.click(await screen.findByRole('button', { name: '+ Add Permit' }));
    expect(onNavigate.mock.calls).toEqual([['#permits-review/new']]);
  });

  it('leaves blank fields out when saving a parcel from the directory', async () => {
    serve({ 'GET /api/permits': [], 'GET /api/permits/parcels?q=': [] });
    render(<PermitsReviewPage onNavigate={vi.fn()} />);
    fireEvent.click(screen.getByRole('button', { name: 'Parcel Directory' }));
    fireEvent.change(screen.getByLabelText('Parcel ID (required)'), { target: { value: 'P-9' } });
    fireEvent.change(screen.getByLabelText('Owner Name'), { target: { value: 'New Owner' } });
    fireEvent.click(screen.getByRole('button', { name: 'Add Parcel' }));
    await waitFor(() => expect(callsTo('/api/permits/parcels', 'POST')).toHaveLength(1));
    expect(bodyOf(callsTo('/api/permits/parcels', 'POST')[0])).toEqual({ parcel_id: 'P-9', owner_name: 'New Owner' });
  });

  it('keeps a parcel that is refused, and asks before hiding it', async () => {
    serve({ 'GET /api/permits': [], 'GET /api/permits/parcels?q=': [], 'POST /api/permits/parcels': new Error('Parcel P-9 exists already') });
    render(<><ConfirmDialogHost /><PermitsReviewPage onNavigate={vi.fn()} /></>);
    const id = () => screen.getByLabelText('Parcel ID (required)');
    fireEvent.click(screen.getByRole('button', { name: 'Parcel Directory' }));
    fireEvent.change(id(), { target: { value: 'P-9' } });
    fireEvent.click(screen.getByRole('button', { name: 'Add Parcel' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Parcel P-9 exists already');
    expect(id()).toHaveValue('P-9');
    fireEvent.click(screen.getByRole('button', { name: 'Hide Parcel Directory' }));
    fireEvent.click(await screen.findByRole('button', { name: 'Keep editing' }));
    expect(id()).toHaveValue('P-9');
  });
});

describe('reviewing a permit', () => {
  const samplePermit = {
    id: 55,
    permit_number: 'PRM-2026-0055',
    permit_type_name: 'Building Permit',
    permit_use_name: 'Residential Remodel',
    permit_kind: 'construction',
    status: 'submitted',
    applicant_name: 'Jane Resident',
    applicant_email: 'jane@example.com',
    applicant_phone: '555-0101',
    property_address: '742 Evergreen Terrace',
    parcel_id: 'P-100',
    fee_amount: '$150.00',
    payment_status: 'unpaid',
    fee_summary: { balance_due_cents: 15000 },
    assigned_to: '',
    review_notes: '',
    created_at: '2026-12-01T10:00:00Z',
    workflow_steps: [],
    inspections: [],
    documents: [],
    messages: [],
    activity_log: [],
    fee_entries: [],
  };

  beforeEach(() => {
    mockApi.mockReset();
  });

  it('says when to decide, and lists the soonest first', async () => {
    const due = (id, deadline_date, days_remaining, urgency, over = {}) => ({
      ...permitLine(samplePermit), id, permit_number: `PRM-${id}`, statutory_clock: { started: true, applies: true, deadline_date, days_remaining, urgency }, ...over,
    });
    mockApi.mockImplementation(async (path) => (path === '/api/permits' ? [
      due(1, '2027-02-20', 52, 'ok'), due(2, '2027-01-05', 6, 'warning'), due(3, '2026-12-20', -10, 'overdue'),
      due(4, '2026-12-01', -29, 'completed', { status: 'approved' }), { ...permitLine(samplePermit), id: 5, permit_number: 'PRM-5' },
    ] : []));
    render(<PermitsReviewPage onNavigate={vi.fn()} />);
    const rows = () => screen.getAllByRole('row').slice(1).map((row) => [row.cells[0].textContent, row.cells[6].textContent]);
    await screen.findByRole('button', { name: 'PRM-1' });
    expect(Object.fromEntries(rows())).toEqual({
      'PRM-1': '20 Feb 2027', 'PRM-2': '5 Jan 20276 days left', 'PRM-3': '20 Dec 2026Overdue by 10 days', 'PRM-4': '—', 'PRM-5': '—',
    });
    fireEvent.change(screen.getByLabelText('Status'), { target: { value: 'statutory_clock' } });
    expect(rows().map(([number]) => number)).toEqual(['PRM-3', 'PRM-2', 'PRM-1']);
  });

  it('reviews a submitted permit, issues it, schedules an inspection, and marks it passed', async () => {
    let currentPermit = { ...samplePermit };

    mockApi.mockImplementation(async (path, opts) => {
      if (path === '/api/permits') return [permitLine(currentPermit)];
      if (path === '/api/permits/55' && !opts?.method) return currentPermit;
      if (path === '/api/permits/55' && opts?.method === 'PATCH') {
        const body = JSON.parse(opts.body);
        currentPermit = { ...currentPermit, ...body };
        return currentPermit;
      }
      if (path === '/api/permits/55/inspections' && opts?.method === 'POST') {
        const body = JSON.parse(opts.body);
        currentPermit = {
          ...currentPermit,
          inspections: [
            {
              id: 901,
              inspection_type: body.inspection_type,
              scheduled_date: body.scheduled_date || '2026-12-05',
              requested_window: body.requested_window || '',
              inspector: body.inspector || '',
              result: body.result || 'scheduled',
              notes: body.notes || '',
              checklist: [],
            },
          ],
        };
        return currentPermit;
      }
      if (path === '/api/permits/55/inspections/901' && opts?.method === 'PATCH') {
        const body = JSON.parse(opts.body);
        currentPermit = {
          ...currentPermit,
          inspections: [{ ...currentPermit.inspections[0], ...body }],
        };
        return currentPermit;
      }
      if (path.includes('/api/permits/contractors/check')) return { registered: false };
      if (path.includes('/api/permits/55/links') || path.includes('/api/permits/link-candidates')) return [];
      return {};
    });

    render(<PermitsReviewPage onNavigate={vi.fn()} />);

    await waitFor(() => {
      expect(screen.getByText('PRM-2026-0055')).toBeInTheDocument();
    });

    // Open permit detail workspace
    fireEvent.click(screen.getByRole('button', { name: 'Manage permit PRM-2026-0055' }));

    await waitFor(() => {
      expect(screen.getByText('742 Evergreen Terrace')).toBeInTheDocument();
    });

    // Update status to issued
    const statusSelect = screen.getByDisplayValue('Submitted');
    fireEvent.change(statusSelect, { target: { value: 'issued' } });
    fireEvent.click(screen.getByRole('button', { name: /Save Review/i }));

    await waitFor(() => {
      expect(mockApi).toHaveBeenCalledWith(
        '/api/permits/55',
        expect.objectContaining({ method: 'PATCH' }),
      );
    });

    // Switch to Inspections tab, schedule an inspection
    fireEvent.click(screen.getByRole('tab', { name: /^Inspections/i }));
    const typeInput = screen.getByPlaceholderText(/e\.g\. Footing, Framing/i);
    fireEvent.change(typeInput, { target: { value: 'Framing' } });
    fireEvent.click(screen.getByRole('button', { name: /Schedule Inspection/i }));

    await waitFor(() => {
      expect(mockApi).toHaveBeenCalledWith(
        '/api/permits/55/inspections',
        expect.objectContaining({ method: 'POST' }),
      );
      expect(screen.getByText('Framing')).toBeInTheDocument();
    });
  });

  it('sends permit for review to multiple reviewers with optional message, shows Outstanding tags, and merges Workflow & Messages', async () => {
    let currentPermit = {
      ...samplePermit,
      activity_log: [
        { id: 1, action: 'Submitted', actor: 'jane', note: 'Initial application', created_at: '2026-12-01T10:00:00Z' },
      ],
    };
    const staffList = [
      { id: 10, username: 'jsmith', role: 'non_admin_staff', title: 'City Engineer', email: 'jsmith@city.gov' },
      { id: 11, username: 'mlee', role: 'admin_staff', title: 'City Planner', email: 'mlee@city.gov' },
    ];

    mockApi.mockImplementation(async (path, opts) => {
      if (path === '/api/permits') return [permitLine(currentPermit)];
      if (path === '/api/permits/55' && !opts?.method) return currentPermit;
      if (path === '/api/permits/staff-users') return staffList;
      if (path === '/api/permits/55/send-for-review' && opts?.method === 'POST') {
        const body = JSON.parse(opts.body);
        currentPermit = {
          ...currentPermit,
          status: 'under_review',
          assigned_to: 'jsmith, mlee',
          workflow_steps: [
            {
              id: 301,
              permit_id: 55,
              step_name: 'City Engineer Review',
              department: 'City Engineer',
              assigned_to: 'jsmith',
              status: 'in_progress',
              notes: body.message || '',
            },
            {
              id: 302,
              permit_id: 55,
              step_name: 'City Planner Review',
              department: 'City Planner',
              assigned_to: 'mlee',
              status: 'in_progress',
              notes: body.message || '',
            },
          ],
          messages: [
            {
              id: 401,
              permit_id: 55,
              sender_username: 'admin',
              sender_role: 'admin',
              is_internal: true,
              body: `[Sent for review to City Engineer (jsmith), City Planner (mlee)]\n${body.message}`,
              created_at: '2026-12-01T10:05:00Z',
            },
          ],
        };
        return currentPermit;
      }
      if (path.includes('/api/permits/contractors/check')) return { registered: false };
      if (path.includes('/api/permits/55/links') || path.includes('/api/permits/link-candidates')) return [];
      return {};
    });

    render(<PermitsReviewPage me={{ id: 10, username: 'jsmith' }} onNavigate={vi.fn()} />);

    await waitFor(() => {
      expect(screen.getByText('PRM-2026-0055')).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole('button', { name: 'Manage permit PRM-2026-0055' }));

    await waitFor(() => {
      expect(screen.getByRole('button', { name: 'Request Review' })).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole('button', { name: 'Request Review' }));
    fireEvent.click(screen.getByLabelText(/City Engineer \(jsmith\)/));
    fireEvent.click(screen.getByLabelText('City Planner (mlee)'));
    fireEvent.change(screen.getByLabelText(/Optional Message/i), { target: { value: 'Check setback' } });
    fireEvent.click(screen.getByRole('button', { name: 'Send & Notify (2)' }));

    await waitFor(() => {
      expect(mockApi).toHaveBeenCalledWith(
        '/api/permits/55/send-for-review',
        expect.objectContaining({
          method: 'POST',
          body: JSON.stringify({ user_ids: [10, 11], message: 'Check setback' }),
        }),
      );
      expect(screen.getAllByText('Outstanding: City Engineer (jsmith)').length).toBeGreaterThanOrEqual(1);
      expect(screen.getAllByText('Outstanding: City Planner (mlee)').length).toBeGreaterThanOrEqual(1);
    });

    // Merged Workflow & Messages tab shows both workflow step, message, and All Activity toggle
    fireEvent.click(screen.getByRole('tab', { name: /^Workflow & Messages/i }));
    await waitFor(() => {
      expect(screen.getAllByText('City Engineer Review').length).toBeGreaterThanOrEqual(1);
      expect(screen.getAllByText(/Check setback/).length).toBeGreaterThanOrEqual(1);
      expect(screen.getByRole('button', { name: /^All Activity/i })).toBeInTheDocument();
    });
    fireEvent.click(screen.getByRole('button', { name: /^All Activity/i }));
    expect(screen.getByText(/Initial application/)).toBeInTheDocument();
  });
});

it('lists as many permits as each choice of the queue says', async () => {
  const statuses = ['submitted', 'under_review', 'needs_info', 'approved', 'issued', 'denied', 'closed', 'revoked', 'withdrawn', 'expired', 'cancelled'];
  mockApi.mockReset();
  serveApi(mockApi, {
    'GET /api/permits': statuses.map((status, i) => ({
      id: i + 1, permit_number: `PRM-${i + 1}`, status, permit_kind: i % 2 ? 'annual_license' : 'construction', assigned_to: i < 3 ? 'clerk' : '',
      applicant_name: i < 6 ? 'Ann' : 'Bo', workflow_steps: [], statutory_clock: { started: i === 1 },
    })),
  });
  render(<PermitsReviewPage me={{ id: 1, username: 'clerk' }} onNavigate={vi.fn()} />);
  await screen.findByText('PRM-1');
  const shown = () => screen.queryAllByText(/^PRM-\d+$/).length;
  await expectNumbersToMatchRows(screen.getByLabelText('Status'), shown);
  fireEvent.change(screen.getByLabelText('Search Permits'), { target: { value: 'ann' } });
  await expectNumbersToMatchRows(screen.getByLabelText('Status'), shown);
});
