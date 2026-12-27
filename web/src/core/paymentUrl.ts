import { centsToAmount } from './money.js';
import { safeHttpUrl } from './safeUrl';

/**
 * The city's own payment page. CP Teller's page (cpteller.com) also takes the reference number and the amount still
 * owed. The server's `build_external_payment_url` does the same for emails.
 * The payer's name, address, email and phone are never put in the address.
 */
export function buildPaymentUrl(baseUrl: string | null | undefined, reference: string, cents: number) {
  const raw = safeHttpUrl(baseUrl);
  if (!raw) return '';
  let url;
  try {
    url = new URL(raw);
  } catch {
    return raw;
  }
  const host = url.hostname.toLowerCase();
  if (host !== 'cpteller.com' && !host.endsWith('.cpteller.com')) return raw;
  if (reference) {
    url.searchParams.set('Account', `~${reference}`);
    url.searchParams.set('Comments', reference);
  }
  if (cents > 0) url.searchParams.set('Amount', centsToAmount(cents));
  return url.toString();
}
