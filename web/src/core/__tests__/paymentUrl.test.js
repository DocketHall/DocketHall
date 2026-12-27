import { describe, expect, it } from 'vitest';
import { hasPayableFee } from '../money.js';
import { buildPaymentUrl } from '../paymentUrl.js';

describe('buildPaymentUrl', () => {
  const CP_TELLER = 'https://secure.cpteller.com/terminal/portal/?op=DEMO';
  const sent = (cents, payer) => Object.fromEntries(new URL(buildPaymentUrl(CP_TELLER, 'PRM-2026-0042', cents, payer)).searchParams);

  it('fills in the reference number and the amount', () => {
    const reference = { op: 'DEMO', Account: '~PRM-2026-0042', Comments: 'PRM-2026-0042' };
    expect(sent(12000)).toEqual({ ...reference, Amount: '120.00' });
    expect(sent(123456)).toEqual({ ...reference, Amount: '1234.56' });
    expect(sent(0)).toEqual(reference);
  });

  it('fills in known payer details for CP Teller without locking them', () => {
    expect(sent(15100, {
      name: 'Alex Jordan',
      address1: '123 Main St',
      city: 'Birchwood',
      state: 'MN',
      zip_code: '55110',
      email: 'alex@example.org',
      phone: '651-555-0100',
    })).toEqual({
      op: 'DEMO',
      Account: '~PRM-2026-0042',
      Comments: 'PRM-2026-0042',
      Amount: '151.00',
      FirstName: 'Alex',
      LastName: 'Jordan',
      Address1: '123 Main St',
      City: 'Birchwood',
      State: 'MN',
      ZipCode: '55110',
      Email: 'alex@example.org',
      Phone: '651-555-0100',
    });
  });

  it('returns other payment pages unchanged even when payer details are given', () => {
    expect(buildPaymentUrl('https://pay.example.org/', 'PRM-2026-0042', 12000, {
      name: 'Alex Jordan',
      email: 'alex@example.org',
    })).toBe('https://pay.example.org/');
  });
});

describe('hasPayableFee', () => {
  it('returns false for empty, TBD, or zero amounts', () => {
    expect(hasPayableFee('')).toBe(false);
    expect(hasPayableFee(null)).toBe(false);
    expect(hasPayableFee('TBD')).toBe(false);
    expect(hasPayableFee('$0')).toBe(false);
    expect(hasPayableFee('$0.00')).toBe(false);
  });

  it('returns true for positive dollar amounts', () => {
    expect(hasPayableFee('$125.00')).toBe(true);
    expect(hasPayableFee('153.25')).toBe(true);
    expect(hasPayableFee('$120 + $3,500 refundable escrow')).toBe(true);
  });
});
