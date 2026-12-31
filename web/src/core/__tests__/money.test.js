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
import amounts from '../../../../tests/fixtures/amount_texts.json';
import { dayPrice, feeCents, feeText, feeWithTotal, isOneAmount, moneyText, readCents } from '../money.js';

describe('a fee as the server writes it', () => {
  it.each([['$1,234.50', 123450], ['$50.00 + $100.00 deposit', 15000], ['$0.00 + $25.00 deposit', 2500], ['$0.00', 0], ['', 0], [undefined, 0]])(
    'asks with %j for %j cents', (fee, cents) => { expect(feeCents(fee)).toBe(cents); },
  );

  it('is free when nothing is due', () => {
    expect([feeText('$0.00'), feeText(''), feeText('$5.00 + $1.00 deposit')]).toEqual(['Free', 'Free', '$5.00 + $1.00 deposit']);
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
  });

  it.each(['', '$0.00', undefined])('calls a daily price of %j free', (fee) => {
    expect(dayPrice(fee, ' per day')).toBe('Free');
  });

  it('keeps any other price as written', () => {
    expect(dayPrice('$50.00', '/day')).toBe('$50.00/day');
    expect(dayPrice('$0.50', '/day')).toBe('$0.50/day');
  });
});
