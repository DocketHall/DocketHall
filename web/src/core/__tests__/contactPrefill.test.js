import { afterEach, describe, it, expect, beforeEach, vi } from 'vitest';
import { clearClientSessionCaches } from '../api.js';
import { forgetKnownContact, loadKnownContact, saveKnownContact } from '../contactPrefill.js';

describe('contactPrefill (WCAG 3.3.7 Redundant Entry)', () => {
  beforeEach(forgetKnownContact);
  afterEach(() => vi.useRealTimers());

  it('persists and merges non-empty contact fields across forms', () => {
    saveKnownContact({ name: 'Jane Resident', email: 'jane@example.com' });
    saveKnownContact({ phone: '651-555-0100', name: '' });

    expect(loadKnownContact()).toEqual({
      name: 'Jane Resident',
      email: 'jane@example.com',
      phone: '651-555-0100',
      address: '',
      organization: '',
    });
  });

  it('prefers authenticated user email and first/last name over older values', () => {
    saveKnownContact({ email: 'old@example.com', name: 'Old Name' });
    expect(loadKnownContact({ email: 'ryan@example.com', first_name: 'Ryan', last_name: 'Hankins' })).toEqual({
      name: 'Ryan Hankins',
      email: 'ryan@example.com',
      phone: '',
      address: '',
      organization: '',
    });
  });

  it('takes the phone number and the mailing address from the account', () => {
    const home = { id: 1, label: 'Home', line1: '12 Oak St', line2: '', city: 'Oakridge', state: 'MN', zip_code: '55000', connection: 'owner', is_mailing: false };
    const cabin = { ...home, id: 2, line1: '4 Shore Rd', is_mailing: true };
    saveKnownContact({ phone: '651-555-0100', address: '9 Elm St' });
    expect(loadKnownContact({ phone: '651-555-0142', addresses: [home, cabin] })).toMatchObject({
      phone: '651-555-0142', address: '4 Shore Rd, Oakridge, MN 55000',
    });
    expect(loadKnownContact({ phone: '', addresses: [home] })).toMatchObject({ phone: '651-555-0100', address: '9 Elm St' });
  });

  it('clears saved contact details on logout cache clear', () => {
    saveKnownContact({ name: 'Jane Resident', email: 'jane@example.com' });
    clearClientSessionCaches();
    expect(loadKnownContact()).toMatchObject({ name: '', email: '' });
  });

  it('leaves nothing in the browser\'s storage', () => {
    localStorage.clear();
    sessionStorage.clear();
    saveKnownContact({ name: 'Jane Resident', phone: '651-555-0100' });
    expect(localStorage.length + sessionStorage.length).toBe(0);
  });

  it('forgets the details once nobody has used them for a while', () => {
    vi.useFakeTimers();
    saveKnownContact({ name: 'Jane Resident' });
    vi.advanceTimersByTime(9 * 60 * 1000);
    expect(loadKnownContact().name).toBe('Jane Resident');
    vi.advanceTimersByTime(9 * 60 * 1000);
    expect(loadKnownContact().name).toBe('Jane Resident');
    vi.advanceTimersByTime(11 * 60 * 1000);
    expect(loadKnownContact().name).toBe('');
  });
});
