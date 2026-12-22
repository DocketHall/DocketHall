import React from 'react';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { apiCalls, serveApi } from '../../../test/api.js';
import PermitApplyPage from '../PermitApplyPage.jsx';
import { ConfirmDialogHost } from '../../../core/ConfirmDialog.jsx';

const mockApi = vi.fn();
vi.mock('../../../core/api.js', async (original) => ({ ...(await original()), api: (...args) => mockApi(...args) }));

describe('choosing and submitting', () => {
  const fail = (status, message) => Object.assign(new Error(message), { status });
  const callsTo = (path, method) => apiCalls(mockApi, method, path);
  const serve = (routes) => serveApi(mockApi, routes);

  beforeEach(() => {
    mockApi.mockReset();
    localStorage.clear();
    sessionStorage.clear();
    serve({});
  });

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
});

describe('applying as a resident', () => {
  beforeEach(() => {
    mockApi.mockReset();
  });

  it('loads catalog, fills permit application, and submits POST /api/permits', async () => {
    const onNavigate = vi.fn();
    mockApi.mockImplementation(async (path, opts) => {
      if (path === '/api/permits/catalog') {
        return {
          types: [{ id: 1, name: 'Building Permit', kind: 'construction', terms_text: 'I agree to city codes.' }],
          uses: [{ id: 11, permit_type_id: 1, name: 'Garage Addition', fee_amount: '$125.00', custom_fields: [] }],
          settings: { terms_text: 'Standard municipal permit terms.' },
        };
      }
      if (path === '/api/permits' && opts?.method === 'POST') {
        return { id: 88, permit_number: 'PRM-2026-0088', status: 'submitted' };
      }
      if (path === '/api/permits/mine') return [];
      return {};
    });

    render(<PermitApplyPage initialTypeId={1} initialUseId={11} onNavigate={onNavigate} />);

    await waitFor(() => {
      expect(screen.getByText(/I certify that the information and documents provided/i)).toBeInTheDocument();
    });

    const textboxes = screen.getAllByRole('textbox');
    fireEvent.change(textboxes[0], { target: { value: 'Jane Resident' } });

    const checkbox = screen.getByRole('checkbox');
    if (!checkbox.checked) fireEvent.click(checkbox);

    const form = document.querySelector('form');
    fireEvent.submit(form);

    await waitFor(() => {
      expect(mockApi).toHaveBeenCalledWith(
        '/api/permits',
        expect.objectContaining({ method: 'POST' }),
      );
    });
  });

  it('allows selecting a registered contractor and submitting contractor_id', async () => {
    const onNavigate = vi.fn();
    mockApi.mockImplementation(async (path, opts) => {
      if (path === '/api/permits/catalog') {
        return {
          types: [{ id: 1, name: 'Building Permit', kind: 'construction', terms_text: 'Terms' }],
          uses: [{ id: 11, permit_type_id: 1, name: 'Deck', fee_amount: '$75.00', custom_fields: [] }],
          settings: { terms_text: 'Terms' },
        };
      }
      if (path === '/api/permits/contractors/registered') {
        return [
          { id: 7, license_number: 'MN-GC-999', business_name: 'Northwood Builders', coi_on_file: true, compliant: true },
        ];
      }
      if (path === '/api/permits/contractors/check?contractor_id=7') {
        return { matched: true, compliant: true, issues: [], contractor: { id: 7, business_name: 'Northwood Builders', coi_on_file: true } };
      }
      if (path === '/api/permits' && opts?.method === 'POST') {
        return { id: 89, permit_number: 'PRM-2026-0089', status: 'submitted' };
      }
      return [];
    });

    render(<PermitApplyPage initialTypeId={1} initialUseId={11} onNavigate={onNavigate} />);

    const select = await screen.findByLabelText(/Select Registered Contractor/i);
    fireEvent.change(select, { target: { value: '7' } });

    await waitFor(() => {
      expect(screen.getAllByText(/Northwood Builders/).length).toBeGreaterThan(0);
      expect(screen.getByText('MN-GC-999')).toBeInTheDocument();
    });

    const checkbox = screen.getByRole('checkbox');
    if (!checkbox.checked) fireEvent.click(checkbox);
    fireEvent.submit(document.querySelector('form'));

    await waitFor(() => {
      const postCall = mockApi.mock.calls.find(([p, o]) => p === '/api/permits' && o?.method === 'POST');
      expect(postCall).toBeTruthy();
      const payload = JSON.parse(postCall[1].body);
      expect(payload.contractor_id).toBe(7);
      expect(payload.contractor_name).toBe('Northwood Builders');
      expect(payload.contractor_license).toBe('MN-GC-999');
    });
  });

  it('pre-fills applicant email, name, and phone from known user and prior permit data', async () => {
    sessionStorage.clear();
    mockApi.mockImplementation(async (path) => {
      if (path === '/api/permits/catalog') {
        return {
          settings: { terms_text: 'Terms apply.' },
          types: [{ id: 1, name: 'Building', code: 'BLD', is_active: true, workflow_kind: 'standard' }],
          uses: [{ id: 11, permit_type_id: 1, name: 'Deck', fee_amount: '$75.00', is_active: true, required_fields: ['applicant_name', 'applicant_email'] }],
        };
      }
      if (path === '/api/permits/mine') {
        return [{ applicant_name: 'Pat Resident', applicant_email: 'pat.resident@example.com', applicant_phone: '651-555-0199' }];
      }
      return [];
    });

    render(
      <PermitApplyPage
        initialTypeId={1}
        initialUseId={11}
        me={{ id: 15, username: 'president_test', email: 'pat.resident@example.com', role: 'applicant' }}
      />,
    );

    await waitFor(() => {
      expect(screen.getByLabelText(/Email/i)).toHaveValue('pat.resident@example.com');
      expect(screen.getByLabelText(/Applicant Full Name/i)).toHaveValue('Pat Resident');
      expect(screen.getByLabelText(/Phone/i)).toHaveValue('651-555-0199');
    });
  });

  it('warns about a missing document and keeps staff details out of a counter application', async () => {
    sessionStorage.clear();
    const onNavigate = vi.fn();
    mockApi.mockImplementation(async (path, opts) => {
      if (path === '/api/permits/catalog') {
        return { settings: {}, types: [{ id: 1, name: 'Building' }], uses: [{ id: 11, permit_type_id: 1, name: 'Deck', requires_plans: true }] };
      }
      if (path === '/api/permits' && opts?.method === 'POST') return { id: 90, permit_number: 'PRM-2026-0090', status: 'submitted' };
      return [];
    });
    render(
      <>
        <ConfirmDialogHost />
        <PermitApplyPage initialTypeId={1} initialUseId={11} onNavigate={onNavigate} me={{ id: 2, email: 'clerk@example.com', permissions: ['permits.manage'] }} />
      </>,
    );
    await screen.findByText('Entering an application for someone else.');
    expect(screen.getByLabelText(/Email/i)).toHaveValue('');
    expect(mockApi).not.toHaveBeenCalledWith('/api/permits/mine');

    await waitFor(() => expect(screen.getByLabelText(/Permit Application \/ Use/)).toHaveValue('11'));
    fireEvent.submit(document.querySelector('form'));
    expect(await screen.findByText(/This application is missing: Design Plans/)).toBeInTheDocument();
    expect(mockApi).not.toHaveBeenCalledWith('/api/permits', expect.anything());
    fireEvent.click(screen.getByRole('button', { name: 'Submit Without Documents' }));
    await waitFor(() => expect(onNavigate).toHaveBeenCalledWith('#permits-review/90'));
  });
});
