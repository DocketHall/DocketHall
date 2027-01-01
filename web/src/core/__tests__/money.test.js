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
import { amountError } from '../amountFields.js';
import { dayPrice, feeWithTotal, formatCents, isOneAmount, moneyText, readCents } from '../money.js';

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

it.each([[123450, '$1,234.50'], [-500, '-$5.00'], ['250', '$2.50'], [0, '$0.00'], [null, '$0.00']])('shows %j cents as %s', (cents, shown) => {
  expect(formatCents(cents)).toBe(shown);
});

describe('moneyText', () => {
  it.each([['12000', '$12,000.00'], [' $1,234.5 ', '$1,234.50'], ['0', '$0.00'], ['', ''], [undefined, ''], ['$50 per hour', '$50 per hour']])(
    'shows %j as %j', (typed, shown) => { expect(moneyText(typed)).toBe(shown); },
  );
});

describe('what a resident is told a rental costs', () => {
  it('adds up a fee and its deposit', () => {
    expect(feeWithTotal({ fee_text: '$100.00 + $50.00 deposit', total_cents: 15000 })).toBe('$100.00 + $50.00 deposit, $150.00 in all');
    expect(feeWithTotal({ fee_text: '$100.00', total_cents: 10000 })).toBe('$100.00');
    expect(feeWithTotal({ fee_text: 'ages 6+', total_cents: 0 })).toBe('ages 6+');
  });

  it.each(['', '$0.00', '$0', '00', ' free ', 'Free', undefined])('calls a daily price of %j free', (fee) => {
    expect(dayPrice(fee, ' per day')).toBe('Free');
  });

  it('keeps any other price as written', () => {
    expect(dayPrice('$50.00', '/day')).toBe('$50.00/day');
    expect(dayPrice('$0.50', '/day')).toBe('$0.50/day');
  });
});

describe('amountError', () => {
  const said = (...args) => amountError(...args)?.detail.map(({ loc, msg }) => [loc.at(-1), msg]) ?? null;

  it.each([[{ fee: '$1,500' }], [{ fee: '0' }], [{ fee: '' }], [{ fee: null, bond: '12.50' }]])('takes one amount, or nothing: %j', (fields) => {
    expect(amountError(fields)).toBeNull();
  });

  it('names each field that holds no single amount', () => {
    const wrong = 'Enter one amount, such as $1,500, or leave it empty';
    expect(said({ fee: '10 or 20', bond: '5', tax: 'free' })).toEqual([['fee', wrong], ['tax', wrong]]);
  });

  it('does not let a needed amount be left empty', () => {
    const wrong = 'Enter one amount, such as $1,500';
    expect(said({ fee: ' ', bond: '' }, ['fee'])).toEqual([['fee', wrong]]);
    expect(said({ fee: 'ten' }, ['fee'])).toEqual([['fee', wrong]]);
    expect(said({ fee: '0' }, ['fee'])).toBeNull();
  });
});
