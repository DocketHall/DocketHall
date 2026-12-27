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
import { hasPayableFee, shownFee } from '../../../core/money.js';
import BusyButton from '../../../core/BusyButton.jsx';
import Field from '../../../core/Field.jsx';
import LiveStatus from '../../../core/LiveStatus.jsx';
import StatusBadge from '../../../core/StatusBadge.jsx';
import { holdText } from './programRegistrationText.js';
import type useProgramStatusLookup from './useProgramStatusLookup.js';
import type { PublicRegistration } from '../types.js';
import { inWords } from '../../../core/words.js';

export default function ProgramStatusLookup({
  lookupNum, setLookupNum, lookupRes, lookupErr, lookupBusy, checkStatus, showPay, paying, startPayment,
}: ReturnType<typeof useProgramStatusLookup> & {
  showPay: boolean | number | null | undefined;
  paying: boolean;
  startPayment: (registration: PublicRegistration) => void;
}) {
  return (
    <div className="divided column-narrow">
      <h3 className="panel-title">Check Program Registration Status</h3>
      <form
        className="form-stack"
        onSubmit={checkStatus}
      >
        <Field label="Registration number" required hint="For example: REG-2026-0001-1A2B3C4D.">
          <input value={lookupNum} onChange={(e) => setLookupNum(e.target.value)} />
        </Field>
        <div className="form-actions">
          <BusyButton type="submit" className="btn" busy={lookupBusy}>{lookupBusy ? 'Checking…' : 'Check Status'}</BusyButton>
        </div>
      </form>
      {lookupErr && <div className="error-msg" role="alert">{lookupErr}</div>}
      <LiveStatus className="surface box-pad small-text gap-above-sm">
        {lookupRes && (
          <>
          <strong>{lookupRes.registration_number}</strong> — {lookupRes.program_title}{' '}
          <StatusBadge kind="registration_status" status={lookupRes.status} />{' '}
          <span className="badge">
            {lookupRes.payment_status === 'waived' && !hasPayableFee(lookupRes.fee_amount)
              ? 'No fee' : `${inWords('payment_status', lookupRes.payment_status)} (${shownFee(lookupRes.fee_amount) || '$0.00'})`}
          </span>
          {lookupRes.program_cancelled && <div>The city cancelled this program. If you paid a fee, contact City Hall about a refund.</div>}
          {lookupRes.hold_expires_at && <div className="help-text">{holdText(lookupRes)}</div>}
          {showPay && (
            <div className="gap-above-sm">
              <button type="button" className="btn sm primary" aria-disabled={paying || undefined} onClick={() => { if (!paying) startPayment(lookupRes); }}>
                {paying ? 'Redirecting…' : `Pay Registration Fee Online (${shownFee(lookupRes.fee_amount)})`}
              </button>
            </div>
          )}
          </>
        )}
      </LiveStatus>
    </div>
  );
}
