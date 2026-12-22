import React from 'react';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import PermitApplyPage from '../PermitApplyPage.jsx';

const mockApi = vi.fn();

vi.mock('../../../core/api.js', async (importOriginal) => ({
  ...(await importOriginal()),
  api: (...args) => mockApi(...args),
}));

vi.mock('../../../core/toast.jsx', () => ({
  useToast: () => vi.fn(),
}));

describe('PermitApplyPage resident submission workflow', () => {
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
});
