import { expect, it } from 'vitest';
import { averageDays } from '../averageDays.js';

it.each([[null, '—'], [undefined, '—'], [0, 'Under 1 day'], [0.9, 'Under 1 day'], [2, '2 days'], [6.5, '6.5 days']])('writes an average of %s as %s', (days, text) => {
  expect(averageDays(days)).toBe(text);
});

it('can use a short unit', () => {
  expect(averageDays(6.5, 'd')).toBe('6.5d');
});
