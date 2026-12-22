import React from 'react';
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { apiCalls, serveApi } from '../../../test/api.js';
import PermitDetailWorkspace from '../PermitDetailWorkspace.jsx';

const mockApi = vi.fn();
vi.mock('../../../core/api.js', async (original) => ({ ...(await original()), api: (...args) => mockApi(...args) }));
vi.mock('../../../core/TermTip.jsx', () => ({
  default: ({ term }) => <span>{term}</span>,
}));

const fail = (status, message) => Object.assign(new Error(message), { status });
const bodyOf = (call) => JSON.parse(call[1].body);
const callsTo = (path, method) => apiCalls(mockApi, method, path);
const serve = (routes) => serveApi(mockApi, routes);
const permit = {
  id: 42,
  permit_number: 'PRM-2026-0042',
  permit_type_name: 'Fence Permit',
  permit_use_name: 'Fence',
  status: 'submitted',
  payment_status: 'unpaid',
  fee_amount: '$120.00',
  applicant_name: 'Jane Resident',
  property_address: '10 Oak St',
  contractor_id: 7,
  contractor_name: 'North Builders',
  contractor_license: 'GC-1',
  fee_summary: { fees_assessed_cents: 12000, payments_cents: 8000, balance_due_cents: 4000 },
  created_at: '2026-12-01T12:00:00Z',
};

beforeEach(() => {
  mockApi.mockReset();
  localStorage.clear();
  sessionStorage.clear();
  serve({});
});

describe('online payment', () => {
  it('is shown on the applicant pay button and refreshed after an online payment', async () => {
    const paid = { ...permit, fee_summary: { fees_assessed_cents: 12000, balance_due_cents: 0 } };
    serve({ 'GET /api/payments/config': { enabled: true }, 'GET /api/permits/42': paid });
    const onUpdated = vi.fn();
    render(<PermitDetailWorkspace permit={permit} onUpdated={onUpdated} onBack={vi.fn()} />);
    expect(await screen.findByRole('button', { name: 'Pay Fee Online ($40.00)' })).toBeInTheDocument();
    act(() => { window.dispatchEvent(new CustomEvent('dockethall:payment-verified')); });
    await waitFor(() => expect(onUpdated).toHaveBeenCalledWith(paid));
  });
});

