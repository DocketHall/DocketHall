import React from 'react';
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import CustomFieldsRenderer from '../../../core/CustomFieldsRenderer.jsx';
import { ConfirmDialogHost } from '../../../core/ConfirmDialog.jsx';
import ComplianceProgramsPage from '../ComplianceProgramsPage.jsx';
import ContractorProfileCard from '../ContractorProfileCard.jsx';
import MyPermitsPage from '../MyPermitsPage.jsx';
import PermitApplyPage from '../PermitApplyPage.jsx';
import PermitCatalogAdminPage from '../PermitCatalogAdminPage.jsx';
import PermitDetailWorkspace from '../PermitDetailWorkspace.jsx';
import PermitsReviewPage from '../PermitsReviewPage.jsx';
import PropertyProfilePage, { pointBounds } from '../PropertyProfilePage.jsx';
import { buildItemPaymentUrl, payableAmount } from '../paymentUrl.js';

const mockApi = vi.fn();
const toast = vi.fn();

vi.mock('../../../core/api.js', async (original) => ({
  ...(await original()),
  api: (...args) => mockApi(...args),
}));
vi.mock('../../../core/toast.jsx', () => ({ useToast: () => toast }));

const fail = (status, message) => Object.assign(new Error(message), { status });
const bodyOf = (call) => JSON.parse(call[1].body);
const callsTo = (path, method) => mockApi.mock.calls.filter(([p, o]) => p === path && (o?.method || 'GET') === method);

/** Answer by exact "METHOD path"; anything else gets an empty object. */
const serve = (routes) => mockApi.mockImplementation(async (path, opts) => {
  const hit = routes[`${opts?.method || 'GET'} ${path}`];
  return typeof hit === 'function' ? hit(opts) : (hit ?? {});
});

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
  toast.mockReset();
  localStorage.clear();
  sessionStorage.clear();
  serve({});
});

