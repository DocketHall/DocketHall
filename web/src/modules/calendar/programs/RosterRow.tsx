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

import React from 'react';
import { formatDate } from '../../../core/api.js';
import { shownFee } from '../../../core/money.js';
import type useProgramRoster from './useProgramRoster.js';
import type { RosterRegistration } from '../types.js';
import { inWords } from '../../../core/words.js';
import WordOptions from '../../../core/WordOptions.jsx';

type Roster = ReturnType<typeof useProgramRoster>;

export default function RosterRow({ registration: r, busyRegId, updateRegistration }: Pick<Roster, 'busyRegId' | 'updateRegistration'> & {
  registration: RosterRegistration;
}) {
  return (
    <tr>
      <td className="code-text small-text nowrap">{r.registration_number}</td>
      <td>
        <strong>{r.participant_name}</strong>{r.participant_age ? ` (${r.participant_age})` : ''}
        {r.guardian_name && <div className="muted small-text">Guardian: {r.guardian_name}</div>}
        {r.emergency_contact && <div className="muted small-text">Emergency: {r.emergency_contact}</div>}
        {r.notes && <div className="small-text wrap-anywhere keep-lines"><strong>Notes / Allergies:</strong> {r.notes}</div>}
      </td>
      <td className="small-text">
        {r.contact_email && <div>{r.contact_email}</div>}
        {r.contact_phone && <div className="muted">{r.contact_phone}</div>}
      </td>
      <td>
        <select
          aria-label={`Status for ${r.participant_name}`}
          title="Saves when changed, and emails the participant"
          data-focus-key={`reg-status-${r.id}`}
          value={r.status}
          aria-disabled={busyRegId === r.id || undefined}
          onChange={(e) => updateRegistration(r, { status: e.target.value })}
          className="inline-select"
        >
          <WordOptions kind="registration_status" only={['confirmed', 'waitlisted', 'cancelled']} />
        </select>
        {r.hold_expires_at && (
          <div className="muted help-text">
            Held until {formatDate(r.hold_expires_at)}{' '}
            <button
              type="button"
              className="btn sm"
              aria-label={`Confirm spot for ${r.participant_name}`}
              disabled={busyRegId === r.id}
              onClick={() => updateRegistration(r, { status: 'confirmed' })}
            >
              Confirm
            </button>
          </div>
        )}
      </td>
      <td>
        <select
          aria-label={`Payment status for ${r.participant_name}`}
          title="Saves when changed"
          data-focus-key={`reg-pay-${r.id}`}
          value={r.payment_status}
          aria-disabled={busyRegId === r.id || undefined}
          onChange={(e) => updateRegistration(r, { payment_status: e.target.value })}
          className="inline-select"
        >
          <option value="unpaid">{inWords('payment_status', 'unpaid')} ({shownFee(r.fee_amount)})</option>
          <WordOptions kind="payment_status" only={['paid', 'waived']} />
        </select>
      </td>
    </tr>
  );
}
