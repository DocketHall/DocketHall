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
  const raw = String(baseUrl || '').trim();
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
  if (pnum) url.searchParams.set('Account', `~${pnum}`);

  const feeRaw = String(permit.fee_amount || '').trim();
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
