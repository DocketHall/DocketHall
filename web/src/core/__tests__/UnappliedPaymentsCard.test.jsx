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
    const onResolved = vi.fn();
    render(<UnappliedPaymentsCard onResolved={onResolved} />);
    expect(await screen.findByText('bill is waived')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Resolve payment of $50.00 for Bill UTIL-1' }));
    fireEvent.change(screen.getByLabelText(/^Bill reference #/), { target: { value: ' UTIL-2 ' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save' }));
    await waitFor(() => expect(onResolved).toHaveBeenCalled());
    expect(calls(path)).toEqual([{ action: 'apply_to_bill', note: '', reference_number: 'UTIL-2' }]);
    expect(screen.queryByText('bill is waived')).toBeNull();
  });
});
