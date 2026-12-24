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
import { hasPayableFee } from '../../../core/money.js';
import LiveStatus from '../../../core/LiveStatus.jsx';

export default function ReservationStatus({ lookup, paymentsEnabled, busy }) {
  const { resLookupNum, setResLookupNum, resLookupRes, resLookupErr, resLookupBusy, lookUp, payFee } = lookup;

  return (
    <div className="u-mt-100 u-pt-85 u-border-top-1px-solid-slate-200 u-maxw-680px">
      <h3 className="u-fs-92 u-m-0-0-p4rem">Check Existing Reservation Status</h3>
      <form className="form-stack" onSubmit={lookUp}>
        <Field label="Reservation number" required hint="For example: RES-2026-0001.">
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
      {resLookupErr && <div id="res-lookup-err" className="error-msg u-mt-40" role="alert">{resLookupErr}</div>}
      <LiveStatus className="u-mt-50 u-p-60 u-border-1px-solid-slate-300 u-radius-6px u-bg-slate-50 u-fs-88">
        {resLookupRes && (
          <>
          <strong>{resLookupRes.reservation_number}</strong> — {resLookupRes.facility_name} on {formatDateOnly(resLookupRes.event_date)}{' '}
          <StatusBadge status={resLookupRes.status} />{' '}
          <span className="badge">{resLookupRes.payment_status} ({resLookupRes.fee_amount || '$0'})</span>
          {resLookupRes.staff_notes && <div className="muted u-mt-25">Staff note: {resLookupRes.staff_notes}</div>}
          {paymentsEnabled && resLookupRes.id && resLookupRes.status === 'approved'
            && resLookupRes.payment_status === 'unpaid' && hasPayableFee(resLookupRes.fee_amount) && (
            <div className="u-mt-50">
              <BusyButton
                className="btn sm primary"
                busy={busy}
                onClick={payFee}
              >
                {busy ? 'Please wait…' : `Pay Rental Fee Online (${resLookupRes.fee_amount})`}
              </BusyButton>
            </div>
          )}
          </>
        )}
      </LiveStatus>
    </div>
  );
}
