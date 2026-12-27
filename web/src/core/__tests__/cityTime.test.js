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

import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { cityMoment, setCityZone, toCityInput, todayIso, weekday } from '../cityTime.js';
import { formatDate, formatLocalDate } from '../format.js';
import { applyTheme } from '../theme.js';

const here = Intl.DateTimeFormat().resolvedOptions().timeZone;
beforeEach(() => applyTheme({ city_timezone_effective: 'America/Chicago' }));
afterEach(() => { setCityZone(here); vi.useRealTimers(); });

describe('the clock of the city', () => {
  it('writes moments by the clock of the city, wherever they are read', () => {
    expect(formatDate('2027-01-07T02:30:00Z')).toBe('6 Jan 2027, 8:30 PM');
    expect(formatLocalDate('2027-01-07T02:30:00Z')).toBe('6 Jan 2027');
    setCityZone('Asia/Tokyo');
    expect(formatDate('2027-01-07T02:30:00Z')).toBe('7 Jan 2027, 11:30 AM');
    expect(formatDate('2027-01-07T15:00:00Z')).toBe('8 Jan 2027, 12:00 AM');
  });

  it('knows the day in the city', () => {
    vi.useFakeTimers({ now: new Date('2027-01-07T02:30:00Z') });
    expect(todayIso()).toBe('2027-01-06');
  });

  it.each([
    ['2027-01-06T18:00', '2027-01-07T00:00:00.000Z'],
    ['2027-07-06T18:00', '2027-07-06T23:00:00.000Z'],
    ['2027-03-14T01:30', '2027-03-14T07:30:00.000Z'], // the clocks change at 02:00
    ['2027-03-14T03:30', '2027-03-14T08:30:00.000Z'],
    ['2027-11-07T00:30', '2027-11-07T05:30:00.000Z'],
    ['2027-11-07T02:30', '2027-11-07T08:30:00.000Z'],
  ])('reads %s as a time in the city, and gives it back', (typed, moment) => {
    expect(cityMoment(typed).toISOString()).toBe(moment);
    expect(toCityInput(moment)).toBe(typed);
  });

  it('gives nothing for text that is no time', () => {
    expect(cityMoment('soon').getTime()).toBeNaN();
    expect(toCityInput('soon')).toBe('');
    expect(toCityInput(null)).toBe('');
  });

  it('keeps the last zone when a name is missing or unknown', () => {
    setCityZone('');
    setCityZone('Nowhere/Town');
    expect(formatDate('2027-01-07T02:30:00Z')).toBe('6 Jan 2027, 8:30 PM');
  });

  it('names the day of the week without shifting it', () => {
    expect(weekday('2027-01-06')).toBe('Wednesday');
  });
});
