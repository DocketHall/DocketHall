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
import { formatDateOnly } from '../../../core/api.js';
import BusyButton from '../../../core/BusyButton.jsx';
import Field from '../../../core/Field.jsx';
import StatusBadge from '../../../core/StatusBadge.jsx';
import { feeWithTotal, hasPayableFee, shownFee } from '../../../core/money.js';
import LiveStatus from '../../../core/LiveStatus.jsx';
import type { useReservationLookup } from './useReservationLookup.js';
import { inWords } from '../../../core/words.js';

export default function ReservationStatus({ lookup, paymentsEnabled, busy }: {
  lookup: ReturnType<typeof useReservationLookup>; paymentsEnabled: boolean; busy: boolean;
}) {
  const { resLookupNum, setResLookupNum, resLookupRes, resLookupErr, resLookupBusy, lookUp, payFee } = lookup;

  return (
    <div className="divided column-narrow">
      <h3 className="panel-title">Check Existing Reservation Status</h3>
      <form className="form-stack" onSubmit={lookUp}>
        <Field label="Reservation number" required hint="For example: RES-2026-0001-1A2B3C4D.">
          <input
            aria-invalid={Boolean(resLookupErr) || undefined}
            aria-describedby={resLookupErr ? 'res-lookup-err' : undefined}
            value={resLookupNum}
            onChange={(e) => setResLookupNum(e.target.value)}
          />
        </Field>
        <div className="form-actions">
          <BusyButton type="submit" className="btn" busy={resLookupBusy}>{resLookupBusy ? 'Checking…' : 'Check Status'}</BusyButton>
        </div>
      </form>
      {resLookupErr && <div id="res-lookup-err" className="error-msg" role="alert">{resLookupErr}</div>}
      <LiveStatus className="surface box-pad small-text gap-above-sm">
        {resLookupRes && (
          <>
          <strong>{resLookupRes.reservation_number}</strong> — {resLookupRes.facility_name} on {formatDateOnly(resLookupRes.event_date)}{' '}
          <StatusBadge kind="reservation_status" status={resLookupRes.status} />{' '}
          <span className="badge">
            {resLookupRes.payment_status === 'waived' && !hasPayableFee(resLookupRes.fee_amount)
              ? 'No fee' : `${inWords('payment_status', resLookupRes.payment_status)} (${shownFee(resLookupRes.fee_amount) || '$0.00'})`}
          </span>
          {paymentsEnabled && resLookupRes.id && resLookupRes.status === 'approved'
            && resLookupRes.payment_status === 'unpaid' && hasPayableFee(resLookupRes.fee_amount) && (
            <div className="gap-above-sm">
              <BusyButton
                className="btn sm primary"
                busy={busy}
                onClick={payFee}
              >
                {busy ? 'Please wait…' : `Pay Rental Fee Online (${feeWithTotal(resLookupRes.fee_amount)})`}
              </BusyButton>
            </div>
          )}
          </>
        )}
      </LiveStatus>
    </div>
  );
}
