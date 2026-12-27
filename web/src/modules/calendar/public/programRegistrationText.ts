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

import { formatDate } from '../../../core/api.js';
import { hasPayableFee } from '../../../core/money.js';
import { receiptNote } from '../../../core/receiptNote.js';
import { inSentence } from '../../../core/words.js';
import type { PublicRegistration } from '../types.js';
import type { PlaceNotice } from './RegistrationMessage.jsx';

// What a registrant must do before a held spot is released.
export function holdText(reg: Partial<PublicRegistration> | null) {
  if (reg?.status === 'waitlisted' && reg.confirmation_emailed) return 'Open the link we emailed you within 1 day to keep your turn.';
  if (!reg?.hold_expires_at) return '';
  const until = formatDate(reg.hold_expires_at);
  if (hasPayableFee(reg.fee_amount) && reg.confirmation_emailed) {
    return `Your spot is held until ${until}. Open the link we emailed you to get more time to pay, or pay the fee now.`;
  }
  if (hasPayableFee(reg.fee_amount)) return `Your spot is held until ${until}. Pay the fee online or at City Hall to keep it.`;
  if (reg.confirmation_emailed) return `Your spot is held until ${until}. Open the link we emailed you to confirm it.`;
  return `Your spot is held until ${until}. Contact the city to confirm it.`;
}

/** What the emailed link did, as it follows the registration's number. */
export function confirmedNotice(d: PublicRegistration): PlaceNotice {
  const said = (text: string, note = '') => ({ registration: d, text, note });
  if (d.status === 'waitlisted') return said(`your turn on the waitlist for ${d.program_title} is confirmed.`, 'We will email you when a spot opens.');
  if (d.hold_expires_at) return said(`your spot in ${d.program_title} is held until ${formatDate(d.hold_expires_at)}.`, 'Pay the fee online or at City Hall to keep it.');
  return said(`your spot in ${d.program_title} is confirmed.`);
}

/** What registering did. */
export function registeredNotice(d: PublicRegistration, email: string): PlaceNotice {
  const how = d.hold_expires_at ? 'registered' : inSentence('registration_status', d.status);
  return {
    registration: d,
    text: `${d.participant_name} is ${how} for ${d.program_title}.`,
    note: `${holdText(d)} ${receiptNote(d.receipt_held_back, email)}`.trim(),
  };
}

export function pendingConfirmation() {
  const params = new URLSearchParams(window.location.search);
  const token = params.get('confirm_registration') || '';
  const programId = Number(params.get('program'));
  return token && Number.isInteger(programId) && programId > 0 ? { token, programId } : null;
}
