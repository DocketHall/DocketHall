import { describe, expect, it } from 'vitest';
import { applicationFeeText, centsFromInput, upfrontFeeCents } from '../permitFees.js';

const type = { pricing_mode: 'base_plus_review', base_fee_cents: 2950, state_surcharge_cents: 100 };

describe('permit fees shown to applicants', () => {
  it('prefers the item charge to the category fee', () => {
    expect(upfrontFeeCents(type, { upfront_fee_cents: 20000 })).toBe(20000);
    expect(upfrontFeeCents(type, { upfront_fee_cents: 0 })).toBe(0);
    expect(upfrontFeeCents(type, { upfront_fee_cents: null })).toBe(2950);
    expect(upfrontFeeCents({ pricing_mode: 'quote_required' }, {})).toBeNull();
  });

  it('describes the charge, escrow and items with no fee', () => {
    expect(applicationFeeText(type, { upfront_fee_cents: 20000, escrow_cents: 350000 }))
      .toBe('$200.00 + $1.00 surcharge + $3,500.00 refundable escrow (review fees may be added)');
    expect(applicationFeeText(type, { upfront_fee_cents: 0 })).toBe('No fee to apply');
    expect(applicationFeeText({ pricing_mode: 'quote_required' }, { fee_amount: 'Based on value' })).toBe('Based on value');
  });

  it('reads typed dollar amounts', () => {
    expect(centsFromInput('$1,960.00')).toBe(196000);
    expect(centsFromInput(' ')).toBeNull();
    expect(centsFromInput('150 + 100/hr')).toBeNaN();
  });
});
