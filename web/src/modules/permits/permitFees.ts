import { formatCents, isOneAmount } from '../../core/money.js';

interface Owing { fee_summary?: { balance_due_cents?: number } | null }

/** What is wrong with a typed project value, or "" when it is one amount or blank. */
export function projectValueProblem(text: string) {
  return isOneAmount(text) ? '' : 'Enter one amount, such as $15,000, or leave it empty';
}

/** What the applicant still owes in fees, in cents. The server works it out, with a quoted fee and whatever was paid. */
export const owedCents = (permit: Owing) => permit.fee_summary?.balance_due_cents || 0;

/** The same as "$40.00", or "" when nothing is due. */
export const amountDue = (permit: Owing) => (owedCents(permit) > 0 ? formatCents(owedCents(permit)) : '');
