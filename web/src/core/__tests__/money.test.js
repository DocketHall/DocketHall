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
import { describe, expect, it } from 'vitest';
import cases from '../../../../tests/fixtures/fee_texts.json';
import amounts from '../../../../tests/fixtures/amount_texts.json';
import shownFees from '../../../../tests/fixtures/shown_fees.json';
import { dayPrice, feeCents, feeWithTotal, isOneAmount, moneyText, readCents, shownFee } from '../money.js';

describe('feeCents', () => {
  it.each(cases)('reads "$text" as the server does', ({ text, cents }) => {
    expect(feeCents(text)).toBe(cents);
  });
});

describe('shownFee', () => {
  it.each(shownFees)('shows "$text" as the server does', ({ text, shown }) => {
    expect(shownFee(text)).toBe(shown);
  });

  it('is used in totals and daily prices', () => {
    expect(feeWithTotal('100 + 50 deposit')).toBe('$100.00 + $50.00 deposit, $150.00 in all');
    expect(feeWithTotal('100')).toBe('$100.00');
    expect(dayPrice('75', '/day')).toBe('$75.00/day');
  });
});

describe('isOneAmount', () => {
  it.each(amounts)('reads "$text" as the server does', ({ text, one }) => {
    expect(isOneAmount(text)).toBe(one);
  });
});

describe('readCents', () => {
  it.each([['$1,960.00', 196000], ['.5', 50], ['1.10', 110], ['19.80', 1980], ['0', 0], [' ', null], [undefined, null], ['9999999999999.99', 999999999999999]])(
    'reads %j as %j cents', (text, cents) => { expect(readCents(text)).toBe(cents); },
  );

  it.each(['150 + 100/hr', '1,23', '-5', '10000000000000'])('does not guess at %j', (text) => {
    expect(readCents(text)).toBeNaN();
  });
});

describe('moneyText', () => {
  it.each([['12000', '$12,000.00'], [' $1,234.5 ', '$1,234.50'], ['0', '$0.00'], ['', ''], [undefined, ''], ['$50 per hour', '$50 per hour']])(
    'shows %j as %j', (typed, shown) => { expect(moneyText(typed)).toBe(shown); },
  );
});

describe('what a resident is told a rental costs', () => {
  it('adds up a fee and its deposit', () => {
    expect(feeWithTotal('$100.00 + $50.00 deposit')).toBe('$100.00 + $50.00 deposit, $150.00 in all');
    expect(feeWithTotal('$100.00')).toBe('$100.00');
    expect(feeWithTotal('ages 6+')).toBe('ages 6+');
  });

  it.each(['', 'Free', 'free', '$0', '$0.00', '0', undefined])('calls a daily price of %j free', (fee) => {
    expect(dayPrice(fee, ' per day')).toBe('Free');
  });

  it('keeps any other price as written', () => {
    expect(dayPrice('$50.00', '/day')).toBe('$50.00/day');
    expect(dayPrice('$0.50', '/day')).toBe('$0.50/day');
  });
});
