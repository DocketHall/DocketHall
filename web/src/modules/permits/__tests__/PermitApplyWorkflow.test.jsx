import React from 'react';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import PermitApplyPage from '../PermitApplyPage.jsx';

const mockApi = vi.fn();

vi.mock('../../../core/api.js', () => ({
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
});
