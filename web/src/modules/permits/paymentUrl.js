import { safeHttpUrl } from '../../core/safeUrl';

/**
 * Return true when feeAmount contains a positive dollar amount.
 */
export function hasPayableFee(feeAmount) {
  const cleaned = String(feeAmount || '').replace(/,/g, '');
  const m = cleaned.match(/([0-9]+(?:\.[0-9]{1,2})?)/);
  return m ? Number.parseFloat(m[1]) > 0 : false;
}

/**
 * Build an external payment portal URL for a permit.
 * When pointing at IntelliPay / CP Teller (cpteller.com/terminal/portal/),
 * appends query parameters to pre-fill Account (~permit_number), Amount (if flat),
 * FirstName, LastName, Address1, Email, and Phone.
 */
export function buildPermitPaymentUrl(baseUrl, permit) {
  const raw = safeHttpUrl(baseUrl);
  if (!raw) return '';
  let url;
  try {
    url = new URL(raw);
  } catch {
    return raw;
  }
  const host = url.hostname.toLowerCase();
  if (host !== 'cpteller.com' && !host.endsWith('.cpteller.com')) {
    return raw;
  }
  if (!permit) return raw;

  const pnum = String(permit.permit_number || '').trim();
  if (pnum) {
    url.searchParams.set('Account', `~${pnum}`);
    url.searchParams.set('Comments', pnum);
  }

  const feeRaw = payableAmount(permit);
  const amtMatch = feeRaw.match(/^\$?\s*([0-9]+(?:,[0-9]{3})*(?:\.[0-9]{1,2})?)\s*$/);
  if (amtMatch) {
    url.searchParams.set('Amount', amtMatch[1].replace(/,/g, ''));
  }

  const fullName = String(permit.applicant_name || '').trim();
  if (fullName) {
    const spaceIdx = fullName.search(/\s+/);
    if (spaceIdx === -1) {
      url.searchParams.set('FirstName', fullName);
    } else {
      url.searchParams.set('FirstName', fullName.slice(0, spaceIdx));
      const rest = fullName.slice(spaceIdx).trim();
      if (rest) url.searchParams.set('LastName', rest);
    }
  }

  const addr = String(permit.property_address || '').trim();
  if (addr) url.searchParams.set('Address1', addr);

  const email = String(permit.applicant_email || '').trim();
  if (email) url.searchParams.set('Email', email);

  const phone = String(permit.applicant_phone || '').trim();
  if (phone) url.searchParams.set('Phone', phone);

  return url.toString();
}

const toCents = (value) => {
  const m = String(value ?? '').trim().match(/^\$?\s*([0-9]+(?:,[0-9]{3})*(?:\.[0-9]{1,2})?)$/);
  return m ? Math.round(Number(m[1].replace(/,/g, '')) * 100) : null;
};
const fromCents = (cents) => `$${(cents / 100).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;

/**
 * What the applicant still owes on a permit, as display text, or '' when nothing is due.
 * Uses the fee ledger's balance; a quote that is not a plain amount is shown as written.
 */
export function payableAmount(permit) {
  const summary = permit?.fee_summary;
  if (Number(summary?.fees_assessed_cents) > 0) {
    const balance = Number(summary.balance_due_cents) || 0;
    return balance > 0 ? fromCents(balance) : '';
  }
  const quoted = String(permit?.fee_amount || '').trim();
  return (permit?.payment_status || 'unpaid') === 'unpaid' && hasPayableFee(quoted) ? quoted : '';
}

function remainingAmount(item) {
  const full = item.fee_amount ?? item.amount_due ?? '';
  const total = toCents(full);
  const paid = toCents(item.amount_paid);
  return total !== null && paid ? fromCents(Math.max(0, total - paid)) : full;
}

/**
 * Build an external payment portal URL (e.g., CPTeller) for any payable item
 * (permit, municipal bill/citation, or facility reservation).
 */
export function buildItemPaymentUrl(baseUrl, item) {
  if (!item) return safeHttpUrl(baseUrl);
  return buildPermitPaymentUrl(baseUrl, {
    permit_number: item.reference_number || item.permit_number || item.reservation_number || '',
    fee_amount: remainingAmount(item),
    fee_summary: item.fee_summary,
    applicant_name: item.applicant_name || item.payer_name || item.requester_name || '',
    property_address: item.property_address || item.service_address || '',
    applicant_email: item.applicant_email || item.payer_email || item.requester_email || '',
    applicant_phone: item.applicant_phone || item.requester_phone || '',
  });
}
