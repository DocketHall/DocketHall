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
import { csvCell, toCsv } from '../csv.js';

describe('csv', () => {
  it('neutralizes cells a spreadsheet would treat as formulas', () => {
    for (const text of ['=1+1', '+1', '@SUM(A1)', '-1+2', '\t=1', ' =1']) {
      expect(csvCell(text)).toBe(`"'${text}"`);
    }
  });

  it('neutralizes a list or an object that turns into a formula', () => {
    expect(csvCell(['=1+1', 'b'])).toBe('"\'=1+1,b"');
    expect(csvCell({ toString: () => '@SUM(A1)' })).toBe('"\'@SUM(A1)"');
    expect(csvCell(-1e-9)).toBe('"-1e-9"');
  });

  it('keeps ordinary text, negative numbers and zero', () => {
    expect(csvCell('Smith, "Al"')).toBe('"Smith, ""Al"""');
    expect(csvCell('-12.50')).toBe('"-12.50"');
    expect(csvCell(0)).toBe('"0"');
    expect(csvCell(null)).toBe('""');
    expect(toCsv([['a', 'b'], [1, undefined]])).toBe('"a","b"\r\n"1",""');
  });
});
