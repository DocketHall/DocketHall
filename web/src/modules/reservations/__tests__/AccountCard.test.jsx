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
import { render, screen } from '@testing-library/react';
import { expect, it } from 'vitest';
import AccountCard from '../AccountCard.jsx';

it('asks for no payment for a reservation that has ended', () => {
  const one = (id, status, payment_status = 'unpaid') => ({
    id, status, payment_status, reservation_number: `RES-${id}`, facility_name: 'Hall', event_date: '2031-05-01', fee_text: '$50.00', total_cents: 5000,
  });
  render(<AccountCard user={{}} items={[one(1, 'approved'), one(2, 'declined'), one(3, 'cancelled'), one(4, 'cancelled', 'paid')]} />);
  const line = (id) => screen.getByText(`RES-${id}`).closest('tr');
  expect(line(1)).toHaveTextContent('Unpaid');
  expect(line(2)).not.toHaveTextContent('Unpaid');
  expect(line(3)).not.toHaveTextContent('Unpaid');
  expect(line(4)).toHaveTextContent('Paid');
});
