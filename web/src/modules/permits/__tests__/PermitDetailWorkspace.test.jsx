import React, { useState } from 'react';
import { act, cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { apiCalls, sentBodies, serveApi } from '../../../test/api.js';
import { ConfirmDialogHost } from '../../../core/ConfirmDialog.jsx';
import { PERMIT_PREFILL_STORAGE_KEY } from '../../../core/api.js';
import { ToastProvider } from '../../../core/toast.jsx';
import { hasUnsavedChanges } from '../../../core/unsavedChanges.js';
import PermitDetailWorkspace from '../PermitDetailWorkspace.jsx';

const mockApi = vi.fn();
vi.mock('../../../core/api.js', async (original) => ({ ...(await original()), api: (...args) => mockApi(...args) }));
vi.mock('../TermTip.jsx', () => ({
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

describe('other ways to pay', () => {
  const show = async (p) => {
    serve({
      'GET /api/payments/config': { enabled: true },
      'GET /api/permits/public/catalog': { settings: { payment_instructions: ' Mail checks to 1 Elm St. ' } },
    });
    render(<PermitDetailWorkspace permit={p} onUpdated={vi.fn()} onBack={vi.fn()} />);
    await act(async () => {});
  };

  it('are shown beside the card payment button, which can fail', async () => {
    await show(permit);
    expect(screen.getByRole('button', { name: 'Pay Fee Online ($40.00)' })).toBeInTheDocument();
    const other = screen.getByText('Other ways to pay:').parentElement;
    expect(other).toHaveTextContent('by check or in person at City Hall. Give your permit number, PRM-2026-0042.');
    expect(other).toHaveTextContent('Mail checks to 1 Elm St.');
  });

  it('are left out when nothing is owed', async () => {
    await show({ ...permit, fee_summary: { fees_assessed_cents: 12000, balance_due_cents: 0 } });
    expect(screen.queryByText('Other ways to pay:')).toBeNull();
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

  it('counts an edit as unsaved wherever it was made, and nothing before that', async () => {
    window.history.replaceState(null, '', '/app/permits/42');
    render(show(permit));
    await act(async () => {});
    expect(hasUnsavedChanges()).toBe(false);
    fireEvent.change(screen.getByLabelText('Review Notes (visible to applicant)'), { target: { value: 'Typed' } });
    expect(hasUnsavedChanges()).toBe(true);
    fireEvent.click(screen.getByRole('tab', { name: /Fees/ }));
    expect(hasUnsavedChanges('/app/users')).toBe(true);
    await act(async () => {});
  });

  it('shows a status and a payment status that staff cannot choose, while the permit has them', async () => {
    const { rerender } = render(show({ ...permit, status: 'revoked', payment_status: 'refunded' }));
    expect(screen.getByLabelText('Status')).toHaveValue('revoked');
    expect(screen.getByLabelText('Payment Status')).toHaveValue('refunded');
    rerender(show({ ...permit, id: 43 }));
    expect(screen.queryByRole('option', { name: 'Revoked' })).not.toBeInTheDocument();
    expect(screen.queryByRole('option', { name: 'Refunded' })).not.toBeInTheDocument();
    await act(async () => {});
  });

  it('lets staff record an application as withdrawn', async () => {
    render(show(permit));
    expect(screen.getByRole('option', { name: 'Withdrawn' })).toBeInTheDocument();
    cleanup();
    render(show({ ...permit, status: 'denied' }));
    expect(screen.queryByRole('option', { name: 'Withdrawn' })).not.toBeInTheDocument();
    await act(async () => {});
  });

  it('offers Paid only while the permit is already paid', async () => {
    const { rerender } = render(show(permit));
    expect(screen.queryByRole('option', { name: 'Paid' })).not.toBeInTheDocument();
    expect(screen.getByRole('option', { name: 'Waived' })).toBeInTheDocument();
    rerender(show({ ...permit, id: 43, payment_status: 'paid' }));
    expect(screen.getByRole('option', { name: 'Paid' })).toBeInTheDocument();
    expect(screen.getByLabelText('Payment Status')).toHaveValue('paid');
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

    render(<><ConfirmDialogHost /><PermitDetailWorkspace permit={basePermit} isManager={false} onUpdated={vi.fn()} onBack={vi.fn()} /></>);

    const payBtn = await screen.findByRole('button', { name: /Balance Due:.*Pay Now/i });
    fireEvent.click(payBtn);
    expect(await screen.findByRole('dialog')).toHaveTextContent('pay $120.00 for permit PRM-2026-0042');
    fireEvent.click(await screen.findByRole('button', { name: 'Continue to payment' }));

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

describe('staff actions', () => {
  const PERMIT = '/api/permits/42';
  const settled = { ...permit, contractor_id: null, contractor_name: '', contractor_license: '', fee_amount: '', fee_summary: { fees_assessed_cents: 0, balance_due_cents: 0 } };
  const issued = { ...settled, status: 'issued', certificate_of_occupancy: 'needs_reason' };
  const certified = { ...issued, certificate_of_occupancy: 'passed' };
  const staff = [
    { id: 1, username: 'pat', role: 'admin_staff', title: 'City Engineer', email: 'pat@example.com', can_manage_permits: true },
    { id: 2, username: 'sam', role: 'non_admin_staff', title: '', email: '', can_manage_permits: false },
    { id: 3, username: 'lee', role: 'admin_staff', title: 'Planner', email: 'lee@example.com', can_manage_permits: true },
  ];

  /** Shows the page as the permit list does: the saved permit replaces the one on screen. */
  function Page({ initial, isManager }) {
    const [current, setCurrent] = useState(initial);
    return <PermitDetailWorkspace permit={current} isManager={isManager} onUpdated={setCurrent} onBack={() => {}} />;
  }
  const show = async (initial, routes = {}, isManager = true) => {
    serve({ '/api/permits/staff-users': staff, ...routes });
    render(<ToastProvider><Page initial={initial} isManager={isManager} /></ToastProvider>);
    await act(async () => {});
  };
  const patched = (from) => (o) => ({ ...from, ...JSON.parse(o.body) });
  const message = (text) => waitFor(() => expect(document.getElementById('toast-container')).toHaveTextContent(text));
  const type = (label, value) => fireEvent.change(screen.getByLabelText(label), { target: { value } });
  const click = (name) => fireEvent.click(screen.getByRole('button', { name }));
  const check = (name) => fireEvent.click(screen.getByRole('checkbox', { name }));
  const answer = async (name) => fireEvent.click(within(await screen.findByRole('dialog')).getByRole('button', { name }));
  const cancelled = async () => { await answer('Cancel'); await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull()); };
  const saveReview = () => screen.getByRole('button', { name: 'Save Review' });
  const blocked = (button) => expect(button).toHaveAttribute('aria-disabled', 'true');
  const ready = (button) => expect(button).not.toHaveAttribute('aria-disabled');

  it('are not offered to applicants', async () => {
    await show({ ...issued, parcel_verified: false, as_built_status: 'under_review', inspections: [{ id: 1, inspection_type: 'Final', result: 'passed' }] }, {}, false);
    for (const name of ['Request Review', 'Edit Details', 'Save Review', 'Save Watchers', 'Confirm Property', 'Approve As-Built', 'Request Revisions', 'Mark Permit Closed']) {
      expect(screen.queryByRole('button', { name })).toBeNull();
    }
    expect(apiCalls(mockApi, 'GET', '/api/permits/staff-users')).toHaveLength(0);
  });

  describe('requesting a review', () => {
    it('sends the permit to the chosen staff', async () => {
      await show(permit, { [`POST ${PERMIT}/send-for-review`]: { ...permit, status: 'under_review' } });
      click('Request Review');
      blocked(screen.getByRole('button', { name: 'Send & Notify' }));
      check('City Engineer (pat)');
      check('Planner (lee)');
      type(/^Optional Message/, ' Check the driveway ');
      click('Send & Notify (2)');
      await message('Permit sent for review');
      expect(sentBodies(mockApi, 'POST', `${PERMIT}/send-for-review`)).toEqual([{ user_ids: [1, 3], message: 'Check the driveway' }]);
      expect(screen.queryByText('Send Permit for Staff Review')).toBeNull();
      await waitFor(() => expect(screen.getByLabelText('Status')).toHaveValue('under_review'));
    });

    it('warns about staff who cannot open permits', async () => {
      await show(permit);
      click('Request Review');
      check(/^sam \(non_admin_staff\)/);
      expect(screen.getByRole('alert')).toHaveTextContent('sam does not have the permission Review Permits & Manage Permit Catalog and');
    });

    it('keeps the message when it is refused', async () => {
      await show(permit, { [`POST ${PERMIT}/send-for-review`]: fail(404, 'Target staff user 1 not found') });
      click('Request Review');
      check('City Engineer (pat)');
      type(/^Optional Message/, 'Check the driveway');
      click('Send & Notify');
      expect(await screen.findByRole('alert')).toHaveTextContent('Target staff user 1 not found');
      expect(screen.getByLabelText(/^Optional Message/)).toHaveValue('Check the driveway');
      expect(screen.getByRole('checkbox', { name: 'City Engineer (pat)' })).toBeChecked();
    });
  });

  describe('issuing', () => {
    const gated = {
      ...permit,
      unmet_prerequisites: [{ permit_number: 'PRM-41', permit_type_name: 'Variance', status: 'submitted' }],
      workflow_steps: [{ id: 1, step_name: 'Plan check', status: 'in_progress' }, { id: 2, step_name: 'Zoning', status: 'approved' }],
    };
    const blockedContractor = { '/api/permits/contractors/check?contractor_id=7': { matched: true, compliant: false, issues: ['License expired on 2020-01-31'], contractor: { id: 7 } } };

    it('lists what is missing and waits for the override', async () => {
      await show(gated, { ...blockedContractor, [`PATCH ${PERMIT}`]: { ...gated, status: 'issued' } });
      type('Status', 'issued');
      const list = within(screen.getByText('Issuance Readiness Check:').parentElement).getAllByRole('listitem').map((li) => li.textContent);
      expect(list).toEqual([
        'Unmet prerequisite permit(s): PRM-41',
        'Contractor compliance blocked: License expired on 2020-01-31',
        'Assessed fee ($40.00) is still unpaid',
        '1 workflow step(s) not yet approved',
      ]);
      blocked(saveReview());
      fireEvent.click(saveReview());
      await act(async () => {});
      expect(callsTo(PERMIT, 'PATCH')).toHaveLength(0);
      check('Override readiness & compliance checks and issue anyway');
      type('Reason for Override (required)', ' Variance heard last week ');
      fireEvent.click(saveReview());
      await message('Updated PRM-2026-0042');
      expect(sentBodies(mockApi, 'PATCH', PERMIT)).toEqual([
        { status: 'issued', override_compliance: true, override_gates: true, override_reason: 'Variance heard last week' },
      ]);
    });

    it.each([
      ['approved', 'Approval Readiness Check:', 'Override readiness checks and approve anyway'],
      ['issued', 'Issuance Readiness Check:', 'Override readiness & compliance checks and issue anyway'],
    ])('holds a permit from being %s while a document is missing', async (status, heading, override) => {
      const lacking = { ...settled, missing_documents: ['Design Plans'] };
      await show(lacking, { [`PATCH ${PERMIT}`]: { ...lacking, status } });
      type('Status', status);
      expect(within(screen.getByText(heading).parentElement).getAllByRole('listitem').map((li) => li.textContent))
        .toEqual(['Required documents are missing: Design Plans']);
      blocked(saveReview());
      check(override);
      type('Reason for Override (required)', 'On paper');
      fireEvent.click(saveReview());
      await message('Updated PRM-2026-0042');
      expect(sentBodies(mockApi, 'PATCH', PERMIT)).toEqual([
        { status, override_compliance: true, override_gates: true, override_reason: 'On paper' },
      ]);
    });

    it('will not override a check without a reason', async () => {
      await show(gated, {});
      type('Status', 'issued');
      check('Override readiness & compliance checks and issue anyway');
      type('Reason for Override (required)', '   ');
      fireEvent.click(saveReview());
      await act(async () => {});
      const field = screen.getByLabelText('Reason for Override (required)');
      expect(field).toHaveAttribute('aria-invalid', 'true');
      expect(field).toHaveAccessibleDescription(/Enter a reason for overriding the issuance checks\./);
      expect(callsTo(PERMIT, 'PATCH')).toHaveLength(0);
    });

    it('asks for a reason when only the server knows what holds the permit', async () => {
      const refusal = Object.assign(fail(400, 'Enter a reason for overriding the issuance checks.'), {
        detail: [{ loc: ['body', 'override_reason'], msg: 'Enter a reason for overriding the issuance checks.' }],
      });
      await show({ ...settled, workflow_steps: gated.workflow_steps }, { [`PATCH ${PERMIT}`]: () => Promise.reject(refusal) });
      type('Status', 'issued');
      check('Override readiness & compliance checks and issue anyway');
      expect(screen.queryByLabelText('Reason for Override (required)')).toBeNull();
      fireEvent.click(saveReview());
      expect(await screen.findByLabelText('Reason for Override (required)')).toBeInTheDocument();
    });

    it('needs no override when nothing is missing', async () => {
      await show(settled, { [`PATCH ${PERMIT}`]: issued });
      type('Status', 'issued');
      expect(screen.queryByText('Issuance Readiness Check:')).toBeNull();
      fireEvent.click(saveReview());
      await message('Updated PRM-2026-0042');
      expect(sentBodies(mockApi, 'PATCH', PERMIT)).toEqual([{ status: 'issued' }]);
    });

    it('asks for the override again at the next status change', async () => {
      await show(gated, { [`PATCH ${PERMIT}`]: patched(gated) });
      type('Status', 'issued');
      check('Override readiness & compliance checks and issue anyway');
      type('Status', 'approved');
      fireEvent.click(saveReview());
      await message('Updated PRM-2026-0042');
      await waitFor(() => ready(saveReview()));
      type('Status', 'issued');
      expect(screen.getByRole('checkbox', { name: /^Override readiness/ })).not.toBeChecked();
      blocked(saveReview());
    });
  });

  describe('closing', () => {
    it('with an unpaid balance waits for the override', async () => {
      const owing = { ...issued, fee_summary: { balance_due_cents: 4000 } };
      await show(owing, { [`PATCH ${PERMIT}`]: { ...owing, status: 'closed' } });
      type('Status', 'closed');
      expect(screen.getByText('Unpaid Balance Warning:').parentElement).toHaveTextContent('Balance due of $40.00 remains unpaid.');
      blocked(saveReview());
      check('Override unpaid balance and close permit anyway');
      fireEvent.click(saveReview());
      await message('Updated PRM-2026-0042');
      expect(sentBodies(mockApi, 'PATCH', PERMIT)).toEqual([{ status: 'closed', override_unpaid_balance: true }]);
    });

    it('a denied permit counts what was not collected', async () => {
      await show({ ...issued, status: 'denied', fee_summary: { balance_due_cents: 0, not_collected_cents: 4000 } });
      type('Status', 'closed');
      expect(screen.getByText('Unpaid Balance Warning:').parentElement).toHaveTextContent('Balance due of $40.00 remains unpaid.');
      blocked(saveReview());
    });

    it('with unfinished inspections waits for the override', async () => {
      const unfinished = { ...certified, closing_inspection_issues: ['No final inspection is recorded.'] };
      await show(unfinished, { [`PATCH ${PERMIT}`]: { ...unfinished, status: 'closed' } });
      expect(screen.queryByRole('button', { name: 'Mark Permit Closed' })).toBeNull();
      type('Status', 'closed');
      expect(screen.getByText('Unfinished Inspections:').parentElement).toHaveTextContent('No final inspection is recorded.');
      blocked(saveReview());
      check('Override inspections and close permit anyway');
      fireEvent.click(saveReview());
      await message('Updated PRM-2026-0042');
      expect(sentBodies(mockApi, 'PATCH', PERMIT)).toEqual([{ status: 'closed', override_inspections: true }]);
    });

    it('says when a permit for work never had an inspection, and still closes it', async () => {
      await show({ ...issued, permit_kind: 'construction', inspections: [] }, { [`PATCH ${PERMIT}`]: patched(issued) });
      expect(screen.queryByText(/No inspection was ever recorded/)).toBeNull();
      type('Status', 'closed');
      expect(screen.getByText(/No inspection was ever recorded/)).toHaveAttribute('role', 'alert');
      fireEvent.click(saveReview());
      await message('Updated PRM-2026-0042');
      expect(sentBodies(mockApi, 'PATCH', PERMIT)).toEqual([{ status: 'closed' }]);
    });

    it.each([
      ['a licence', { permit_kind: 'annual_license', inspections: [] }],
      ['an inspected permit', { permit_kind: 'construction', inspections: [{ id: 1, inspection_type: 'Final', result: 'passed' }] }],
    ])('says nothing about inspections for %s', async (_, fields) => {
      await show({ ...issued, ...fields });
      type('Status', 'closed');
      expect(screen.queryByText(/No inspection was ever recorded/)).toBeNull();
    });

    it('waits for the as-built drawing', async () => {
      await show({ ...issued, requires_as_built: true, as_built_status: 'under_review' });
      type('Status', 'closed');
      blocked(saveReview());
      expect(saveReview()).toHaveAttribute('title', 'Waiting on approved As-Built drawing.');
    });

    it('is offered once the server says the inspections passed', async () => {
      const passed = { ...certified, fee_summary: { balance_due_cents: 0, escrow_held_cents: 25000 } };
      await show(passed, { [`PATCH ${PERMIT}`]: patched(passed) });
      expect(screen.getByText(/Ready for Closeout/).parentElement).toHaveTextContent('$250.00 remaining in escrow');
      click('Mark Permit Closed');
      await message('Closed PRM-2026-0042');
      expect(sentBodies(mockApi, 'PATCH', PERMIT)).toEqual([{ status: 'closed' }]);
      expect(screen.queryByRole('button', { name: 'Mark Permit Closed' })).toBeNull();
    });

    it.each(['needs_reason', 'override', ''])('is not offered when the server says "%s"', async (state) => {
      await show({ ...issued, certificate_of_occupancy: state });
      expect(screen.queryByRole('button', { name: 'Mark Permit Closed' })).toBeNull();
    });

    it('says why it was refused', async () => {
      await show(certified, { [`PATCH ${PERMIT}`]: fail(400, 'Balance due of $40.00 remains unpaid.') });
      click('Mark Permit Closed');
      expect(await screen.findByRole('alert')).toHaveTextContent('Balance due of $40.00 remains unpaid.');
    });
  });

  describe('the review form', () => {
    it('sends nothing when nothing changed', async () => {
      await show(settled);
      fireEvent.click(saveReview());
      await message('No changes to save');
      expect(callsTo(PERMIT, 'PATCH')).toHaveLength(0);
    });

    it('saves the fee, payment, dates and notes', async () => {
      await show(settled, { [`PATCH ${PERMIT}`]: patched(settled) });
      type('Assessed Fee', '$150.00');
      type('Payment Status', 'waived');
      type('Expiration Date (optional)', '2027-01-31');
      type('Assessment Final Date', '2027-02-28');
      type('Review Notes (visible to applicant)', 'Looks good');
      fireEvent.click(saveReview());
      await message('Updated PRM-2026-0042');
      expect(sentBodies(mockApi, 'PATCH', PERMIT)).toEqual([{
        fee_amount: '$150.00', payment_status: 'waived', expires_at: '2027-01-31', assessment_final_date: '2027-02-28', review_notes: 'Looks good',
      }]);
    });

    it('keeps the changes when they are refused', async () => {
      await show(settled, { [`PATCH ${PERMIT}`]: fail(400, 'Expiration date must be YYYY-MM-DD') });
      type('Review Notes (visible to applicant)', 'Looks good');
      fireEvent.click(saveReview());
      expect(await screen.findByRole('alert')).toHaveTextContent('Expiration date must be YYYY-MM-DD');
      expect(screen.getByLabelText('Review Notes (visible to applicant)')).toHaveValue('Looks good');
      ready(saveReview());
    });
  });

  describe('watchers', () => {
    it('saves who is emailed about the permit', async () => {
      const watched = { ...settled, watchers: [{ user_id: 1, username: 'pat' }] };
      await show(watched, { [`PUT ${PERMIT}/watchers`]: { ...watched, watchers: [{ user_id: 3, username: 'lee' }] } });
      const list = within(screen.getByText(/^Watchers/).closest('details'));
      expect(list.queryByRole('checkbox', { name: /sam/ })).toBeNull();
      expect(list.getByRole('checkbox', { name: /^pat/ })).toBeChecked();
      fireEvent.click(list.getByRole('checkbox', { name: /^pat/ }));
      fireEvent.click(list.getByRole('checkbox', { name: /^lee/ }));
      click('Save Watchers');
      await message('Permit watchers updated');
      expect(sentBodies(mockApi, 'PUT', `${PERMIT}/watchers`)).toEqual([{ user_ids: [3] }]);
    });

    it('keeps the choice when it is refused', async () => {
      await show(settled, { [`PUT ${PERMIT}/watchers`]: fail(404, 'Permit not found') });
      const pat = within(screen.getByText(/^Watchers/).closest('details')).getByRole('checkbox', { name: /^pat/, hidden: true });
      fireEvent.click(pat);
      fireEvent.click(screen.getByRole('button', { name: 'Save Watchers', hidden: true }));
      expect(await screen.findByRole('alert')).toHaveTextContent('Permit not found');
      expect(pat).toBeChecked();
    });
  });

  describe('confirming the property', () => {
    it('lets the applicant see its survey records', async () => {
      await show({ ...issued, parcel_id: '01-2', parcel_verified: false }, { [`PATCH ${PERMIT}`]: { ...issued, parcel_id: '01-2', parcel_verified: true } });
      click('Confirm Property');
      await message('Property confirmed');
      expect(sentBodies(mockApi, 'PATCH', PERMIT)).toEqual([{ parcel_verified: true }]);
      expect(screen.queryByRole('button', { name: 'Confirm Property' })).toBeNull();
    });

    it('is offered while the application is still being reviewed', async () => {
      await show({ ...settled, status: 'under_review', parcel_verified: false });
      expect(screen.getByRole('button', { name: 'Confirm Property' })).toBeInTheDocument();
    });

    it('can be tried again when it is refused', async () => {
      await show({ ...issued, parcel_verified: false }, { [`PATCH ${PERMIT}`]: fail(404, 'Permit not found') });
      click('Confirm Property');
      await message('Permit not found');
      expect(screen.getByRole('button', { name: 'Confirm Property' })).toBeEnabled();
    });
  });

  describe('editing the details', () => {
    const contractors = { '/api/permits/contractors/registered': [{ id: 7, business_name: 'North Builders', license_number: 'GC-1' }, { id: 8, business_name: 'Oakridge Builders', license_number: 'GC-2' }] };

    it('links another registered contractor with its name and license', async () => {
      await show(permit, { ...contractors, [`PATCH ${PERMIT}`]: { ...permit, contractor_id: 8, contractor_name: 'Oakridge Builders' } });
      click('Edit Details');
      type('Registered Contractor', '8');
      expect(screen.getByLabelText('Contractor Name')).toHaveValue('Oakridge Builders');
      click('Save Details');
      await message('Saved details for PRM-2026-0042');
      expect(sentBodies(mockApi, 'PATCH', PERMIT)).toEqual([{ contractor_id: 8, contractor_name: 'Oakridge Builders', contractor_license: 'GC-2' }]);
      expect(screen.getByRole('button', { name: 'Edit Details' })).toBeInTheDocument();
    });

    it('unlinks a contractor by sending 0', async () => {
      await show(permit, { ...contractors, [`PATCH ${PERMIT}`]: permit });
      click('Edit Details');
      type('Registered Contractor', '');
      click('Save Details');
      await waitFor(() => expect(sentBodies(mockApi, 'PATCH', PERMIT)).toEqual([{ contractor_id: 0 }]));
      await message('Saved details');
    });

    it('sends the property and project fields', async () => {
      await show(settled, { [`PATCH ${PERMIT}`]: settled });
      click('Edit Details');
      const values = {
        'Applicant Name (required)': ['applicant_name', 'Pat'], Email: ['applicant_email', 'pat@example.com'], Phone: ['applicant_phone', '555-0100'],
        'Land Address': ['property_address', '5 Elm St'], 'Building Name': ['building_name', 'Barn'], 'Suite / Unit ID': ['suite_name', 'B'],
        'Parcel ID': ['parcel_id', '01-2'], 'Owner Name': ['owner_name', 'Sam'], 'Contractor Name': ['contractor_name', 'Elm Co'],
        'Contractor License #': ['contractor_license', 'GC-9'], 'Estimated Value': ['estimated_value', '$900'], 'Project Name': ['project_name', 'Fence'],
        'Project Description': ['project_description', 'New fence'],
      };
      for (const [label, [, value]] of Object.entries(values)) type(label, value);
      click('Save Details');
      await message('Saved details');
      expect(sentBodies(mockApi, 'PATCH', PERMIT)).toEqual([Object.fromEntries(Object.values(values))]);
    });

    it('keeps the changes when they are refused, and marks the field', async () => {
      const refused = Object.assign(fail(422, 'Enter a valid email address'), { detail: [{ loc: ['body', 'applicant_email'], msg: 'Enter a valid email address' }] });
      await show(settled, { [`PATCH ${PERMIT}`]: refused });
      click('Edit Details');
      type('Email', 'pat@example');
      click('Save Details');
      expect(await screen.findByRole('alert')).toHaveTextContent('Enter a valid email address');
      await waitFor(() => expect(screen.getByLabelText('Email')).toHaveAttribute('aria-invalid', 'true'));
      expect(screen.getByLabelText('Email')).toHaveValue('pat@example');
      click('Cancel');
      click('Edit Details');
      expect(screen.getByLabelText('Email')).toHaveValue('');
    });
  });

  describe('as-built drawings', () => {
    const drawing = { id: 9, doc_category: 'As-Built', title: 'Drawing', filename: 'drawing.pdf', is_superseded: false };
    const waiting = { ...issued, requires_as_built: true, as_built_status: 'under_review', documents: [drawing] };
    const REVIEW = `${PERMIT}/as-built/review`;

    it.each([
      ['Approve As-Built', 'approve', 'approved', 'As-Built approved'],
      ['Request Revisions', 'request_revisions', 'revision_requested', 'Revisions requested on As-Built'],
    ])('%s sends the note', async (name, action, as_built_status, text) => {
      await show(waiting, { [`POST ${REVIEW}`]: { ...waiting, as_built_status } });
      type('Optional review note', ' Culvert moved ');
      click(name);
      await message(text);
      expect(sentBodies(mockApi, 'POST', REVIEW)).toEqual([{ action, notes: 'Culvert moved' }]);
    });

    it('keeps the note when the review is refused', async () => {
      await show(waiting, { [`POST ${REVIEW}`]: fail(403, 'As-built drawings for this permit type are reviewed by the City Engineer or an administrator') });
      type('Optional review note', 'Culvert moved');
      click('Approve As-Built');
      expect(await screen.findByRole('alert')).toHaveTextContent('As-built drawings for this permit type are reviewed by the City Engineer or an administrator');
      expect(screen.getByLabelText('Optional review note')).toHaveValue('Culvert moved');
    });

    it('can be sent in by the applicant', async () => {
      const pending = { ...waiting, as_built_status: 'pending_submission' };
      await show(pending, { [`POST ${PERMIT}/documents`]: waiting }, false);
      const file = new File(['x'], 'final.pdf');
      fireEvent.change(document.getElementById('as-built-upload-42'), { target: { files: [file] } });
      await message('As-Built drawing uploaded for review');
      expect(Object.fromEntries(callsTo(`${PERMIT}/documents`, 'POST')[0][1].body)).toEqual({ file, doc_category: 'As-Built', title: 'As-Built Drawing — final.pdf' });
      expect(screen.queryByRole('button', { name: 'Upload As-Built Drawing' })).toBeNull();
    });
  });

  describe('linked permits', () => {
    const links = [{ link_id: 5, direction: 'prerequisite', permit_number: 'PRM-41', permit_type_name: 'Variance', permit_use_name: 'Setback', status: 'approved' }];
    const candidates = { '/api/permits/link-candidates': [{ id: 42, permit_number: 'PRM-2026-0042' }, { id: 41, permit_number: 'PRM-41', permit_type_name: 'Variance', status: 'approved', property_address: '5 Elm St' }] };

    it('adds a link to another permit', async () => {
      await show(settled, { ...candidates, [`POST ${PERMIT}/links`]: { ...settled, linked_permits: links } });
      const select = screen.getByLabelText('Select Permit');
      expect(within(select).getAllByRole('option', { hidden: true }).map((o) => o.textContent)).toEqual(['Choose a permit...', 'PRM-41 — Variance (Approved) @ 5 Elm St']);
      type('Relationship', 'related');
      type('Select Permit', '41');
      fireEvent.click(screen.getByRole('button', { name: '+ Link Permit', hidden: true }));
      expect(await screen.findByText('Prerequisite (Must Approve First)')).toBeInTheDocument();
      expect(sentBodies(mockApi, 'POST', `${PERMIT}/links`)).toEqual([{ related_permit_id: 41, relationship: 'related' }]);
    });

    it('keeps the choice when linking is refused', async () => {
      await show(settled, { ...candidates, [`POST ${PERMIT}/links`]: fail(404, 'Related permit not found') });
      type('Select Permit', '41');
      fireEvent.click(screen.getByRole('button', { name: '+ Link Permit', hidden: true }));
      expect(await screen.findByText('Related permit not found')).toBeInTheDocument();
      expect(screen.getByLabelText('Select Permit')).toHaveValue('41');
    });

    it('removes a link only after confirmation', async () => {
      await show({ ...settled, linked_permits: links }, { [`DELETE ${PERMIT}/links/5`]: { ...settled, linked_permits: [] } });
      click('Unlink permit PRM-41');
      expect(await screen.findByRole('dialog', { name: 'Remove the link to PRM-41?' })).toBeInTheDocument();
      await cancelled();
      expect(callsTo(`${PERMIT}/links/5`, 'DELETE')).toHaveLength(0);
      click('Unlink permit PRM-41');
      await answer('Unlink');
      await message('Link removed');
      expect(callsTo(`${PERMIT}/links/5`, 'DELETE')).toHaveLength(1);
      expect(screen.queryByText('PRM-41')).toBeNull();
    });
  });

  describe('the supplemental form', () => {
    const catalog = { '/api/permits/public/catalog': { types: [{ id: 1, custom_fields: [{ key: 'depth', section: '', label: 'Depth', type: 'text', required: false, help_text: '' }] }] } };
    const answered = { ...settled, permit_type_id: 1, custom_data: { depth: '4 ft', lot: 'corner' } };

    it('saves every answer, not only the changed one', async () => {
      await show(answered, { ...catalog, [`PATCH ${PERMIT}`]: patched(answered) });
      fireEvent.change(screen.getByDisplayValue('4 ft'), { target: { value: '6 ft' } });
      click('Save Form Responses');
      await message('Application form responses saved');
      expect(sentBodies(mockApi, 'PATCH', PERMIT)).toEqual([{ custom_data: { depth: '6 ft', lot: 'corner' } }]);
    });

    it('keeps the answers when saving is refused', async () => {
      await show(answered, { ...catalog, [`PATCH ${PERMIT}`]: fail(400, 'Payload too large') });
      fireEvent.change(screen.getByDisplayValue('4 ft'), { target: { value: '6 ft' } });
      click('Save Form Responses');
      expect(await screen.findByRole('alert')).toHaveTextContent('Payload too large');
      expect(screen.getByDisplayValue('6 ft')).toBeInTheDocument();
    });
  });

  describe('AI review', () => {
    const REVIEWS = '/api/ai/permits/42/reviews';
    const EVALUATE = '/api/ai/permits/42/evaluate';
    const on = { enabled: true, configured: true, checks: { completeness: true, code_check: true }, reviews: [], up_to_date: { completeness: false, code_check: false } };

    it('runs a check once and shows its report', async () => {
      const review = { id: 9, check_type: 'completeness', report: 'The site plan is missing.', created_at: '2026-12-01T12:00:00Z', created_by: 'pat', model: '' };
      await show(settled, { [REVIEWS]: on, [`POST ${EVALUATE}`]: { review, cached: false } });
      click('Run Completeness Check');
      expect(await screen.findByText('The site plan is missing.')).toBeInTheDocument();
      expect(sentBodies(mockApi, 'POST', EVALUATE)).toEqual([{ check_type: 'completeness' }]);
      blocked(screen.getByRole('button', { name: 'Completeness Check (Up to Date)' }));
      ready(screen.getByRole('button', { name: 'Run City Code Check' }));
    });

    it('shows why a check failed', async () => {
      await show(settled, { [REVIEWS]: on, [`POST ${EVALUATE}`]: fail(502, 'The AI service did not answer') });
      click('Run City Code Check');
      expect((await screen.findAllByRole('alert'))[0]).toHaveTextContent('The AI service did not answer');
      expect(sentBodies(mockApi, 'POST', EVALUATE)).toEqual([{ check_type: 'code_check' }]);
      ready(screen.getByRole('button', { name: 'Run City Code Check' }));
    });

    it('is off until it is set up', async () => {
      await show(settled, { [REVIEWS]: { ...on, configured: false } });
      blocked(screen.getByRole('button', { name: 'Run Completeness Check' }));
      expect(screen.getByRole('button', { name: 'Run Completeness Check' })).toHaveAttribute('title', 'Add an AI key under Email & Integrations first');
    });
  });

  describe('the more-actions menu', () => {
    const open = vi.fn();
    beforeEach(() => { open.mockReset(); vi.stubGlobal('open', open); });
    afterEach(() => { vi.unstubAllGlobals(); window.history.replaceState(null, '', '/'); });
    const choose = (name) => { click('More permit actions'); fireEvent.click(screen.getByRole('menuitem', { name })); };
    const CERTIFICATE = 'Certificate of Occupancy PDF';

    it('starts a follow-up permit for the same property', async () => {
      await show({ ...permit, parcel_id: '01-2', owner_name: 'Pat' });
      choose('+ Create Follow-Up Permit');
      expect(window.location.pathname).toBe('/app/permits-review/new');
      expect(JSON.parse(sessionStorage.getItem(PERMIT_PREFILL_STORAGE_KEY))).toEqual({
        project_name: '10 Oak St Project', property_address: '10 Oak St', parcel_id: '01-2', owner_name: 'Pat', applicant_name: 'Jane Resident',
        applicant_email: '', applicant_phone: '', prerequisite_permit_id: 42,
      });
    });

    it('opens the receipt', async () => {
      await show(permit);
      choose('Open Receipt or Fee Statement PDF');
      expect(open).toHaveBeenCalledWith('/api/permits/42/receipt', '_blank', 'noopener,noreferrer');
    });

    it('opens the certificate when the inspections passed', async () => {
      await show(certified);
      choose(CERTIFICATE);
      await waitFor(() => expect(open).toHaveBeenCalledWith('/api/permits/42/certificate-of-occupancy', '_blank', 'noopener,noreferrer'));
      expect(screen.queryByRole('dialog')).toBeNull();
    });

    it.each([
      ['passed', true], ['override', true], ['needs_reason', false], ['', false],
    ])('when the server says "%s", offers an applicant the certificate: %s', async (state, offered) => {
      await show({ ...issued, certificate_of_occupancy: state }, {}, false);
      click('More permit actions');
      expect(screen.queryByRole('menuitem', { name: CERTIFICATE }) !== null).toBe(offered);
    });

    it('asks for a reason before issuing a certificate without passed inspections', async () => {
      const failed = { ...issued, inspections: [{ id: 1, inspection_type: 'Final', result: 'failed' }] };
      const CERT = `${PERMIT}/certificate-of-occupancy`;
      await show(failed, { [`POST ${CERT}`]: { ...failed, certificate_of_occupancy: 'override' } });
      choose(CERTIFICATE);
      expect(await screen.findByRole('dialog')).toHaveTextContent('Not every inspection on this permit has passed.');
      await cancelled();
      expect(open).not.toHaveBeenCalled();
      choose(CERTIFICATE);
      await answer('Issue Certificate');
      await message('Enter a reason to issue the certificate.');
      expect(open).not.toHaveBeenCalled();
      choose(CERTIFICATE);
      fireEvent.change(await screen.findByLabelText('Reason for issuing it'), { target: { value: ' Agreed ' } });
      await answer('Issue Certificate');
      await waitFor(() => expect(open).toHaveBeenCalledWith(CERT, '_blank', 'noopener,noreferrer'));
      expect(sentBodies(mockApi, 'POST', CERT)).toEqual([{ reason: 'Agreed' }]);
    });

    it('opens a certificate that was already issued without asking again', async () => {
      await show({ ...issued, certificate_of_occupancy: 'override' });
      choose(CERTIFICATE);
      await waitFor(() => expect(open).toHaveBeenCalledTimes(1));
      expect(screen.queryByRole('dialog')).toBeNull();
    });

    const outstanding = { missing_documents: ['Survey'], fee_summary: { balance_due_cents: 4000 } };
    const told = 'Missing documents: Survey. Unpaid balance: $40.00.';

    it('says what is missing and unpaid before it is opened', async () => {
      await show({ ...issued, ...outstanding, certificate_of_occupancy: 'passed' });
      expect(screen.getByText('All Inspections Passed:').parentElement).toHaveTextContent(told);
      choose(CERTIFICATE);
      expect(await screen.findByRole('dialog')).toHaveTextContent(told);
      expect(open).not.toHaveBeenCalled();
      fireEvent.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Open Certificate' }));
      await waitFor(() => expect(open).toHaveBeenCalledTimes(1));
    });

    it('says it beside the reason for issuing it anyway', async () => {
      await show({ ...issued, ...outstanding, certificate_of_occupancy: 'needs_reason' });
      choose(CERTIFICATE);
      expect(await screen.findByRole('dialog')).toHaveTextContent(told);
    });

    it('has no certificate before the permit is issued', async () => {
      await show(permit);
      click('More permit actions');
      expect(screen.queryByRole('menuitem', { name: CERTIFICATE })).toBeNull();
    });
  });
});

describe('across the workspace', () => {
  const show = async (p, props = {}) => {
    render(<ToastProvider><PermitDetailWorkspace permit={p} isManager onUpdated={vi.fn()} onBack={vi.fn()} {...props} /></ToastProvider>);
    await act(async () => {});
  };
  const click = (name) => fireEvent.click(screen.getByRole('button', { name }));
  const tab = (name) => fireEvent.click(screen.getByRole('tab', { name }));

  it('offers no certificate of occupancy while permit inspections are off', async () => {
    const done = { ...permit, status: 'issued', certificate_of_occupancy: 'passed', fee_summary: { balance_due_cents: 0 } };
    await show(done);
    expect(screen.getByText(/Ready for Closeout/)).toBeInTheDocument();
    cleanup();
    await show(done, { inspectionsEnabled: false });
    expect(screen.queryByText(/Ready for Closeout/)).toBeNull();
    click('More permit actions');
    expect(screen.getByRole('menuitem', { name: '+ Create Follow-Up Permit' })).toBeInTheDocument();
    expect(screen.queryByRole('menuitem', { name: 'Certificate of Occupancy PDF' })).toBeNull();
  });

  it('keeps unsaved edits and the review request while another tab is open', async () => {
    await show(permit);
    fireEvent.change(screen.getByLabelText('Review Notes (visible to applicant)'), { target: { value: 'Typed' } });
    click('Edit Details');
    fireEvent.change(screen.getByLabelText('Project Name'), { target: { value: 'Shed' } });
    click('Request Review');
    fireEvent.change(screen.getByLabelText(/Optional Message/), { target: { value: 'Look' } });
    tab(/^Documents/);
    tab('Overview & Review');
    expect(screen.getByLabelText('Review Notes (visible to applicant)')).toHaveValue('Typed');
    expect(screen.getByLabelText('Project Name')).toHaveValue('Shed');
    expect(screen.getByLabelText(/Optional Message/)).toHaveValue('Look');
  });

  it('shows the balance, which opens the fees tab, and the summary', async () => {
    await show({ ...permit, parcel_id: '01-2', requires_as_built: true });
    const summary = screen.getByRole('complementary', { name: 'Permit Summary' });
    expect(summary).toHaveTextContent('Parcel01-2');
    expect(summary).toHaveTextContent('Fee Balance$40.00');
    expect(summary).toHaveTextContent('As-Built DrawingRequired at final');
    click(/View Fees/);
    expect(screen.getByRole('tab', { name: /^Fees/ })).toHaveAttribute('aria-selected', 'true');
  });

  it('deletes the permit only after confirmation', async () => {
    serve({ 'DELETE /api/permits/42': {} });
    const onDeleted = vi.fn();
    await show(permit, { onDeleted });
    const choose = () => { click('More permit actions'); fireEvent.click(screen.getByRole('menuitem', { name: 'Delete Permit' })); };
    const answer = async (name) => fireEvent.click(within(await screen.findByRole('dialog')).getByRole('button', { name }));
    choose();
    await answer('Cancel');
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());
    expect(callsTo('/api/permits/42', 'DELETE')).toHaveLength(0);
    choose();
    await answer('Delete');
    await waitFor(() => expect(onDeleted).toHaveBeenCalledWith(permit));
  });

  it('shows an applicant the fee, expiry and staff notes', async () => {
    await show({ ...permit, expires_at: '2000-01-01', review_notes: 'Bring a survey' }, { isManager: false });
    expect(screen.getByText('Staff Notes:').parentElement).toHaveTextContent('Bring a survey');
    expect(screen.getByText('Expires:').parentElement).toHaveTextContent(/Expired/i);
  });
});

describe('lookups that fail', () => {
  it('names what could not be loaded', async () => {
    serve({ 'GET /api/permits/staff-users': fail(500, 'Server error'), 'GET /api/permits/link-candidates': fail(500, 'Server error') });
    render(<PermitDetailWorkspace permit={permit} isManager onUpdated={vi.fn()} onBack={vi.fn()} />);
    await waitFor(() => expect(screen.getByRole('alert')).toHaveTextContent(/the staff list/));
    expect(screen.getByRole('alert')).toHaveTextContent(/permits that can be linked/);
  });
});

describe('accessible versions of the permit PDFs', () => {
  const choices = () => {
    fireEvent.click(screen.getByRole('button', { name: 'Request an accessible version of permit PRM-2026-0042 PDFs' }));
    return Array.from(screen.getByRole('combobox', { name: /Which document/ }).querySelectorAll('option'), (o) => o.textContent).slice(1);
  };

  it('offers the applicant every PDF they can open', async () => {
    render(<PermitDetailWorkspace permit={{ ...permit, status: 'issued', certificate_of_occupancy: 'override' }} onUpdated={vi.fn()} onBack={vi.fn()} />);
    await act(async () => {});
    expect(choices()).toEqual(['Permit summary', 'Receipt or fee statement', 'Certificate of Occupancy']);
  });

  it('leaves out a certificate there is none of yet', async () => {
    render(<PermitDetailWorkspace permit={{ ...permit, status: 'issued', certificate_of_occupancy: 'needs_reason' }} onUpdated={vi.fn()} onBack={vi.fn()} />);
    await act(async () => {});
    expect(choices()).toEqual(['Permit summary', 'Receipt or fee statement']);
  });
});

describe('Record Payment on the next step', () => {
  it('opens the fee form on a payment, and only that time', async () => {
    const owing = { ...permit, status: 'approved', fee_summary: { fees_assessed_cents: 12000, balance_due_cents: 4000 } };
    render(<PermitDetailWorkspace permit={owing} isManager onUpdated={vi.fn()} onBack={vi.fn()} />);
    await act(async () => {});
    fireEvent.click(screen.getByRole('button', { name: 'Record Payment' }));
    expect(screen.getByLabelText('Entry Type')).toHaveValue('payment');
    expect(document.activeElement).toBe(screen.getByLabelText('Amount ($) (required)'));

    // Chosen something else and pressed again: back to a payment.
    fireEvent.change(screen.getByLabelText('Entry Type'), { target: { value: 'waiver' } });
    fireEvent.click(screen.getByRole('button', { name: 'Record Payment' }));
    expect(screen.getByLabelText('Entry Type')).toHaveValue('payment');

    fireEvent.click(screen.getByRole('tab', { name: /Documents/ }));
    fireEvent.click(screen.getByRole('tab', { name: /Fees/ }));
    expect(screen.getByLabelText('Entry Type')).toHaveValue('fee');
    await act(async () => {});
  });
});

describe('a review request', () => {
  it.each([['submitted', 1], ['approved', 1], ['closed', 0], ['denied', 0], ['withdrawn', 0]])('is offered on a %s permit: %i', async (status, offered) => {
    render(<PermitDetailWorkspace permit={{ ...permit, status }} isManager onUpdated={vi.fn()} onBack={vi.fn()} />);
    await act(async () => {});
    expect(screen.queryAllByRole('button', { name: 'Request Review' })).toHaveLength(offered);
  });
});
