import { afterEach, describe, it, expect, beforeEach, vi } from 'vitest';
import { clearClientSessionCaches } from '../api.js';
import { forgetOtherUsers } from '../session.js';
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

  it('keeps the details for this tab only, so they survive a move to another page', async () => {
    localStorage.clear();
    saveKnownContact({ name: 'Jane Resident', phone: '651-555-0100' });
    vi.resetModules();
    const nextPage = await import('../contactPrefill.js');
    expect(nextPage.loadKnownContact()).toMatchObject({ name: 'Jane Resident', phone: '651-555-0100' });
    expect(localStorage.length).toBe(0);
  });

  it('removes expired details from the browser when they are next asked for', () => {
    vi.useFakeTimers();
    saveKnownContact({ name: 'Jane Resident' });
    vi.advanceTimersByTime(11 * 60 * 1000);
    loadKnownContact();
    expect(sessionStorage.getItem('dockethall_known_contact')).toBeNull();
  });

  it('starts empty when the browser blocks storage', () => {
    const blocked = vi.spyOn(Storage.prototype, 'getItem').mockImplementation(() => { throw new Error('blocked'); });
    expect(loadKnownContact()).toMatchObject({ name: '', phone: '' });
    blocked.mockRestore();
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

describe('contact details on a shared computer', () => {
  const jane = { name: 'Jane Resident', email: 'jane@example.com', phone: '651-555-0100' };
  const janeSignedIn = { id: 5, email: 'Jane@example.com' };

  beforeEach(() => sessionStorage.clear());

  it('are kept for somebody who fills in a form and then signs in with the same address', () => {
    saveKnownContact(jane);
    clearClientSessionCaches({ signingInAs: 'jane@example.com' });
    forgetOtherUsers(janeSignedIn);
    expect(loadKnownContact(janeSignedIn).phone).toBe('651-555-0100');
  });

  it('are gone when somebody else signs in', () => {
    saveKnownContact(jane);
    clearClientSessionCaches({ signingInAs: 'sam@example.com' });
    expect(sessionStorage.getItem('dockethall_known_contact')).toBeNull();

    saveKnownContact(jane);
    forgetOtherUsers({ id: 6, email: 'sam@example.com' });
    expect(sessionStorage.getItem('dockethall_known_contact')).toBeNull();
  });

  it('are gone once the signed-in person has left', () => {
    forgetOtherUsers(janeSignedIn);
    saveKnownContact(jane);
    forgetOtherUsers(null);
    expect(loadKnownContact()).toMatchObject({ name: '', email: '', phone: '' });
  });

  it('are not shown before the server has said who is signed in', () => {
    forgetOtherUsers(janeSignedIn);
    saveKnownContact(jane);
    expect(loadKnownContact()).toMatchObject({ name: '', email: '', phone: '' });
    expect(loadKnownContact(janeSignedIn).phone).toBe('651-555-0100');
  });

  it('do not mix two people: another email address starts afresh', () => {
    saveKnownContact(jane);
    expect(loadKnownContact({ email: 'clerk@example.com' }).phone).toBe('');
    saveKnownContact({ email: 'sam@example.com' });
    expect(loadKnownContact()).toMatchObject({ name: '', email: 'sam@example.com', phone: '' });
  });
});
