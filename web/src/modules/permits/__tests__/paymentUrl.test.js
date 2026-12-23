import { describe, expect, it } from 'vitest';
import { hasPayableFee } from '../../../core/money.js';
import { buildItemPaymentUrl, buildPermitPaymentUrl, payableAmount } from '../paymentUrl.js';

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

describe('amount due', () => {
  const permit = {
    id: 42,
    permit_number: 'PRM-2026-0042',
    permit_type_name: 'Fence Permit',
    permit_use_name: 'Fence',
    status: 'submitted',
    payment_status: 'unpaid',
    fee_amount: '$120.00',
    applicant_name: 'Jane Resident',
    property_address: '10 Oak St',
    contractor_id: 7,
    contractor_name: 'North Builders',
    contractor_license: 'GC-1',
    fee_summary: { fees_assessed_cents: 12000, payments_cents: 8000, balance_due_cents: 4000 },
    created_at: '2026-12-01T12:00:00Z',
  };

  it('is the balance, not the full fee', () => {
    expect(payableAmount(permit)).toBe('$40.00');
    expect(payableAmount({ ...permit, fee_summary: { fees_assessed_cents: 12000, balance_due_cents: 0 } })).toBe('');
    expect(payableAmount({ fee_amount: '$75', payment_status: 'unpaid' })).toBe('$75');
    expect(payableAmount({ fee_amount: '$75', payment_status: 'paid' })).toBe('');
  });

  it('is what remains on a part-paid bill', () => {
    const url = buildItemPaymentUrl('https://secure.cpteller.com/terminal/portal/?op=X', {
      reference_number: 'UB-1', amount_due: '$1,100.00', amount_paid: '100.00',
    });
    expect(new URL(url).searchParams.get('Amount')).toBe('1000.00');
  });
});
