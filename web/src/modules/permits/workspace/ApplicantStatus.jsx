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
import BusyButton from '../../../core/BusyButton.jsx';
import { formatStatusLabel } from '../../../core/StatusBadge.jsx';
import { permitExpiryInfo } from '../MyPermitsPage.jsx';
import { buildPermitPaymentUrl } from '../../../core/paymentUrl.js';

function Expiry({ expiresAt }) {
  const exp = permitExpiryInfo(expiresAt);
  return (
    <div>
      <strong>Expires:</strong>{' '}
      {exp && exp.cls !== 'muted'
        ? <span className={exp.cls}>{exp.label}</span>
        : expiresAt}
    </div>
  );
}

function PayFee({ permit, paymentsEnabled, externalPayUrl, amountDue, busy, startPermitCheckout }) {
  return (
    <>
      {paymentsEnabled && amountDue && (
        <div className="u-margin-0p45rem-0-2">
          <BusyButton
            type="button"
            className="btn sm primary"
            busy={busy}
            onClick={startPermitCheckout}
          >
            Pay Fee Online ({amountDue})
          </BusyButton>
        </div>
      )}
      {!paymentsEnabled && externalPayUrl && amountDue && (
        <div className="u-margin-0p45rem-0-2">
          <a
            className="btn sm primary"
            href={buildPermitPaymentUrl(externalPayUrl, permit)}
            target="_blank"
            rel="noreferrer"
          >
            Pay Fee Online ({amountDue})
          <span className="sr-only"> (opens in new tab)</span></a>
        </div>
      )}
    </>
  );
}

/** What the applicant sees of the review. */
export default function ApplicantStatus({ permit, ...pay }) {
  return (
    <div className="u-font-size-0p9rem u-line-height-1p6">
      <div><strong>Status:</strong> {formatStatusLabel(permit.status)}</div>
      <div><strong>Fee:</strong> {permit.fee_amount || 'TBD'} ({formatStatusLabel(permit.payment_status)})</div>
      <PayFee permit={permit} {...pay} />
      {permit.expires_at && <Expiry expiresAt={permit.expires_at} />}
      {permit.review_notes && (
        <div className="u-margin-top-0p5rem u-padding-0p5rem-0p65rem-2 u-background-amber-50 u-border-1px-solid-amber-200 u-border-radius-6px">
          <strong>Staff Notes:</strong> {permit.review_notes}
        </div>
      )}
    </div>
  );
}
