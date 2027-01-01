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
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { serveApi, sentBody } from '../../test/api.js';
import { ToastProvider } from '../toast.jsx';
import UnappliedPaymentsCard from '../UnappliedPaymentsCard.jsx';

const mockApi = vi.fn();
vi.mock('../api.js', async (original) => ({ ...(await original()), api: (await import('../../test/checkAnswer.js')).checked((...args) => mockApi(...args)) }));

const calls = (path) => mockApi.mock.calls.filter(([p]) => p === path).map(([, o]) => sentBody(o));
const serve = (routes) => serveApi(mockApi, routes, { fallback: [], anyQuery: true });

beforeEach(() => {
  mockApi.mockReset();
  window.history.replaceState(null, '', '/app/license-fees');
});

describe('UnappliedPaymentsCard', () => {
  it('applies a held payment to the bill staff choose', async () => {
    let open = [{ id: 7, item_type: 'bill', item_id: 1, reference_number: 'UTIL-1', amount: '$50.00', currency: 'usd', reason: 'bill is waived', session_id: 'cs_1' }];
    const path = '/api/payments/unapplied/7/resolve';
    serve({ '/api/payments/unapplied': () => open, [`POST ${path}`]: () => { open = []; return {}; } });
    render(<UnappliedPaymentsCard />);
    expect(await screen.findByText('bill is waived')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Resolve payment of $50.00 for Bill UTIL-1' }));
    fireEvent.change(screen.getByLabelText(/^Bill reference #/), { target: { value: ' UTIL-2 ' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save' }));
    await waitFor(() => expect(screen.queryByText('bill is waived')).toBeNull());
    expect(calls(path)).toEqual([{ action: 'apply_to_bill', note: '', reference_number: 'UTIL-2' }]);
  });

  const ROW = { id: 7, item_type: 'bill', item_id: 1, reference_number: 'UTIL-1', amount: '$50.00', currency: 'usd', reason: 'bill is waived', session_id: 'cs_1' };
  const resolve = async () => {
    render(<ToastProvider><UnappliedPaymentsCard /></ToastProvider>);
    fireEvent.click(await screen.findByRole('button', { name: /^Resolve payment of/ }));
  };

  it('shows nothing when no payment waits, and says when that is not known', async () => {
    let fail = true;
    serve({ '/api/payments/unapplied': () => { if (fail) throw new Error('Database is busy'); return []; } });
    const { container } = render(<UnappliedPaymentsCard />);
    expect(await screen.findByRole('alert')).toHaveTextContent('Database is busy');
    fail = false;
    fireEvent.click(screen.getByRole('button', { name: 'Try Again' }));
    await waitFor(() => expect(container).toBeEmptyDOMElement());
  });

  it.each([['usd', '$50.00'], ['cad', '$50.00 CAD'], ['', '$50.00']])('names a currency other than dollars: %j', async (currency, amount) => {
    serve({ '/api/payments/unapplied': [{ ...ROW, currency }] });
    render(<UnappliedPaymentsCard />);
    await screen.findByRole('table');
    expect(screen.getAllByRole('cell')[2].textContent).toBe(amount);
  });

  it.each([['refunded', false], ['other', true]])('asks for no bill when the payment was %s, and for a note: %s', async (action, noteNeeded) => {
    serve({ '/api/payments/unapplied': [ROW], 'POST /api/payments/unapplied/7/resolve': {} });
    await resolve();
    fireEvent.change(screen.getByLabelText(/^Bill reference #/), { target: { value: 'UTIL-2' } });
    fireEvent.change(screen.getByLabelText('What was done?'), { target: { value: action } });
    expect(screen.queryByLabelText(/^Bill reference #/)).toBeNull();
    const note = screen.getByLabelText(noteNeeded ? 'Note (required)' : 'Note (optional)');
    expect(note.required).toBe(noteNeeded);
    fireEvent.change(note, { target: { value: ' Called the payer ' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save' }));
    expect(await screen.findByText('Payment resolved')).toBeInTheDocument();
    expect(calls('/api/payments/unapplied/7/resolve')).toEqual([{ action, note: 'Called the payer' }]);
    expect(screen.queryByRole('button', { name: 'Save' })).toBeNull();
  });

  it('closes the form without saving', async () => {
    serve({ '/api/payments/unapplied': [ROW] });
    await resolve();
    fireEvent.click(screen.getByRole('button', { name: 'Cancel' }));
    expect(screen.queryByLabelText('What was done?')).toBeNull();
    expect(calls('/api/payments/unapplied/7/resolve')).toEqual([]);
  });
});
