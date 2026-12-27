import { describe, expect, it } from 'vitest';
import cases from '../../../../../tests/fixtures/project_values.json';
import { applicationFeeText, projectValueProblem, upfrontFeeCents } from '../permitFees.js';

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
    expect(applicationFeeText({ pricing_mode: 'quote_required' }, { fee_text: 'Based on value' })).toBe('Based on value');
    expect(applicationFeeText({ pricing_mode: 'quote_required' }, { fee_text: '$75.00' })).toBe('$75.00');
  });

  it('describes a fee worked out from the project value', () => {
    const byValue = { pricing_mode: 'valuation', base_fee_cents: 2950, state_surcharge_cents: 100 };
    expect(applicationFeeText(byValue, {})).toBe('Worked out from your project value');
    expect(upfrontFeeCents(byValue, {})).toBeNull();
    expect(applicationFeeText({ pricing_mode: 'quote_required' }, {})).toBe('Assessed upon review');
  });
});

// The server reads the same cases.
describe('a typed project value', () => {
  it.each(cases)('reads "$text"', ({ text, ok }) => {
    expect(projectValueProblem(text)).toBe(ok ? '' : 'Enter one amount, such as $15,000, or leave it empty');
  });
});
