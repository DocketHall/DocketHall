import React from 'react';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import CalendarManagePage from '../CalendarManagePage.jsx';

const mockApi = vi.fn();

vi.mock('../../../core/api.js', () => ({
  api: (...args) => mockApi(...args),
  formatDate: (d) => d || '—',
  formatTime12h: (t) => t || '—',
}));

vi.mock('../../../core/toast.jsx', () => ({
  useToast: () => vi.fn(),
}));

describe('CalendarManagePage reservation workflow', () => {
  beforeEach(() => {
    mockApi.mockReset();
  });

  it('loads pending reservations and approves a reservation', async () => {
    let reservations = [
      {
        id: 12,
        reservation_number: 'RES-2026-0012',
        facility_name: 'Park Pavilion',
        event_date: '2026-12-20',
        rental_mode: 'hourly',
        start_time: '10:00',
        end_time: '12:00',
        event_title: 'Family Picnic',
        requester_name: 'Sam Park',
        requester_email: 'sam@example.com',
        fee_amount: '$50.00',
        payment_status: 'unpaid',
        status: 'pending',
      },
    ];

    mockApi.mockImplementation(async (path, opts) => {
      if (path.startsWith('/api/calendar/reservations?')) return reservations;
      if (path === '/api/calendar/events') return [];
      if (path === '/api/calendar/reservations/12' && opts?.method === 'PATCH') {
        const body = JSON.parse(opts.body);
        reservations = [{ ...reservations[0], ...body }];
        return reservations[0];
      }
      return {};
    });

    render(<CalendarManagePage />);

    await waitFor(() => {
      expect(screen.getByText('RES-2026-0012')).toBeInTheDocument();
      expect(screen.getByText('Family Picnic')).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole('button', { name: /approve/i }));

    await waitFor(() => {
      expect(mockApi).toHaveBeenCalledWith(
        '/api/calendar/reservations/12',
        expect.objectContaining({
          method: 'PATCH',
          body: JSON.stringify({ status: 'approved' }),
        }),
      );
    });
  });
});
