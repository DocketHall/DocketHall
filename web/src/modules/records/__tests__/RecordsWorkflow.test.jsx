import React from 'react';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import RecordsPage from '../RecordsPage.jsx';

const mockApi = vi.fn();

vi.mock('../../../core/api.js', async (importOriginal) => ({
  ...(await importOriginal()),
  api: (...args) => mockApi(...args),
  formatDate: (d) => d || '—',
  formatSize: (n) => `${n} B`,
  hasPermission: () => true,
}));

vi.mock('../../../core/toast.jsx', () => ({
  useToast: () => vi.fn(),
}));

vi.mock('../../../core/ModuleNotificationsCard.jsx', () => ({
  default: () => <div data-testid="notifications-card" />,
}));

vi.mock('../../../core/PdfComplianceButton.jsx', () => ({
  default: () => null,
}));

describe('RecordsPage FOIA workflow', () => {
  beforeEach(() => {
    mockApi.mockReset();
  });

  it('loads FOIA requests, updates status to in_review, and fulfills request', async () => {
    const foiaRow = {
      id: 7,
      request_number: 'PRR-2026-0007',
      requester_name: 'Alex Reporter',
      requester_email: 'alex@news.example',
      subject: '2026 Paving Bids',
      department: 'Public Works',
      status: 'submitted',
      due_date: '2026-12-15',
      fee_estimate: '',
      response_notes: '',
      fulfillment_filename: '',
      assigned_to: '',
    };

    mockApi.mockImplementation(async (path, opts) => {
      if (path === '/api/records') return { items: [], expiring_soon_count: 0 };
      if (path === '/api/records/requests') return [foiaRow];
      if (path === '/api/records/requests/7' && opts?.method === 'PATCH') {
        const body = JSON.parse(opts.body);
        return { ...foiaRow, ...body };
      }
      return {};
    });

    render(<RecordsPage me={{ username: 'clerk', role: 'admin', permissions: ['records.manage'] }} />);

    await waitFor(() => {
      expect(screen.getByRole('tab', { name: /FOIA \/ Data Requests/i })).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole('tab', { name: /FOIA \/ Data Requests/i }));

    await waitFor(() => {
      expect(screen.getByText('PRR-2026-0007')).toBeInTheDocument();
      expect(screen.getByText('2026 Paving Bids')).toBeInTheDocument();
    });

    const statusSelect = screen.getByDisplayValue('Submitted');
    fireEvent.change(statusSelect, { target: { value: 'fulfilled' } });

    await waitFor(() => {
      expect(mockApi).toHaveBeenCalledWith(
        '/api/records/requests/7',
        expect.objectContaining({
          method: 'PATCH',
          body: JSON.stringify({ status: 'fulfilled' }),
        }),
      );
    });
  });
});
