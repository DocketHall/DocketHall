/*
 * Copyright 2026 Ryan Hankins
 *
 * This program is free software: you can redistribute it and/or modify
 * it under the terms of the GNU Affero General Public License as
 * published by the Free Software Foundation, either version 3 of the
 * License, or (at your option) any later version.
 *
 * This program is distributed in the hope that it will be useful,
 * but WITHOUT ANY WARRANTY; without even the implied warranty of
 * MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
 * GNU Affero General Public License for more details.
 *
 * You should have received a copy of the GNU Affero General Public License
 * along with this program.  If not, see <https://www.gnu.org/licenses/>.
 */

import { useEffect, useEffectEvent } from 'react';
import { mailingAddressText } from './savedAddresses.js';
import type { SavedAddress } from './types.js';

// Kept for this browser tab only, so that it survives the move between the public site, the
// workspace and the payment page, and only for a while, so the next person at a shared
// computer does not find it. session.js clears it when the person using the tab changes.
const KEEP_MS = 10 * 60 * 1000;
const STORAGE_KEY = 'dockethall_known_contact';
const FIELDS = ['name', 'email', 'phone', 'address', 'organization'] as const;

export type KnownContact = Partial<Record<(typeof FIELDS)[number], string>>;

/** Which signed-in person this tab's stored details belong to; absent when nobody is signed in. */
export const TAB_USER_KEY = 'dockethall_tab_user';

const str = (v: unknown) => (typeof v === 'string' ? v.trim() : '');
const sameEmail = (a: unknown, b: unknown) => str(a).toLowerCase() === str(b).toLowerCase();
/** Two different addresses: the rest of what was typed belongs to somebody else. */
const otherPerson = (a: unknown, b: unknown) => Boolean(str(a) && str(b)) && !sameEmail(a, b);

/** Forget the contact details typed so far. */
export function forgetKnownContact() {
  try {
    sessionStorage.removeItem(STORAGE_KEY);
  } catch { /* storage is blocked, so nothing was kept */ }
}

/** The details still fresh enough to use. */
function readStored(): KnownContact {
  try {
    const { usedAt, contact } = JSON.parse(sessionStorage.getItem(STORAGE_KEY) || '{}');
    const age = Date.now() - usedAt;
    if (contact && age >= 0 && age <= KEEP_MS) return contact;
  } catch { /* blocked or damaged storage counts as nothing kept */ }
  forgetKnownContact();
  return {};
}

function store(contact: KnownContact) {
  if (!FIELDS.some((key) => contact[key])) return;
  try {
    sessionStorage.setItem(STORAGE_KEY, JSON.stringify({ usedAt: Date.now(), contact }));
  } catch { /* storage is blocked or full: the next form starts empty */ }
}

function tabHasSignedInUser() {
  try {
    return Boolean(sessionStorage.getItem(TAB_USER_KEY));
  } catch {
    return false;
  }
}

/** Whether the details kept were typed under this email address. */
export function isKnownContactOf(email: string | null | undefined) {
  return Boolean(str(email)) && sameEmail(readStored().email, email);
}

interface Account {
  email?: string; first_name?: string; last_name?: string; phone?: string; addresses?: SavedAddress[];
}

/**
 * The details in the account of the person signed in. A form that may be sent without a name starts with these alone, and
 * keeps nothing for the next form: a name typed for something else must not go along with a complaint unseen.
 */
export const accountContact = (me: Account | null | undefined) => ({
  name: [str(me?.first_name), str(me?.last_name)].filter(Boolean).join(' '),
  email: str(me?.email),
  phone: str(me?.phone),
  address: mailingAddressText(me),
  organization: '',
});

/**
 * Load the contact details typed into earlier forms in this tab and merge with authenticated
 * user metadata (WCAG 2.2 SC 3.3.7 Redundant Entry). A signed-in person's details are given
 * only to a caller that passes `me`: until the server has said who is signed in, they may
 * belong to somebody who has left.
 */
export function loadKnownContact(me: Account | null = null) {
  const kept = readStored();
  store(kept);
  const stored: KnownContact = (!me && tabHasSignedInUser()) || otherPerson(me?.email, kept.email) ? {} : kept;

  const account = accountContact(me);
  return {
    name: account.name || str(stored.name),
    email: account.email || str(stored.email),
    phone: account.phone || str(stored.phone),
    address: account.address || str(stored.address),
    organization: str(stored.organization),
  };
}

/**
 * A form can be on screen before the server has said who is signed in. `fill` is given what is known about the person
 * as soon as that is told. It must leave what was typed as it is, as `fillBlanks` does. `read`: `accountContact` for a form
 * that started with it.
 */
export function useLateContact(
  me: Account | null | undefined, fill: (known: ReturnType<typeof loadKnownContact>) => void,
  read: typeof loadKnownContact = loadKnownContact,
) {
  const fillNow = useEffectEvent(() => fill(read(me)));
  const email = me?.email;
  useEffect(() => { if (email) fillNow(); }, [email]);
}

/** The form with its empty fields filled from `known`. */
export function fillBlanks<Form extends object>(form: Form, known: Partial<Form>): Form {
  return { ...form, ...Object.fromEntries(Object.entries(known).filter(([name]) => !form[name as keyof Form])) };
}

/**
 * Remember non-empty contact fields so the next form in this tab starts with them. A different
 * email address starts afresh.
 */
export function saveKnownContact(partial: KnownContact = {}) {
  if (!partial || typeof partial !== 'object') return;
  const kept = readStored();
  const next: KnownContact = otherPerson(partial.email, kept.email) ? {} : { ...kept };
  for (const key of FIELDS) {
    if (str(partial[key])) next[key] = str(partial[key]);
  }
  store(next);
}
