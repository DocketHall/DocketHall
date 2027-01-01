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
import { describe, expect, it } from 'vitest';
import { permitFeeTotals } from '../permitQueueFilter.js';
import PermitUseCard from '../public/PermitUseCard.jsx';
import FeeStrip from '../workspace/FeeStrip.jsx';

const fees = (over) => ({ fee_summary: { fees_assessed_cents: 10000, payments_cents: 0, waivers_cents: 0, balance_due_cents: 0, ...over } });

describe('the totals above the permit list', () => {
  it('add up when a permit is overpaid, waived or not collected', () => {
    expect(permitFeeTotals([
      fees({ payments_cents: 15000, overpaid_cents: 5000 }),
      fees({ payments_cents: 6000, waivers_cents: 4000 }),
      fees({ payments_cents: 3000, balance_due_cents: 7000 }),
      fees({ payments_cents: 2000, not_collected_cents: 8000 }),
      { fee_summary: undefined },
    ])).toEqual({
      total: '$400.00',
      parts: 'Paid: $260.00 · Unpaid: $70.00 · Waived: $40.00 · Not collected: $80.00 · Less overpaid: $50.00',
    });
  });

  it('leave out what no permit has', () => {
    expect(permitFeeTotals([fees({ payments_cents: 10000 })]).parts).toBe('Paid: $100.00 · Unpaid: $0.00');
  });
});

describe('the fees on an open permit', () => {
  const amount = (label) => screen.queryByText(`${label}:`)?.parentElement.textContent;
  const show = (over) => render(<FeeStrip permit={{ id: 1, status: 'issued', payment_status: 'unpaid', fee_amount: '75', ...over }} />);

  it('show paid, waived and not collected apart', () => {
    show(fees({ payments_cents: 5000, waivers_cents: 2000, not_collected_cents: 3000 }));
    expect([amount('Total Paid'), amount('Waived'), amount('Not Collected')]).toEqual(['Total Paid: $50.00', 'Waived: $20.00', 'Not Collected: $30.00']);
  });

  it('leave out what there is none of', () => {
    show(fees({ payments_cents: 5000 }));
    expect([amount('Waived'), amount('Not Collected')]).toEqual([undefined, undefined]);
  });
});

it.each([['construction', ' (if a contractor does the work)'], ['annual_license', '']])('the card of a %s item says who brings insurance', (kind, who) => {
  render(<PermitUseCard u={{ id: 1, name: 'Deck', requires_plans: true, requires_coi: true }} type={{ kind }} />);
  expect(screen.getByText('Bring:').parentElement.textContent).toBe(`Bring: Plans, Certificate of insurance${who}`);
});

it('the card of a permit item says what applying costs, as the server words it', () => {
  // The card once named the listed fee while the application charged the category's.
  render(<PermitUseCard u={{ id: 1, name: 'Deck', fee_text: '$75.00', apply_fee_text: '$120.00' }} type={{ pricing_mode: 'fixed_instant', base_fee_cents: 12000 }} />);
  expect(screen.getByText('$120.00')).toBeInTheDocument();
  expect(screen.queryByText('$75.00')).toBeNull();
});
