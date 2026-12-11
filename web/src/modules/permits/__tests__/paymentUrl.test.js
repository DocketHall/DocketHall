import { describe, expect, it } from 'vitest';
import { buildPermitPaymentUrl, hasPayableFee } from '../paymentUrl.js';

describe('buildPermitPaymentUrl', () => {
  it('pre-fills CP Teller portal query parameters for flat fees', () => {
    const base = 'https://secure.cpteller.com/terminal/portal/?op=DEMO_PORTAL_OP';
    const out = buildPermitPaymentUrl(base, {
      permit_number: 'PRM-2026-0042',
      fee_amount: '$120.00',
      applicant_name: 'Jane Resident',
      property_address: '101 Oakridge Ln',
      applicant_email: 'jane@example.com',
      applicant_phone: '651-555-0100',
    });
    const parsed = new URL(out);
    expect(parsed.searchParams.get('op')).toBe('DEMO_PORTAL_OP');
    expect(parsed.searchParams.get('Account')).toBe('~PRM-2026-0042');
    expect(parsed.searchParams.get('Comments')).toBe('PRM-2026-0042');
    expect(parsed.searchParams.get('Amount')).toBe('120.00');
    expect(parsed.searchParams.get('FirstName')).toBe('Jane');
    expect(parsed.searchParams.get('LastName')).toBe('Resident');
    expect(parsed.searchParams.get('Address1')).toBe('101 Oakridge Ln');
    expect(parsed.searchParams.get('Email')).toBe('jane@example.com');
    expect(parsed.searchParams.get('Phone')).toBe('651-555-0100');
  });

  it('leaves Amount blank when fee_amount is multi-part or valuation-based', () => {
    const base = 'https://secure.cpteller.com/terminal/portal/?op=DEMO_PORTAL_OP';
    const out = buildPermitPaymentUrl(base, {
      permit_number: 'PRM-2026-0043',
      fee_amount: '$120 + $3,500 refundable escrow',
    });
    const parsed = new URL(out);
    expect(parsed.searchParams.get('Account')).toBe('~PRM-2026-0043');
    expect(parsed.searchParams.has('Amount')).toBe(false);
  });

  it('returns non-CP-Teller URLs unchanged', () => {
    const other = 'https://payments.example.org/pay';
    expect(buildPermitPaymentUrl(other, { permit_number: 'PRM-2026-0044' })).toBe(other);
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
