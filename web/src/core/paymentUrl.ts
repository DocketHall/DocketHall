import { centsToAmount } from './money.js';
import { safeHttpUrl } from './safeUrl';
import type { SavedAddress } from './types.js';

/** Known payer fields that may be pre-filled on CP Teller (`cpteller.com`) hosted payment pages. */
export interface PayerInfo {
  name?: string | null;
  first_name?: string | null;
  last_name?: string | null;
  address1?: string | null;
  address2?: string | null;
  city?: string | null;
  state?: string | null;
  zip_code?: string | null;
  email?: string | null;
  phone?: string | null;
}

function splitName(fullName: string): [string, string] {
  const parts = fullName.trim().split(/\s+/).filter(Boolean);
  if (parts.length === 0) return ['', ''];
  return [parts[0], parts.slice(1).join(' ')];
}

function setIfPresent(params: URLSearchParams, key: string, value: string | null | undefined) {
  const text = (value || '').trim();
  if (text) params.set(key, text);
}

/** Pulls payer contact and mailing address details from a user account object. */
export function payerFromUser(user?: {
  first_name?: string | null;
  last_name?: string | null;
  email?: string | null;
  phone?: string | null;
  addresses?: SavedAddress[] | null;
} | null): PayerInfo | undefined {
  if (!user) return undefined;
  const addresses = Array.isArray(user.addresses) ? user.addresses : [];
  const addr = addresses.find((a) => a.is_mailing) || addresses[0];
  return {
    first_name: user.first_name,
    last_name: user.last_name,
    address1: addr?.line1,
    address2: addr?.line2,
    city: addr?.city,
    state: addr?.state,
    zip_code: addr?.zip_code,
    email: user.email,
    phone: user.phone,
  };
}

/** Pulls payer details from a permit, falling back to the signed-in user's account and mailing address. */
export function payerFromPermit(
  permit: {
    applicant_name?: string | null;
    applicant_email?: string | null;
    applicant_phone?: string | null;
    property_address?: string | null;
  },
  user?: Parameters<typeof payerFromUser>[0],
): PayerInfo {
  const fromUser = payerFromUser(user);
  return {
    name: permit.applicant_name,
    first_name: fromUser?.first_name,
    last_name: fromUser?.last_name,
    address1: fromUser?.address1 || permit.property_address,
    address2: fromUser?.address2,
    city: fromUser?.city,
    state: fromUser?.state,
    zip_code: fromUser?.zip_code,
    email: permit.applicant_email || fromUser?.email,
    phone: permit.applicant_phone || fromUser?.phone,
  };
}

/**
 * The city's own payment page.
 * In general, only the reference number and the amount go in the address so payer details stay out of URLs,
 * logs, and histories. Exception: CP Teller's page (cpteller.com) also receives the payer's known contact
 * and address fields so residents do not have to retype them. The server's `build_external_payment_url`
 * does the same for emails.
 */
export function buildPaymentUrl(
  baseUrl: string | null | undefined,
  reference: string,
  cents: number,
  payer?: PayerInfo | null,
) {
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
  if (payer) {
    const hasSplit = Boolean((payer.first_name || '').trim() || (payer.last_name || '').trim());
    const [first, last] = hasSplit
      ? [(payer.first_name || '').trim(), (payer.last_name || '').trim()]
      : splitName(payer.name || '');
    setIfPresent(url.searchParams, 'FirstName', first);
    setIfPresent(url.searchParams, 'LastName', last);
    setIfPresent(url.searchParams, 'Address1', payer.address1);
    setIfPresent(url.searchParams, 'Address2', payer.address2);
    setIfPresent(url.searchParams, 'City', payer.city);
    setIfPresent(url.searchParams, 'State', payer.state);
    setIfPresent(url.searchParams, 'ZipCode', payer.zip_code);
    setIfPresent(url.searchParams, 'Email', payer.email);
    setIfPresent(url.searchParams, 'Phone', payer.phone);
  }
  return url.toString();
}
