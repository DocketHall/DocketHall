import { formatMoney } from '../../core/api.js';

const usd = (cents) => formatMoney(Number(cents) / 100);

/** Cents charged when an application is submitted, or null when staff set the fee during review. */
export function upfrontFeeCents(type, use) {
  if (use?.upfront_fee_cents != null) return Number(use.upfront_fee_cents);
  const chargesBase = ['fixed_instant', 'base_plus_review'].includes(type?.pricing_mode) && Number(type?.base_fee_cents) > 0;
  return chargesBase ? Number(type.base_fee_cents) : null;
}

/** What an applicant is told the application costs. */
export function applicationFeeText(type, use) {
  const cents = upfrontFeeCents(type, use);
  const escrow = Number(use?.escrow_cents) > 0 ? ` + ${usd(use.escrow_cents)} refundable escrow` : '';
  if (cents === 0) return `No fee to apply${escrow}`;
  if (cents == null) return use?.fee_amount || `Assessed upon review${escrow}`;
  const surcharge = Number(type?.state_surcharge_cents) > 0 ? ` + ${usd(type.state_surcharge_cents)} surcharge` : '';
  const later = type?.pricing_mode === 'base_plus_review' ? ' (review fees may be added)' : '';
  return `${usd(cents)}${surcharge}${escrow}${later}`;
}

/** Cents for a dollar amount typed by staff: null when blank, NaN when it is not an amount. */
export function centsFromInput(text) {
  const clean = String(text ?? '').replace(/[$,\s]/g, '');
  if (!clean) return null;
  return /^\d+(\.\d{1,2})?$/.test(clean) ? Math.round(Number(clean) * 100) : NaN;
}
