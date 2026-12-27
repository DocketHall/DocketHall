import { describe, expect, it } from 'vitest';
import cases from '../../../../../tests/fixtures/rental_prices.json';
import { feeCents } from '../../../core/money.js';
import { rentalPrice } from '../public/rentalPrice.js';

describe('the total of a rental request', () => {
  const hall = { daily_fee: '$75.00', hourly_fee: '$25.00', deposit_amount: '$100.00' };

  it.each(cases)('is what the server charges for $hall, $mode, $from to $to', ({ hall: [daily_fee, hourly_fee, deposit_amount], mode, from, to, cents }) => {
    expect(feeCents(rentalPrice({ daily_fee, hourly_fee, deposit_amount }, mode, from, to).total)).toBe(cents);
  });

  it('adds the deposit to the day or the hours', () => {
    expect(rentalPrice(hall, 'full_day', '', '').total).toBe('$175.00');
    expect(rentalPrice(hall, 'hourly', '18:00', '20:00').total).toBe('$150.00');
  });

  it.each([['10:00', '11:20', '1 hour 20 minutes'], ['10:00', '10:45', '45 minutes'], ['10:00', '12:00', '2 hours'], ['10:00', '10:01', '1 minute']])(
    'says how long %s to %s is', (from, to, words) => {
      expect(rentalPrice({ ...hall, deposit_amount: '' }, 'hourly', from, to).detail).toBe(words);
    });

  it('never charges more for some hours than for the day', () => {
    const four = rentalPrice(hall, 'hourly', '09:00', '13:00');
    expect(four.total).toBe('$175.00');
    expect(four.detail).toContain('full-day price');
  });

  it('gives no total until the hours make sense', () => {
    expect(rentalPrice(hall, 'hourly', '13:00', '09:00')).toBeNull();
  });
});
