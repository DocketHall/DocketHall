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
import { describe, expect, it } from 'vitest';
import { render, screen } from '@testing-library/react';
import account from '../account.jsx';
import AccountCard from '../AccountCard.jsx';

describe('spots My Account part', () => {
  it('exposes tile, tab, and link to reserve a spot', () => {
    const [tile] = account.tiles({ counts: { spot_orders: 2 } });
    expect(tile).toMatchObject({ label: 'Spot Rentals', value: 2, tab: 'spots' });
    expect(account.tab).toMatchObject({ id: 'spots', label: 'Spot Rentals', list: 'spot_orders' });
    expect(account.links()).toEqual([{ label: 'Reserve a Spot →', href: '/reserve' }]);
  });

  it('shows a link to reserve spots when empty', () => {
    render(<AccountCard user={{ email: 'resident@example.com', email_verified: true }} items={[]} />);
    expect(screen.getByRole('link', { name: /Browse Spot Rentals/ })).toHaveAttribute('href', '/reserve');
    expect(screen.getByText(/No spot rentals found for resident@example.com/)).toBeInTheDocument();
  });

  it('shows a View / Pay link for orders awaiting payment', () => {
    render(
      <AccountCard
        user={{ email: 'resident@example.com', email_verified: true }}
        items={[
          {
            id: 1,
            order_number: 'SPOT-100',
            name: '2027 Canoe Rack',
            spots: 'North Rack #4',
            starts_at: '2027-04-01T00:00:00-05:00',
            ends_at: '2027-10-31T23:59:00-05:00',
            total_cents: 4000,
            status: 'awaiting_payment',
            hold_expires_at: '2027-04-10T23:59:00-05:00',
            href: '/reserve/canoe-rack?order=SPOT-100',
          },
        ]}
      />,
    );
    expect(screen.getByText('SPOT-100')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'View / Pay 2027 Canoe Rack, SPOT-100' })).toHaveAttribute('href', '/reserve/canoe-rack?order=SPOT-100');
  });

  it.each([
    [{}, /Add an email address above/],
    [{ email: 'pat@example.com', email_verified: false }, /Verify pat@example.com above/],
  ])('says what is missing before rentals can be found', (user, said) => {
    render(<AccountCard user={user} items={[]} />);
    expect(screen.getByText(said)).toBeInTheDocument();
  });

  const order = (fields) => ({
    id: 2, order_number: 'SPOT-200', name: 'Kayak Rack', spots: '#1', starts_at: '2027-04-01T00:00:00-05:00', ends_at: '2027-10-31T23:59:00-05:00',
    total_cents: 125050, status: 'confirmed', hold_expires_at: null, href: '/reserve/kayak?order=SPOT-200', ...fields,
  });
  const showOrder = (fields) => render(<AccountCard user={{ email: 'resident@example.com', email_verified: true }} items={[order(fields)]} />);

  it('offers to pay only while a payment is awaited', () => {
    showOrder({});
    expect(screen.getByRole('link', { name: 'View Kayak Rack, SPOT-200' })).toHaveAttribute('href', '/reserve/kayak?order=SPOT-200');
    expect(screen.getByText('$1,250.50')).toBeInTheDocument();
    expect(screen.queryByText(/Open the link we emailed you/)).toBeNull();
  });

  it('says how to finish a request that is only held', () => {
    showOrder({ status: 'held', href: '' });
    expect(screen.getByText('Open the link we emailed you to finish this request.')).toBeInTheDocument();
    expect(screen.queryByRole('link', { name: /View/ })).toBeNull();
  });
});
