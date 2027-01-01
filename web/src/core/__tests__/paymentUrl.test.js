import { describe, expect, it } from 'vitest';
import { buildPaymentUrl, payerFromPermit, payerFromUser } from '../paymentUrl.js';

describe('buildPaymentUrl', () => {
  const CP_TELLER = 'https://secure.cpteller.com/terminal/portal/?op=DEMO';
  const sent = (cents, payer) => Object.fromEntries(new URL(buildPaymentUrl(CP_TELLER, 'PRM-2026-0042', cents, payer)).searchParams);

  it('fills in the reference number and the amount', () => {
    const reference = { op: 'DEMO', Account: '~PRM-2026-0042', Comments: 'PRM-2026-0042' };
    expect(sent(12000)).toEqual({ ...reference, Amount: '120.00' });
    expect(sent(123456)).toEqual({ ...reference, Amount: '1234.56' });
    expect(sent(0)).toEqual(reference);
  });

  it('fills in known payer details for CP Teller without locking them', () => {
    expect(sent(15100, {
      name: 'Alex Jordan',
      address1: '123 Main St',
      city: 'Birchwood',
      state: 'MN',
      zip_code: '55110',
      email: 'alex@example.org',
      phone: '651-555-0100',
    })).toEqual({
      op: 'DEMO',
      Account: '~PRM-2026-0042',
      Comments: 'PRM-2026-0042',
      Amount: '151.00',
      FirstName: 'Alex',
      LastName: 'Jordan',
      Address1: '123 Main St',
      City: 'Birchwood',
      State: 'MN',
      ZipCode: '55110',
      Email: 'alex@example.org',
      Phone: '651-555-0100',
    });
  });

  it('takes the first and last name from the account before splitting the whole name', () => {
    const named = (payer) => { const { FirstName, LastName } = sent(0, payer); return [FirstName, LastName]; };
    expect(named({ name: 'A. Jordan', first_name: ' Alex ', last_name: ' Jordan ' })).toEqual(['Alex', 'Jordan']);
    expect(named({ name: 'A. Jordan', last_name: 'Jordan' })).toEqual([undefined, 'Jordan']);
    expect(named({ name: ' Alex  van  Dyke ' })).toEqual(['Alex', 'van Dyke']);
    expect(named({ name: ' ' })).toEqual([undefined, undefined]);
  });

  it('pays for a permit as its applicant, at the mailing address of the account', () => {
    const user = { first_name: 'Alex', email: 'alex@example.org', phone: '1', addresses: [{ line1: '1 Oak St' }, { line1: '9 Elm St', line2: 'Apt 2', is_mailing: true }] };
    const permit = { applicant_name: 'Pat Lee', applicant_email: 'pat@example.org', applicant_phone: '2', property_address: '5 Site Rd' };
    expect(payerFromPermit(permit, user)).toMatchObject({ name: 'Pat Lee', address1: '9 Elm St', address2: 'Apt 2', email: 'pat@example.org', phone: '2' });
    expect(payerFromPermit({ property_address: '5 Site Rd' }, user)).toMatchObject({ first_name: 'Alex', email: 'alex@example.org', phone: '1' });
    expect(payerFromPermit(permit)).toMatchObject({ name: 'Pat Lee', address1: '5 Site Rd' });
    expect(payerFromUser({ addresses: [{ line1: '1 Oak St' }] }).address1).toBe('1 Oak St');
  });

  it('is nothing for an address that is not safe', () => {
    expect(buildPaymentUrl('javascript:alert(1)', 'PRM-1', 100)).toBe('');
  });

  it('returns other payment pages unchanged even when payer details are given', () => {
    expect(buildPaymentUrl('https://pay.example.org/', 'PRM-2026-0042', 12000, {
      name: 'Alex Jordan',
      email: 'alex@example.org',
    })).toBe('https://pay.example.org/');
  });
});
