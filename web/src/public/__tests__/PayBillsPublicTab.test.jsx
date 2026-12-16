import React from 'react';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import PayBillsPublicTab from '../PayBillsPublicTab.jsx';

describe('PayBillsPublicTab workflows', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it('looks up citation, renders pre-filled CPTeller Pay Online link, and submits online contest', async () => {
    const fetchMock = vi.spyOn(globalThis, 'fetch').mockImplementation(async (url, opts) => {
      if (url === '/api/payments/config') {
        return {
          ok: true,
          json: async () => ({
            enabled: false,
            external_payment_url: 'https://secure.cpteller.com/terminal/portal/?op=DEMO_PORTAL_OP',
          }),
        };
      }
      if (String(url).startsWith('/api/payments/bills/public-lookup')) {
        return {
          ok: true,
          json: async () => [
            {
              id: 55,
              bill_type: 'citation',
              reference_number: 'CIT-2026-0055',
              payer_name: 'Jordan Driver',
              description: 'Overnight Parking',
              amount_due: '35.00',
              due_date: '2026-12-31',
              payment_status: 'unpaid',
              dispute_status: '',
            },
          ],
        };
      }
      if (url === '/api/payments/public/bills/contest' && opts?.method === 'POST') {
        return { ok: true, json: async () => ({ ok: true }) };
      }
      return { ok: true, json: async () => ({}) };
    });

    render(<PayBillsPublicTab />);

    const input = screen.getByPlaceholderText(/Enter Account #/i);
    fireEvent.change(input, { target: { value: 'CIT-2026-0055' } });
    fireEvent.click(screen.getByRole('button', { name: /Look Up/i }));

    expect(await screen.findByText('CIT-2026-0055')).toBeInTheDocument();

    const payLink = screen.getByRole('link', { name: /^Pay Online/i });
    expect(payLink.getAttribute('href')).toContain('Account=%7ECIT-2026-0055');
    expect(payLink.getAttribute('href')).toContain('Comments=CIT-2026-0055');

    fireEvent.click(screen.getByRole('button', { name: 'Contest citation CIT-2026-0055' }));
    fireEvent.change(screen.getByPlaceholderText(/Describe the reason/i), {
      target: { value: 'Permit was visible on dashboard.' },
    });
    fireEvent.click(screen.getByRole('button', { name: 'Submit Request' }));

    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith(
        '/api/payments/public/bills/contest',
        expect.objectContaining({ method: 'POST' }),
      );
    });
  });
});