describe('amount due', () => {
  it('is the balance, not the full fee', () => {
    expect(payableAmount(permit)).toBe('$40.00');
    expect(payableAmount({ ...permit, fee_summary: { fees_assessed_cents: 12000, balance_due_cents: 0 } })).toBe('');
    expect(payableAmount({ fee_amount: '$75', payment_status: 'unpaid' })).toBe('$75');
    expect(payableAmount({ fee_amount: '$75', payment_status: 'paid' })).toBe('');
  });

  it('is what remains on a part-paid bill', () => {
    const url = buildItemPaymentUrl('https://secure.cpteller.com/terminal/portal/?op=X', {
      reference_number: 'UB-1', amount_due: '$1,100.00', amount_paid: '100.00',
    });
    expect(new URL(url).searchParams.get('Amount')).toBe('1000.00');
  });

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

describe('application form', () => {
  const catalog = {
    settings: {},
    types: [{ id: 1, name: 'Building', pricing_mode: 'fixed_instant', base_fee_cents: 15000, state_surcharge_cents: 100 }],
    uses: [{ id: 11, permit_type_id: 1, name: 'Deck', fee_amount: '$75.00' }],
  };

  it('continues the same record when a document upload fails', async () => {
    let uploads = 0;
    const onNavigate = vi.fn();
    serve({
      'GET /api/permits/catalog': catalog,
      'GET /api/permits/mine': [],
      'POST /api/permits': { id: 88, permit_number: 'DRAFT-88', status: 'draft' },
      'PATCH /api/permits/88/draft': { id: 88, permit_number: 'DRAFT-88', status: 'draft' },
      'POST /api/permits/88/documents': () => { uploads += 1; if (uploads === 1) throw fail(400, 'Too large'); return {}; },
      'POST /api/permits/88/submit': { id: 88, permit_number: 'PRM-1', status: 'submitted' },
    });
    const { container } = render(<PermitApplyPage initialTypeId={1} initialUseId={11} onNavigate={onNavigate} />);
    await screen.findByRole('option', { name: 'Building' });
    fireEvent.change(container.querySelector('input[type=file]'), { target: { files: [new File(['x'], 'plan.pdf')] } });
    fireEvent.submit(container.querySelector('form'));
    expect(await screen.findByRole('alert')).toHaveTextContent('"plan.pdf" could not be uploaded: Too large');
    expect(callsTo('/api/permits/88/submit', 'POST')).toHaveLength(0);

    fireEvent.submit(container.querySelector('form'));
    await waitFor(() => expect(onNavigate).toHaveBeenCalledWith('#my-permits'));
    expect(callsTo('/api/permits', 'POST')).toHaveLength(1);
    expect(callsTo('/api/permits/88/submit', 'POST')).toHaveLength(1);
  });

  it('waits for the applicant to choose a permit', async () => {
    serve({ 'GET /api/permits/catalog': { ...catalog, uses: [...catalog.uses, { id: 12, permit_type_id: 1, name: 'Shed' }] } });
    render(<PermitApplyPage onNavigate={vi.fn()} />);
    await screen.findByRole('option', { name: 'Building' });
    expect(screen.getByLabelText('Permit Type (required)')).toHaveValue('');
    expect(screen.getByLabelText('Permit Application / Use (required)')).toBeDisabled();
    fireEvent.click(screen.getByRole('button', { name: /Save.*Draft/i }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Choose a permit type');
    expect(callsTo('/api/permits', 'POST')).toHaveLength(0);
    fireEvent.click(screen.getByRole('button', { name: /Build or remodel/ }));
    fireEvent.click(screen.getByRole('button', { name: 'Shed' }));
    expect(screen.getByLabelText('Permit Type (required)')).toHaveValue('1');
    expect(screen.getByLabelText('Permit Application / Use (required)')).toHaveValue('12');
  });

  it('shows the fee that will be charged', async () => {
    serve({ 'GET /api/permits/catalog': catalog });
    render(<PermitApplyPage initialTypeId={1} onNavigate={vi.fn()} />);
    expect(await screen.findByText('$150.00 + $1.00 surcharge')).toBeInTheDocument();
    expect(screen.queryByText(/\$75\.00/)).toBeNull();
  });

  it('clears an automatic impervious change that no longer applies', () => {
    const onChange = vi.fn();
    const table = (row) => (
      <CustomFieldsRenderer fields={[{ key: 't', label: 'T', type: 'impervious_table', rows: ['Garage'] }]} value={{ t: { Garage: row } }} onChange={onChange} />
    );
    const { rerender } = render(table({ existing: '100', proposed: '150', change: '50' }));
    fireEvent.change(screen.getByLabelText('Garage proposed (sq ft)'), { target: { value: '' } });
    expect(onChange).toHaveBeenLastCalledWith({ t: { Garage: { existing: '100', proposed: '', change: '' } } });
    rerender(table({ existing: '', proposed: '', change: 'n/a' }));
    fireEvent.change(screen.getByLabelText('Garage existing (sq ft)'), { target: { value: '5' } });
    expect(onChange).toHaveBeenLastCalledWith({ t: { Garage: { existing: '5', proposed: '', change: 'n/a' } } });
  });
});

describe('my permits and contractor registration', () => {
  it('asks before deleting a draft', async () => {
    serve({ 'GET /api/permits/mine': [{ ...permit, status: 'draft' }] });
    render(<><ConfirmDialogHost /><MyPermitsPage onNavigate={vi.fn()} /></>);
    fireEvent.click(await screen.findByRole('button', { name: /Delete draft permit/ }));
    fireEvent.click(await screen.findByRole('button', { name: 'Cancel' }));
    await act(async () => {});
    expect(callsTo('/api/permits/42', 'DELETE')).toHaveLength(0);
  });

  it('shows a load failure instead of an empty list', async () => {
    serve({ 'GET /api/permits/mine': () => { throw fail(500, 'Server error'); } });
    render(<MyPermitsPage onNavigate={vi.fn()} />);
    expect(await screen.findByRole('alert')).toHaveTextContent('Server error');
    expect(screen.queryByText(/not submitted any permit/)).toBeNull();
  });

  it('tells the contractor why the registration is blocked', async () => {
    serve({ 'GET /api/permits/contractors/mine': { contractor: { id: 7, status: 'active', compliance_issues: ['Insurance expired'] } } });
    render(<ContractorProfileCard />);
    expect(await screen.findByRole('alert')).toHaveTextContent('Insurance expired');
  });
});

describe('staff pages', () => {
  it('records a failed compliance inspection with its details', async () => {
    serve({ 'GET /api/permits/compliance-programs': [{ id: 3, property_address: '9 Elm', program_type: 'Rental Housing', unit_count: 1, due_status: 'ok' }] });
    render(<ComplianceProgramsPage />);
    fireEvent.click(await screen.findByRole('button', { name: 'Record inspection for 9 Elm' }));
    fireEvent.change(screen.getByLabelText('Result (required)'), { target: { value: 'failed' } });
    fireEvent.change(screen.getByLabelText('Inspection Date (required)'), { target: { value: '2026-12-01' } });
    fireEvent.change(screen.getByLabelText(/^Notes \(replaces/), { target: { value: 'No smoke alarm' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save Result' }));
    const path = '/api/permits/compliance-programs/3/record-inspection';
    await waitFor(() => expect(callsTo(path, 'POST')).toHaveLength(1));
    expect(bodyOf(callsTo(path, 'POST')[0])).toEqual({ result: 'failed', inspected_date: '2026-12-01', inspector: '', notes: 'No smoke alarm' });
  });

  it('adds a question with Enter without closing the category editor', async () => {
    serve({ 'GET /api/permits/admin/catalog': { settings: {}, types: [{ id: 1, name: 'Building' }], uses: [] } });
    render(<PermitCatalogAdminPage />);
    fireEvent.click(await screen.findByRole('button', { name: 'Edit Category & Form for Building' }));
    const label = screen.getByLabelText('Question / Field Label');
    expect(label.closest('form')).toBeNull();
    fireEvent.change(label, { target: { value: 'Lot size' } });
    fireEvent.keyDown(label, { key: 'Enter' });
    await waitFor(() => expect(callsTo('/api/permits/admin/types/1', 'PATCH')).toHaveLength(1));
    expect(bodyOf(callsTo('/api/permits/admin/types/1', 'PATCH')[0]).custom_fields[0].label).toBe('Lot size');
    expect(screen.getByLabelText('Category Name (required)')).toBeInTheDocument();
  });

  it('asks again before removing a parcel that has surveys', async () => {
    serve({
      'GET /api/permits': [],
      'GET /api/permits/parcels?q=': [{ id: 4, parcel_id: 'P-4' }],
      'DELETE /api/permits/parcels/4': () => { throw fail(409, 'This parcel has 2 survey record(s), which would be deleted with it.'); },
    });
    render(<><ConfirmDialogHost /><PermitsReviewPage onNavigate={vi.fn()} /></>);
    fireEvent.click(screen.getByRole('button', { name: 'Parcel Directory' }));
    fireEvent.click(await screen.findByRole('button', { name: 'Delete parcel P-4' }));
    fireEvent.click(await screen.findByRole('button', { name: 'Delete' }));
    expect(await screen.findByText(/2 survey record/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Delete Parcel and Surveys' }));
    await waitFor(() => expect(callsTo('/api/permits/parcels/4?delete_surveys=true', 'DELETE')).toHaveLength(1));
  });

  it('leaves blank fields out when saving a parcel from the directory', async () => {
    serve({ 'GET /api/permits': [], 'GET /api/permits/parcels?q=': [] });
    render(<PermitsReviewPage onNavigate={vi.fn()} />);
    fireEvent.click(screen.getByRole('button', { name: 'Parcel Directory' }));
    fireEvent.change(screen.getByLabelText('Parcel ID (required)'), { target: { value: 'P-9' } });
    fireEvent.change(screen.getByLabelText('Owner Name'), { target: { value: 'New Owner' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save Parcel' }));
    await waitFor(() => expect(callsTo('/api/permits/parcels', 'POST')).toHaveLength(1));
    expect(bodyOf(callsTo('/api/permits/parcels', 'POST')[0])).toEqual({ parcel_id: 'P-9', owner_name: 'New Owner' });
  });
});

describe('property page', () => {
  const parcel = { id: 1, parcel_id: 'P-1', address: '1 Elm', owner_name: 'Old', zoning_district: 'R-1' };

  it('sends only the edited parcel field', async () => {
    serve({
      'GET /api/permits/parcels/profile?parcel_id=P-1': { parcel, permits: [], inspections: [], code_enforcement: [], compliance_programs: [] },
      'POST /api/permits/parcels': parcel,
    });
    render(<PropertyProfilePage initialParcel="P-1" onNavigate={vi.fn()} />);
    fireEvent.click(await screen.findByRole('button', { name: 'Edit Property' }));
    fireEvent.change(screen.getByLabelText('Owner Name'), { target: { value: 'New' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save Property' }));
    await waitFor(() => expect(callsTo('/api/permits/parcels', 'POST')).toHaveLength(1));
    expect(bodyOf(callsTo('/api/permits/parcels', 'POST')[0])).toEqual({ parcel_id: 'P-1', owner_name: 'New' });
  });

  it('measures a very large map layer', () => {
    const points = Array.from({ length: 300_000 }, (_, i) => [i, i + 1]);
    expect(pointBounds(points)).toEqual([0, 299_999, 1, 300_000]);
    expect(pointBounds([])).toEqual([0, 1, 0, 1]);
  });

  it('looks an address up once, after typing stops, and says where it is sent', async () => {
    const fetchMock = vi.fn(async () => ({ ok: true, json: async () => [] }));
    vi.stubGlobal('fetch', fetchMock);
    vi.useFakeTimers();
    try {
      render(<PropertyProfilePage onNavigate={vi.fn()} />);
      await act(async () => {});
      fireEvent.click(screen.getByRole('button', { name: /Interactive Parcel/ }));
      for (const value of ['1', '10', '10 Oak']) {
        fireEvent.change(screen.getByLabelText('Street Address'), { target: { value } });
        act(() => { vi.advanceTimersByTime(200); });
      }
      expect(fetchMock).not.toHaveBeenCalled();
      await act(async () => { vi.advanceTimersByTime(1000); });
      expect(fetchMock).toHaveBeenCalledTimes(1);
      expect(fetchMock.mock.calls[0][0]).toContain('q=10%20Oak');
      expect(screen.getByText(/looked up with OpenStreetMap/)).toBeInTheDocument();
    } finally {
      vi.useRealTimers();
      vi.unstubAllGlobals();
    }
  });
});
