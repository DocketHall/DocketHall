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
import { render, screen, fireEvent, waitFor, cleanup } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import SpotsPublicSection from '../SpotsPublicSection.jsx';
import { periodPayload } from '../../modules/calendar/SpotPeriodsPanel.jsx';

const period = {
  id: 7, name: '2031 season', on_sale: true, price_cents: 4000, hold_minutes: 10, fields: [], waiver_text: '',
  sales_open_at: '2030-03-01T08:00', starts_at: '2031-04-01T00:00', ends_at: '2031-10-31T23:59',
  maps: [{ id: 3, name: 'Harbor' }],
};
const layout = {
  id: 3, name: 'Harbor', description: '',
  groups: [{ id: 1, label: 'North', pos_row: 1, pos_col: 1, spots: [
    { id: 11, label: '1', row: 1, col: 1, price_cents: 4000, state: 'open' },
    { id: 12, label: '2', row: 1, col: 2, price_cents: 4000, state: 'taken' },
  ] }],
};

function mockFetch(overrides = {}) {
  const calls = [];
  vi.stubGlobal('fetch', vi.fn((url, opts) => {
    calls.push([url, opts]);
    const body = url.endsWith('/public') ? { periods: [{ ...period, ...overrides }] } : layout;
    return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve(body) });
  }));
  return calls;
}

afterEach(() => { cleanup(); vi.unstubAllGlobals(); sessionStorage.clear(); });

describe('SpotsPublicSection', () => {
  it('says each spot’s state in words and lets only open ones be picked', async () => {
    mockFetch();
    render(<SpotsPublicSection stripeEnabled />);
    const open = await screen.findByRole('button', { name: 'Spot 1, North, open' });
    expect(screen.getByRole('button', { name: 'Spot 2, North, taken' })).toBeDisabled();
    fireEvent.click(open);
    expect(screen.getByRole('button', { name: 'Spot 1, North, selected' })).toHaveAttribute('aria-pressed', 'true');
    expect(screen.getByRole('button', { name: 'Hold for 10 minutes' })).toBeInTheDocument();
  });

  it('offers the open spots as a list', async () => {
    mockFetch();
    render(<SpotsPublicSection stripeEnabled />);
    fireEvent.click(await screen.findByRole('button', { name: 'Show as a list' }));
    expect(screen.getByRole('checkbox', { name: 'Spot 1' })).toBeEnabled();
    expect(screen.queryByRole('checkbox', { name: 'Spot 2' })).not.toBeInTheDocument();
  });

  it('shows the diagram but sells nothing before sales open', async () => {
    mockFetch({ on_sale: false });
    render(<SpotsPublicSection stripeEnabled />);
    expect(await screen.findByText(/Sales open/)).toBeInTheDocument();
    await waitFor(() => expect(screen.getByRole('button', { name: 'Spot 1, North, open' })).toBeDisabled());
  });
});

describe('paying later', () => {
  it('is offered without card payments and shows the deadline', async () => {
    sessionStorage.setItem('dockethall_spot_order', 'SPT-2');
    const later = { ...period, pay_later_days: 7, pay_later_instructions: 'Use the drop box.' };
    const order = {
      status: 'awaiting_payment', order_number: 'SPT-2', total_cents: 4000, pay_by: '2031-03-08', period: later,
      bookings: [{ id: 1, map_name: 'Harbor', spot_label: '1' }],
    };
    vi.stubGlobal('fetch', vi.fn((url) => Promise.resolve({
      ok: true, status: 200,
      json: () => Promise.resolve(url.includes('/orders/') ? order : url.endsWith('/public') ? { periods: [later] } : layout),
    })));
    render(<SpotsPublicSection stripeEnabled={false} />);
    expect(await screen.findByText(/Pay \$40\.00 by March 8, 2031/)).toBeInTheDocument();
    expect(screen.getByText('Use the drop box.')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Reserve another spot' }));
    await waitFor(() => expect(screen.getByRole('button', { name: 'Spot 1, North, open' })).toBeEnabled());
  });
});

describe('returning from checkout', () => {
  it('hides the payment form until the payment has been looked up', async () => {
    sessionStorage.setItem('dockethall_spot_order', 'SPT-1');
    window.history.replaceState({}, '', '/calendar?payment=success&session_id=cs_test_1');
    const order = { status: 'held', order_number: 'SPT-1', hold_expires_at: '2030-01-01T00:00:00Z', total_cents: 4000, bookings: [], period };
    vi.stubGlobal('fetch', vi.fn((url) => Promise.resolve({
      ok: true, status: 200, json: () => Promise.resolve(url.includes('/orders/') ? order : { periods: [] }),
    })));
    render(<SpotsPublicSection stripeEnabled />);
    expect(await screen.findByText('Confirming your payment…')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /^Pay/ })).not.toBeInTheDocument();
    window.history.replaceState({}, '', '/');
  });
});

describe('periodPayload', () => {
  it('turns dollars into cents and gives new questions unique keys', () => {
    const body = periodPayload({
      name: 'Show', price: '12.50', hold_minutes: '5', map_ids: [1],
      fields: [
        { key: '', label: 'Boat color', type: 'text', options: '', required: true },
        { key: '', label: 'Boat color', type: 'select', options: 'Red, Blue ,', required: false },
      ],
    });
    expect(body.price_cents).toBe(1250);
    expect(body.fields.map((f) => f.key)).toEqual(['boat_color', 'boat_color_2']);
    expect(body.fields[1].options).toEqual(['Red', 'Blue']);
  });
});
