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
import { ConfirmDialogHost } from '../../core/ConfirmDialog.jsx';
import { forgetKnownContact } from '../../core/contactPrefill.js';
import { clearClientSessionCaches } from '../../core/session.js';
import { keepProofForReturn } from '../payBills/payReturn.js';
import PayBillsPublicTab from '../PayBillsPublicTab.jsx';
import { refuseWithoutContact } from '../../test/contact.js';
import { CONTACT_NEEDED } from '../../core/contactLimits.js';

describe('looking up and paying', () => {
  const BILL = { id: 1, bill_type: 'utility', reference_number: 'UTIL-1', account_number: 'A-1', amount_due: '$100.00', balance_due: '$60.00', amount_paid: '$40.00', payment_status: 'partial', due_date: '2026-12-01', dispute_status: '' };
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
    sessionStorage.clear();
  });

  afterEach(() => vi.unstubAllGlobals());

  it('looks up an account with proof and offers the remaining balance', async () => {
    responses['/api/payments/bills/public-lookup'] = { body: [BILL] };
    render(<PayBillsPublicTab />);
    fireEvent.change(screen.getByLabelText(/Account # or Reference/), { target: { value: 'A-1' } });
    fireEvent.change(screen.getByLabelText('Second detail from your bill'), { target: { value: 'Payer' } });
    fireEvent.click(screen.getByRole('button', { name: 'Look Up Balance' }));
    expect(await screen.findByText('Still due: $60.00')).toBeInTheDocument();
    expect(fetchMock).toHaveBeenCalledWith('/api/payments/bills/public-lookup?q=A-1&verify=Payer', { credentials: 'same-origin' });
    expect(screen.getByRole('link', { name: /PDF of bill UTIL-1/ })).toHaveAttribute('href', '/api/payments/public/bills/UTIL-1/receipt.pdf?verify=A-1');
    expect(await screen.findByRole('button', { name: 'Pay Online for bill UTIL-1' })).toBeInTheDocument();
  });

  it.each([
    ['a utility bill', { bill_type: 'utility' }, undefined, '$100.00', '$40.10', '59.90'],
    ['a citation', { bill_type: 'citation' }, 'citation', '$1,100.00', '$40.10', '1059.90'],
    ['a bill with nothing paid', { payment_status: 'unpaid' }, undefined, '$100.00', '', '100.00'],
  ])("sends what is still due to the city's payment page for %s", async (_name, fields, billType, due, paid, owed) => {
    responses['/api/payments/config'] = { body: { enabled: false, external_payment_url: 'https://secure.cpteller.com/terminal/portal/?op=X' } };
    responses['/api/payments/bills/public-lookup'] = { body: [{ ...BILL, ...fields, amount_due: due, amount_paid: paid, balance_due: owed }] };
    render(<PayBillsPublicTab billType={billType} />);
    fireEvent.change(screen.getByLabelText(/Account # or Reference/), { target: { value: 'A-1' } });
    fireEvent.click(screen.getByRole('button', { name: 'Look Up Balance' }));
    const link = await screen.findByRole('link', { name: /Pay Online for bill UTIL-1/ });
    expect(new URL(link.href).searchParams.get('Amount')).toBe(owed);
  });

  it('records an accessible version request at an address the resident can open', async () => {
    responses['/api/payments/bills/public-lookup'] = { body: [BILL] };
    responses['/api/pdf/public/remediation-requests'] = { body: { message: 'Received' } };
    window.history.replaceState(null, '', '/pay');
    render(<PayBillsPublicTab />);
    fireEvent.change(screen.getByLabelText(/Account # or Reference/), { target: { value: 'A-1' } });
    fireEvent.click(screen.getByRole('button', { name: 'Look Up Balance' }));
    fireEvent.click(await screen.findByRole('button', { name: 'Request an accessible version of Bill UTIL-1' }));
    fireEvent.change(screen.getByLabelText('Email'), { target: { value: 'pat@example.com' } });
    fireEvent.click(screen.getByRole('button', { name: 'Submit Request' }));
    await waitFor(() => expect(fetchMock.mock.calls.some(([url]) => url === '/api/pdf/public/remediation-requests')).toBe(true));
    const sent = fetchMock.mock.calls.find(([url]) => url === '/api/pdf/public/remediation-requests');
    expect(JSON.parse(sent[1].body).document_url).toBe('/pay?ref=UTIL-1');
  });

  it.each([['unpaid', '', true], ['partial', '', true], ['partial', 'contested', false], ['paid', '', false], ['waived', '', false]])(
    'offers to contest a citation that is %s, with contest "%s": %s', async (payment_status, dispute_status, offered) => {
      responses['/api/payments/bills/public-lookup'] = { body: [{ ...BILL, bill_type: 'citation', payment_status, dispute_status }] };
      render(<PayBillsPublicTab />);
      fireEvent.change(screen.getByLabelText(/Account # or Reference/), { target: { value: 'A-1' } });
      fireEvent.click(screen.getByRole('button', { name: 'Look Up Balance' }));
      await screen.findByRole('link', { name: /UTIL-1/ });
      expect(Boolean(screen.queryByRole('button', { name: 'Contest citation UTIL-1' }))).toBe(offered);
    });

  it('offers one accessible version request for the list, after Pay Online', async () => {
    const second = { ...BILL, id: 2, reference_number: 'UTIL-2' };
    responses['/api/payments/bills/public-lookup'] = { body: [BILL, second] };
    render(<PayBillsPublicTab />);
    fireEvent.change(screen.getByLabelText(/Account # or Reference/), { target: { value: 'A-1' } });
    fireEvent.click(screen.getByRole('button', { name: 'Look Up Balance' }));
    const pay = await screen.findByRole('button', { name: 'Pay Online for bill UTIL-1' });
    expect(pay.compareDocumentPosition(screen.getByRole('link', { name: /PDF of bill UTIL-1/ }))).toBe(Node.DOCUMENT_POSITION_FOLLOWING);
    const asks = screen.getAllByRole('button', { name: /Request an accessible version/ });
    expect(asks).toHaveLength(1);
    fireEvent.click(asks[0]);
    expect(screen.getByLabelText(/Which document/)).toHaveTextContent('Bill UTIL-1Bill UTIL-2');
  });

  it('explains what else an account lookup needs', async () => {
    responses['/api/payments/bills/public-lookup'] = { body: [] };
    window.history.replaceState(null, '', '/pay?ref=A-100');
    render(<PayBillsPublicTab />);
    expect(screen.getByLabelText(/Account # or Reference/)).toHaveValue('A-100');
    fireEvent.click(screen.getByRole('button', { name: 'Look Up Balance' }));
    expect(await screen.findByText(/Also enter a second detail from your bill/)).toBeInTheDocument();
  });

  it('asks for details of a citation, not of a bill, on the citation page', async () => {
    responses['/api/payments/bills/public-lookup'] = { body: [] };
    const { container } = render(<PayBillsPublicTab billType="citation" />);
    fireEvent.change(screen.getByLabelText(/Account # or Reference/), { target: { value: 'CIT-1' } });
    expect(screen.getByLabelText('Second detail from your citation')).toHaveAccessibleDescription(/your street number or last name/);
    fireEvent.click(screen.getByRole('button', { name: 'Look Up Balance' }));
    expect(await screen.findByText(/Also enter a second detail from your citation/)).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText('Second detail from your citation'), { target: { value: 'Payer' } });
    fireEvent.click(screen.getByRole('button', { name: 'Look Up Balance' }));
    expect(await screen.findByText(/both details match your citation/)).toBeInTheDocument();
    expect(container).not.toHaveTextContent(/from your bill|match your bill|utility/);
  });

  it('shows validation errors as text', async () => {
    responses['/api/payments/bills/public-lookup'] = { ok: false, body: { detail: [{ msg: 'String is too long' }] } };
    render(<PayBillsPublicTab />);
    fireEvent.change(screen.getByLabelText(/Account # or Reference/), { target: { value: 'A-1' } });
    fireEvent.click(screen.getByRole('button', { name: 'Look Up Balance' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('String is too long');
  });

  it('marks the field the server refused', async () => {
    responses['/api/payments/bills/public-lookup'] = { ok: false, body: { detail: [{ loc: ['query', 'verify'], msg: 'String should have at most 64 characters' }] } };
    render(<PayBillsPublicTab />);
    fireEvent.change(screen.getByLabelText(/Account # or Reference/), { target: { value: 'A-1' } });
    fireEvent.click(screen.getByRole('button', { name: 'Look Up Balance' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Second detail from your bill: Use 64 characters or fewer');
    expect(screen.getByLabelText('Second detail from your bill')).toHaveAttribute('aria-invalid', 'true');
  });

  const LOOKUP = '/api/payments/bills/public-lookup';
  const lookups = () => fetchMock.mock.calls.map(([url]) => String(url)).filter((url) => url.startsWith(LOOKUP));

  it('opens the bill named in the address for its signed-in owner', async () => {
    responses[LOOKUP] = { body: [BILL] };
    window.history.replaceState(null, '', '/pay?ref=UTIL-1');
    render(<PayBillsPublicTab />);
    expect(await screen.findByText('Still due: $60.00')).toBeInTheDocument();
    expect(lookups()).toEqual([`${LOOKUP}?q=UTIL-1`]);
  });

  it('asks anyone else for the second detail instead of saying the bill was not found', async () => {
    responses[LOOKUP] = { body: [] };
    window.history.replaceState(null, '', '/pay?ref=UTIL-1');
    render(<PayBillsPublicTab />);
    expect(await screen.findByText('To see bill UTIL-1, enter a second detail from it.')).toBeInTheDocument();
    expect(screen.queryByText(/No matching/)).toBeNull();
  });

  it('shows the paid bill on return, without its second detail in the address', async () => {
    const leave = vi.fn();
    vi.stubGlobal('location', new Proxy(window.location, {
      get: (target, key) => (key === 'assign' ? leave : Reflect.get(target, key, target)),
    }));
    responses[LOOKUP] = { body: [BILL] };
    responses['/api/payments/checkout'] = { body: { checkout_url: 'https://checkout.example/c/1' } };
    const first = render(<><ConfirmDialogHost /><PayBillsPublicTab /></>);
    fireEvent.change(screen.getByLabelText(/Account # or Reference/), { target: { value: 'UTIL-1' } });
    fireEvent.change(screen.getByLabelText('Second detail from your bill'), { target: { value: 'Payer' } });
    fireEvent.click(screen.getByRole('button', { name: 'Look Up Balance' }));
    fireEvent.click(await screen.findByRole('button', { name: 'Pay Online for bill UTIL-1' }));
    await waitFor(() => expect(sessionStorage.length).toBe(1));
    first.unmount();
    fetchMock.mockClear();

    responses['/api/payments/verify-session'] = { body: { paid: true } };
    responses[LOOKUP] = { body: [{ ...BILL, payment_status: 'paid', amount_paid: '$100.00', balance_due: '$0.00' }] };
    window.history.replaceState(null, '', '/pay?payment=success&session_id=cs_1&ref=UTIL-1');
    render(<PayBillsPublicTab />);
    expect(await screen.findByRole('link', { name: /PDF receipt for bill UTIL-1/ })).toHaveAttribute('href', '/api/payments/public/bills/UTIL-1/receipt.pdf?verify=Payer');
    // The payment is recorded first, so the bill comes back paid.
    const asked = fetchMock.mock.calls.map(([url]) => String(url)).filter((url) => !url.endsWith('/config'));
    expect(asked).toEqual(['/api/payments/verify-session', `${LOOKUP}?q=UTIL-1&verify=Payer`]);
    expect(window.location.search).toBe('?ref=UTIL-1');
    expect(sessionStorage.length).toBe(0);
  });

  it.each([
    ['another bill', () => keepProofForReturn('UTIL-2', 'Payer')],
    ['a tab whose user signed out', () => { keepProofForReturn('UTIL-1', 'Payer'); clearClientSessionCaches(); }],
    ['more than half an hour ago', () => {
      vi.spyOn(Date, 'now').mockReturnValueOnce(1000);
      keepProofForReturn('UTIL-1', 'Payer');
    }],
  ])('does not use a second detail kept for %s', async (_, keep) => {
    keep();
    responses[LOOKUP] = { body: [] };
    window.history.replaceState(null, '', '/pay?ref=UTIL-1');
    render(<PayBillsPublicTab />);
    await screen.findByText(/To see bill UTIL-1/);
    expect(lookups()).toEqual([`${LOOKUP}?q=UTIL-1`]);
  });

  it.each([
    [{ body: { paid: true } }, 'Payment received. Thank you!', ''],
    [{ body: { paid: false } }, /still processing/, ''],
    [{ body: { paid: true, credited: false } }, /could not be applied\. Do not pay again/, ''],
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
  const contests = () => globalThis.fetch.mock.calls
    .filter(([url]) => url === '/api/payments/public/bills/contest').map(([, opts]) => JSON.parse(opts.body));

  beforeEach(() => {
    vi.restoreAllMocks();
    forgetKnownContact();
    window.history.replaceState(null, '', '/pay');
  });

  it('looks up citation, renders pre-filled CPTeller Pay Online link, and submits online contest', async () => {
    vi.spyOn(globalThis, 'fetch').mockImplementation(async (url, opts) => {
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
              amount_due: '35.00', balance_due: '$35.00',
              due_date: '2026-12-31',
              payment_status: 'unpaid',
              dispute_status: '',
            },
          ],
        };
      }
      if (url === '/api/payments/public/bills/contest' && opts?.method === 'POST') {
        return { ok: true, json: async () => ({ id: 1, reference_number: 'CIT-2026-0055', dispute_status: 'contested' }) };
      }
      return { ok: true, json: async () => ({}) };
    });

    render(<PayBillsPublicTab />);

    const input = screen.getByLabelText(/Account # or Reference/);
    fireEvent.change(input, { target: { value: 'CIT-2026-0055' } });
    fireEvent.click(screen.getByRole('button', { name: /Look Up/i }));

    expect(await screen.findByText('CIT-2026-0055')).toBeInTheDocument();

    const payLink = screen.getByRole('link', { name: /^Pay Online/i });
    expect(payLink.getAttribute('href')).toContain('Account=%7ECIT-2026-0055');
    expect(payLink.getAttribute('href')).toContain('Comments=CIT-2026-0055');

    fireEvent.click(screen.getByRole('button', { name: 'Contest citation CIT-2026-0055' }));
    expect(screen.getByRole('heading', { name: 'Contest Citation CIT-2026-0055' })).toHaveFocus();
    fireEvent.change(screen.getByLabelText(/Reason for Contest/), { target: { value: 'Permit was visible on dashboard.' } });
    refuseWithoutContact('contact_email', 'contact_phone');
    fireEvent.click(screen.getByRole('button', { name: 'Continue' }));
    fireEvent.click(await screen.findByRole('button', { name: 'Send Request' }));
    // The city refuses it, and the form is back with both fields marked.
    expect(await screen.findByRole('alert')).toHaveTextContent(CONTACT_NEEDED);
    expect(screen.getByLabelText('Phone')).toHaveAttribute('aria-invalid', 'true');
    globalThis.fetch.mockClear();

    fireEvent.change(screen.getByLabelText('Phone'), { target: { value: '651-555-0100' } });
    fireEvent.click(screen.getByRole('button', { name: 'Continue' }));
    await waitFor(() => expect(screen.getByRole('heading', { name: 'Check your answers' })).toHaveFocus());
    expect(screen.getByText('$35.00')).toBeInTheDocument();
    expect(contests()).toEqual([]);

    // Changing one answer keeps the others.
    fireEvent.click(screen.getByRole('button', { name: 'Change email' }));
    const email = screen.getByLabelText('Email');
    expect(email).toHaveFocus();
    expect(screen.getByLabelText(/Reason for Contest/)).toHaveValue('Permit was visible on dashboard.');
    expect(screen.getByLabelText('Phone')).toHaveValue('651-555-0100');
    fireEvent.change(email, { target: { value: 'jordan@example.com' } });
    fireEvent.click(screen.getByRole('button', { name: 'Continue' }));
    fireEvent.click(await screen.findByRole('button', { name: 'Send Request' }));

    const sent = await screen.findByRole('heading', { name: /request sent for CIT-2026-0055/ });
    await waitFor(() => expect(sent).toHaveFocus());
    expect(contests()).toEqual([{
      reference_number: 'CIT-2026-0055', verify: '', reason: 'Permit was visible on dashboard.',
      contact_email: 'jordan@example.com', contact_phone: '651-555-0100',
    }]);
  });

  it('goes back to the field when the server refuses an answer', async () => {
    const citation = { id: 2, bill_type: 'citation', reference_number: 'CIT-1', amount_due: '$35.00', balance_due: '$35.00', payment_status: 'unpaid', dispute_status: '' };
    vi.spyOn(globalThis, 'fetch').mockImplementation(async (url) => {
      if (String(url).startsWith('/api/payments/bills/public-lookup')) return Response.json([citation]);
      if (url === '/api/payments/public/bills/contest') {
        return Response.json({ detail: [{ loc: ['body', 'contact_phone'], msg: 'Value error, Enter a phone number, such as 651-555-0100' }] }, { status: 422 });
      }
      return Response.json({});
    });
    window.history.replaceState(null, '', '/pay?ref=CIT-1');
    render(<PayBillsPublicTab me={{ email: 'pat@example.com' }} />);
    fireEvent.click(await screen.findByRole('button', { name: 'Contest citation CIT-1' }));
    expect(screen.getByLabelText('Email')).toHaveValue('pat@example.com');
    fireEvent.change(screen.getByLabelText(/Reason for Contest/), { target: { value: 'Not my car' } });
    fireEvent.change(screen.getByLabelText('Phone'), { target: { value: 'call me' } });
    fireEvent.click(screen.getByRole('button', { name: 'Continue' }));
    fireEvent.click(await screen.findByRole('button', { name: 'Send Request' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Enter a phone number');
    await waitFor(() => expect(screen.getByLabelText('Phone')).toHaveFocus());
    expect(screen.getByLabelText(/Reason for Contest/)).toHaveValue('Not my car');
  });
});

describe('online contest switched off', () => {
  const citation = { id: 2, bill_type: 'citation', reference_number: 'CIT-1', amount_due: '$35.00', balance_due: '$35.00', payment_status: 'unpaid', dispute_status: '' };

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
