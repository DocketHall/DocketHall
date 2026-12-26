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
import { feeCents, isOneAmount } from '../money.js';

describe('feeCents', () => {
  it.each(cases)('reads "$text" as the server does', ({ text, cents }) => {
    expect(feeCents(text)).toBe(cents);
  });
});

describe('isOneAmount', () => {
  it.each(amounts)('reads "$text" as the server does', ({ text, one }) => {
    expect(isOneAmount(text)).toBe(one);
  });
});
