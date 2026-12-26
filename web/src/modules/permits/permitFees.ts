import { moneyText } from '../../core/money.js';
import { formatMoney } from '../../core/api.js';
import type { CatalogType, CatalogUse } from './types.js';

type FeeType = Partial<Pick<CatalogType, 'pricing_mode' | 'base_fee_cents' | 'state_surcharge_cents'>> | null | undefined;
type FeeUse = Partial<Pick<CatalogUse, 'upfront_fee_cents' | 'escrow_cents' | 'fee_amount'>> | null | undefined;

const usd = (cents: unknown) => formatMoney(Number(cents) / 100);

/** Cents charged when an application is submitted, or null when staff set the fee during review. */
export function upfrontFeeCents(type?: FeeType, use?: FeeUse) {
  if (use?.upfront_fee_cents != null) return Number(use.upfront_fee_cents);
  const chargesBase = ['fixed_instant', 'base_plus_review'].includes(type?.pricing_mode ?? '') && Number(type?.base_fee_cents) > 0;
  return chargesBase ? Number(type?.base_fee_cents) : null;
}

/** What an applicant is told the application costs. */
export function applicationFeeText(type?: FeeType, use?: FeeUse) {
  const cents = upfrontFeeCents(type, use);
  const escrow = Number(use?.escrow_cents) > 0 ? ` + ${usd(use?.escrow_cents)} refundable escrow` : '';
  if (cents === 0) return `No fee to apply${escrow}`;
  const unpriced = type?.pricing_mode === 'valuation' ? 'Worked out from your project value' : 'Assessed upon review';
  if (cents == null) return moneyText(use?.fee_amount) || `${unpriced}${escrow}`;
  const surcharge = Number(type?.state_surcharge_cents) > 0 ? ` + ${usd(type?.state_surcharge_cents)} surcharge` : '';
  const later = type?.pricing_mode === 'base_plus_review' ? ' (review fees may be added)' : '';
  return `${usd(cents)}${surcharge}${escrow}${later}`;
}

// The server's `read_cents` in api/app/money.py. Both are tested against tests/fixtures/project_values.json.
const ONE_AMOUNT = /^\$?\s*((?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d{1,2}0*)?|\.\d{1,2}0*)$/;

/** What is wrong with a typed project value, or "" when it is one amount or blank. */
export function projectValueProblem(text: string) {
  const clean = text.trim();
  if (!clean) return '';
  const match = ONE_AMOUNT.exec(clean);
  return match && Number(match[1]!.replace(/,/g, '')) < 1e13 ? '' : 'Enter one amount, such as $15,000, or leave it empty';
}

/** Cents for a dollar amount typed by staff: null when blank, NaN when it is not an amount. */
export function centsFromInput(text: unknown) {
  const clean = String(text ?? '').replace(/[$,\s]/g, '');
  if (!clean) return null;
  return /^\d+(\.\d{1,2})?$/.test(clean) ? Math.round(Number(clean) * 100) : NaN;
}
