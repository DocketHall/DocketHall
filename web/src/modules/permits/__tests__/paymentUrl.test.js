import { describe, expect, it } from 'vitest';
import { buildPermitPaymentUrl } from '../paymentUrl.js';

describe('buildPermitPaymentUrl', () => {
  it('pre-fills CP Teller portal query parameters for flat fees', () => {
    const base = 'https://secure.cpteller.com/terminal/portal/?op=hC2VCz6fryXG';
    const out = buildPermitPaymentUrl(base, {
      permit_number: 'PRM-2026-0042',
      fee_amount: '$120.00',
      applicant_name: 'Jane Resident',
      property_address: '101 Birchwood Ln',
      applicant_email: 'jane@example.com',
      applicant_phone: '651-555-0100',
    });
    const parsed = new URL(out);
    expect(parsed.searchParams.get('op')).toBe('hC2VCz6fryXG');
    expect(parsed.searchParams.get('Account')).toBe('~PRM-2026-0042');
    expect(parsed.searchParams.get('Amount')).toBe('120.00');
    expect(parsed.searchParams.get('FirstName')).toBe('Jane');
    expect(parsed.searchParams.get('LastName')).toBe('Resident');
    expect(parsed.searchParams.get('Address1')).toBe('101 Birchwood Ln');
    expect(parsed.searchParams.get('Email')).toBe('jane@example.com');
    expect(parsed.searchParams.get('Phone')).toBe('651-555-0100');
  });

  it('leaves Amount blank when fee_amount is multi-part or valuation-based', () => {
    const base = 'https://secure.cpteller.com/terminal/portal/?op=hC2VCz6fryXG';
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
