import { describe, it, expect, beforeEach } from 'vitest';
import { KNOWN_CONTACT_STORAGE_KEY, clearClientSessionCaches } from '../api.js';
import { loadKnownContact, saveKnownContact } from '../contactPrefill.js';

describe('contactPrefill (WCAG 3.3.7 Redundant Entry)', () => {
  beforeEach(() => {
    sessionStorage.clear();
  });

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

  it('prefers authenticated user email and first/last name over stale sessionStorage values', () => {
    saveKnownContact({ email: 'old@example.com', name: 'Old Name' });
    expect(loadKnownContact({ email: 'ryan@example.com', first_name: 'Ryan', last_name: 'Hankins' })).toEqual({
      name: 'Ryan Hankins',
      email: 'ryan@example.com',
      phone: '',
      address: '',
      organization: '',
    });
  });

  it('clears saved contact details on logout cache clear', () => {
    saveKnownContact({ name: 'Jane Resident', email: 'jane@example.com' });
    expect(sessionStorage.getItem(KNOWN_CONTACT_STORAGE_KEY)).toBeTruthy();
    clearClientSessionCaches();
    expect(sessionStorage.getItem(KNOWN_CONTACT_STORAGE_KEY)).toBeNull();
  });
});
