import { formatCents, isOneAmount, moneyText } from '../../core/money.js';
import { formatMoney } from '../../core/api.js';
import type { CatalogType, CatalogUse } from './types.js';

interface Owing { fee_summary?: { balance_due_cents?: number } | null }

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

/** What is wrong with a typed project value, or "" when it is one amount or blank. */
export function projectValueProblem(text: string) {
  return isOneAmount(text) ? '' : 'Enter one amount, such as $15,000, or leave it empty';
}

/** What the applicant still owes in fees, in cents. The server works it out, with a quoted fee and whatever was paid. */
export const owedCents = (permit: Owing) => permit.fee_summary?.balance_due_cents || 0;

/** The same as "$40.00", or "" when nothing is due. */
export const amountDue = (permit: Owing) => (owedCents(permit) > 0 ? formatCents(owedCents(permit)) : '');
