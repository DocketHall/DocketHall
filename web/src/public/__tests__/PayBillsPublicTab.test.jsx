/*
 * Copyright 2026 Ryan Hankins
 *
 * This program is free software: you can redistribute it and/or modify
 * it under the terms of the GNU Affero General Public License as
 * published by the Free Software Foundation, either version 3 of the
 * License, or (at your option) any later version.
 *
 * This program is distributed in the hope that it will be useful,
 * but WITHOUT ANY WARRANTY; without even the implied warranty of
 * MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
 * GNU Affero General Public License for more details.
 *
 * You should have received a copy of the GNU Affero General Public License
 * along with this program.  If not, see <https://www.gnu.org/licenses/>.
 */

import React from 'react';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import PayBillsPublicTab from '../PayBillsPublicTab.jsx';

describe('looking up and paying', () => {
  const BILL = { id: 1, bill_type: 'utility', reference_number: 'UTIL-1', account_number: 'A-1', amount_due: '$100.00', amount_paid: '$40.00', payment_status: 'partial', due_date: '2026-12-01', dispute_status: '' };
  let responses;
  const fetchMock = vi.fn(async (url) => {
    const key = Object.keys(responses).find((k) => String(url).startsWith(k));
    const { ok = true, body = {} } = responses[key] || {};
    return { ok, json: async () => body };
  });

  beforeEach(() => {
    fetchMock.mockClear();
    vi.stubGlobal('fetch', fetchMock);
    responses = { '/api/payments/config': { body: { enabled: true } } };
    window.history.replaceState(null, '', '/pay');
  });

  afterEach(() => vi.unstubAllGlobals());

  it('looks up an account with proof and offers the remaining balance', async () => {
    responses['/api/payments/bills/public-lookup'] = { body: [BILL] };
    render(<PayBillsPublicTab />);
    fireEvent.change(screen.getByLabelText(/Account # or Reference/), { target: { value: 'A-1' } });
    fireEvent.change(screen.getByLabelText('Second detail from your bill'), { target: { value: '$100.00' } });
    fireEvent.click(screen.getByRole('button', { name: 'Look Up Balance' }));
    expect(await screen.findByText('Still due: $60.00')).toBeInTheDocument();
    expect(fetchMock).toHaveBeenCalledWith('/api/payments/bills/public-lookup?q=A-1&verify=%24100.00');
    expect(screen.getByRole('link', { name: /PDF receipt for bill UTIL-1/ })).toHaveAttribute('href', '/api/payments/public/bills/UTIL-1/receipt.pdf?verify=A-1');
    expect(await screen.findByRole('button', { name: 'Pay Online for bill UTIL-1' })).toBeInTheDocument();
  });

  it('explains what else an account lookup needs', async () => {
    responses['/api/payments/bills/public-lookup'] = { body: [] };
    window.history.replaceState(null, '', '/pay?ref=A-100');
    render(<PayBillsPublicTab />);
    expect(screen.getByLabelText(/Account # or Reference/)).toHaveValue('A-100');
    fireEvent.click(screen.getByRole('button', { name: 'Look Up Balance' }));
    expect(await screen.findByText(/Also enter a second detail from your bill/)).toBeInTheDocument();
  });

  it('shows validation errors as text', async () => {
    responses['/api/payments/bills/public-lookup'] = { ok: false, body: { detail: [{ msg: 'String is too long' }] } };
    render(<PayBillsPublicTab />);
    fireEvent.change(screen.getByLabelText(/Account # or Reference/), { target: { value: 'A-1' } });
    fireEvent.click(screen.getByRole('button', { name: 'Look Up Balance' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('String is too long');
  });

  it.each([
    [{ body: { paid: true } }, 'Payment received. Thank you!', ''],
    [{ body: { paid: false } }, /still processing/, ''],
    [{ ok: false }, /could not confirm your payment yet/, '&payment=success&session_id=cs_1'],
  ])('reports the result of returning from checkout', async (response, message, kept) => {
    responses['/api/payments/verify-session'] = response;
    window.history.replaceState(null, '', '/pay?embed=1&payment=success&session_id=cs_1');
    render(<PayBillsPublicTab />);
    expect(await screen.findByText(message)).toBeInTheDocument();
    await waitFor(() => expect(window.location.search).toBe(`?embed=1${kept}`));
  });
});

describe('contesting a citation', () => {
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

describe('online contest switched off', () => {
  const citation = { id: 2, bill_type: 'citation', reference_number: 'CIT-1', amount_due: '$35.00', payment_status: 'unpaid', dispute_status: '' };

  beforeEach(() => {
    window.history.replaceState(null, '', '/pay?ref=CIT-1');
    vi.stubGlobal('fetch', vi.fn(async (url) => ({
      ok: true,
      json: async () => (String(url).startsWith('/api/payments/bills/public-lookup') ? [citation] : {}),
    })));
  });

  afterEach(() => vi.unstubAllGlobals());

  it('offers no Contest button', async () => {
    render(<PayBillsPublicTab publicFeatures={{ citations: { online_contest: false } }} />);
    fireEvent.click(screen.getByRole('button', { name: 'Look Up Balance' }));
    expect(await screen.findByText('CIT-1')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /Contest/ })).not.toBeInTheDocument();
  });
});
