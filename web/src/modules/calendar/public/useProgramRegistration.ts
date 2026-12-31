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

import { useState } from 'react';
import { loadKnownContact, saveKnownContact, useLateContact } from '../../../core/contactPrefill.js';
import { useAppForm } from '../../../core/form.js';
import { publicFetch } from '../../../core/publicFetch.js';
import type { Program } from '../types.js';
import type { ProgramRegistrationOut } from '../../../core/apiTypes/index.js';

const EMPTY_REG = {
  participant_name: '',
  participant_age: '',
  guardian_name: '',
  contact_email: '',
  contact_phone: '',
  emergency_contact: '',
  notes: '',
};

/** The registration form as typed. It stays when another program is chosen. */
export type RegistrationDraft = typeof EMPTY_REG;

/** Registering for `program`; null while no form is open. */
export function useProgramRegistration({ me, program, onSending, onRegistered }: {
  me: Parameters<typeof loadKnownContact>[0];
  program: Program | null;
  onSending: () => void;
  onRegistered: (registration: ProgramRegistrationOut, email: string) => unknown;
}) {
  const [blank] = useState<RegistrationDraft>(() => {
    const { email, phone } = loadKnownContact(me);
    return { ...EMPTY_REG, contact_email: email, contact_phone: phone };
  });
  const form = useAppForm({
    values: blank,
    blankAfter: ({ contact_email, contact_phone }) => ({ ...EMPTY_REG, contact_email, contact_phone }),
    guarded: Boolean(program),
    send: (values) => {
      onSending();
      return publicFetch<ProgramRegistrationOut>(`/api/calendar/programs/${program!.id}/register`, { body: values, fallback: 'Registration failed' });
    },
    done: (registration, { contact_email, contact_phone }) => {
      saveKnownContact({ email: contact_email, phone: contact_phone });
      return onRegistered(registration, contact_email);
    },
  });
  useLateContact(me, ({ email, phone }) => form.prefill({ contact_email: email, contact_phone: phone }));
  return form;
}
