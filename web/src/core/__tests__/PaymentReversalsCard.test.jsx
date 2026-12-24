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
import { serveApi } from '../../test/api.js';
import PaymentReversalsCard from '../PaymentReversalsCard.jsx';

const mockApi = vi.fn();
vi.mock('../api.js', async (original) => ({ ...(await original()), api: (...args) => mockApi(...args) }));

beforeEach(() => {
  mockApi.mockReset();
});

describe('PaymentReversalsCard', () => {
  it('lists a disputed payment until staff say what was done', async () => {
    let open = [{ id: 4, kind: 'dispute', item_type: 'permit', item_id: 9, reference_number: 'P-9', amount: '$50.00', currency: 'usd', reason: 'fraudulent', stripe_id: 'dp_1' }];
    const path = '/api/payments/reversals/4/resolve';
    serveApi(mockApi, { '/api/payments/reversals': () => open, [`POST ${path}`]: () => { open = []; return {}; } }, { fallback: [], anyQuery: true });
    render(<PaymentReversalsCard />);
    expect(await screen.findByText('Disputed')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Mark $50.00 for Permit P-9 as handled' }));
    fireEvent.change(screen.getByLabelText(/^What was done/), { target: { value: ' Sent our evidence ' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save' }));
    await waitFor(() => expect(screen.queryByText('Disputed')).toBeNull());
    const [, sent] = mockApi.mock.calls.find(([p]) => p === path);
    expect(JSON.parse(sent.body)).toEqual({ note: 'Sent our evidence' });
  });
});