describe('permit workspace', () => {
  const show = (p, onUpdated = vi.fn()) => <PermitDetailWorkspace permit={p} isManager onUpdated={onUpdated} onBack={vi.fn()} />;

  it('keeps unsaved edits when another action refreshes the same permit', async () => {
    const { rerender } = render(show(permit));
    fireEvent.change(screen.getByLabelText('Review Notes (visible to applicant)'), { target: { value: 'Typed, not saved' } });
    rerender(show({ ...permit, payment_status: 'paid' }));
    expect(screen.getByLabelText('Review Notes (visible to applicant)')).toHaveValue('Typed, not saved');
    expect(screen.getByLabelText('Payment Status')).toHaveValue('paid');
    rerender(show({ ...permit, id: 43, review_notes: 'Other permit' }));
    expect(screen.getByLabelText('Review Notes (visible to applicant)')).toHaveValue('Other permit');
    await act(async () => {});
  });

  it('sends only the fields that were changed', async () => {
    serve({ 'PATCH /api/permits/42': permit });
    render(show(permit));
    fireEvent.change(screen.getByLabelText('Status'), { target: { value: 'under_review' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save Review' }));
    await waitFor(() => expect(callsTo('/api/permits/42', 'PATCH')).toHaveLength(1));
    expect(bodyOf(callsTo('/api/permits/42', 'PATCH')[0])).toEqual({ status: 'under_review' });

    fireEvent.click(screen.getByRole('button', { name: 'Edit Details' }));
    fireEvent.change(screen.getByLabelText('Phone'), { target: { value: '555-0100' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save Details' }));
    await waitFor(() => expect(callsTo('/api/permits/42', 'PATCH')).toHaveLength(2));
    expect(bodyOf(callsTo('/api/permits/42', 'PATCH')[1])).toEqual({ applicant_phone: '555-0100' });
  });

  it('labels each checklist control with its item', async () => {
    const inspections = [{ id: 1, inspection_type: 'Framing', result: 'scheduled', checklist: [{ item: 'Ties', status: 'pending' }] }];
    render(show({ ...permit, inspections }));
    fireEvent.click(screen.getByRole('tab', { name: /Inspections/ }));
    fireEvent.click(screen.getByRole('button', { name: /Checklist/ }));
    expect(screen.getByLabelText('Status of Ties')).toBeInTheDocument();
    expect(screen.getByLabelText('Result of Framing')).toBeInTheDocument();
    await act(async () => {});
  });

  it('offers a refund, not removal, for a recorded payment', async () => {
    const fee_entries = [{ id: 5, entry_type: 'payment', description: 'Check', amount_cents: 8000, status: 'paid' }];
    render(show({ ...permit, fee_entries }));
    fireEvent.click(screen.getByRole('tab', { name: /Fees/ }));
    expect(screen.queryByRole('button', { name: 'Remove ledger entry Check' })).toBeNull();
    expect(screen.getByRole('option', { name: 'Payment Refund / Correction' })).toBeInTheDocument();
    await act(async () => {});
  });

  it('reports the documents that failed to upload', async () => {
    let n = 0;
    serve({ 'POST /api/permits/42/documents': () => { n += 1; if (n === 1) throw fail(400, 'File type not allowed'); return permit; } });
    const { container } = render(show(permit));
    fireEvent.click(screen.getByRole('tab', { name: /Documents/ }));
    const files = [new File(['x'], 'bad.exe'), new File(['y'], 'plan.pdf')];
    fireEvent.change(container.querySelector('input[type=file][multiple]'), { target: { files } });
    expect(await screen.findByRole('alert')).toHaveTextContent('bad.exe: File type not allowed');
    expect(n).toBe(2);
  });
});

describe('paying the balance due', () => {
  beforeEach(() => {
    mockApi.mockReset();
  });

  const basePermit = {
    id: 42,
    permit_number: 'PRM-2026-0042',
    permit_type_name: 'Fence Permit',
    status: 'issued',
    payment_status: 'unpaid',
    fee_amount: '$120.00',
    applicant_name: 'Jane Resident',
    applicant_email: 'jane@example.com',
    property_address: '10 Oak St',
    requires_as_built: true,
    as_built_status: 'under_review',
    fee_summary: {
      fees_assessed_cents: 12000,
      payments_cents: 0,
      waivers_cents: 0,
      balance_due_cents: 12000,
    },
    workflow_steps: [],
    messages: [],
    activity_log: [],
    documents: [],
    inspections: [],
    watchers: [],
  };

  it('makes Balance Due clickable for CPTeller in resident view and hides Approve As-Built', async () => {
    mockApi.mockImplementation(async (url) => {
      if (url === '/api/permits/public/catalog') {
        return { settings: { payment_url: 'https://secure.cpteller.com/terminal/portal/?op=DEMO_PORTAL_OP' } };
      }
      if (url === '/api/payments/config') {
        return { enabled: false, external_payment_url: 'https://secure.cpteller.com/terminal/portal/?op=DEMO_PORTAL_OP' };
      }
      return {};
    });

    render(<PermitDetailWorkspace permit={basePermit} isManager={false} onUpdated={vi.fn()} onBack={vi.fn()} />);

    const balanceLink = await screen.findByRole('link', { name: /Balance Due:.*\$120\.00/i });
    expect(balanceLink.getAttribute('href')).toContain('Account=%7EPRM-2026-0042');
    expect(balanceLink.getAttribute('href')).toContain('Comments=PRM-2026-0042');
    expect(balanceLink.getAttribute('href')).toContain('Amount=120.00');
    expect(screen.queryByRole('button', { name: 'Approve As-Built' })).toBeNull();
  });

  it('triggers Stripe Checkout from Balance Due when Stripe is enabled', async () => {
    mockApi.mockImplementation(async (url, opts) => {
      if (url === '/api/permits/public/catalog') return { settings: {} };
      if (url === '/api/payments/config') return { enabled: true };
      if (url === '/api/payments/checkout' && opts?.method === 'POST') return { checkout_url: '' };
      return {};
    });

    render(<PermitDetailWorkspace permit={basePermit} isManager={false} onUpdated={vi.fn()} onBack={vi.fn()} />);

    const payBtn = await screen.findByRole('button', { name: /Balance Due:.*Pay Now/i });
    fireEvent.click(payBtn);

    await waitFor(() => {
      expect(mockApi).toHaveBeenCalledWith(
        '/api/payments/checkout',
        expect.objectContaining({
          method: 'POST',
          body: JSON.stringify({ item_type: 'permit', item_id: 42 }),
        }),
      );
    });
  });
});
