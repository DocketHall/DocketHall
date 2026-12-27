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


import { moneyText } from '../../../core/money.js';
import React from 'react';
import BusyButton from '../../../core/BusyButton.jsx';
import { formatStatusLabel } from '../../../core/StatusBadge.jsx';
import { formatDateOnly } from '../../../core/api.js';
import { permitExpiryInfo } from '../MyPermitsPage.jsx';
import { buildPaymentUrl } from '../../../core/paymentUrl.js';
import { owedCents } from '../permitFees.js';
import { UNPAYABLE_STATUSES } from '../statuses.js';
import type { PermitDetail } from '../detailTypes.js';

function Expiry({ expiresAt }: { expiresAt: string }) {
  const exp = permitExpiryInfo(expiresAt);
  return (
    <div>
      <strong>Expires:</strong>{' '}
      {exp && exp.cls !== 'muted'
        ? <span className={exp.cls}>{exp.label}</span>
        : formatDateOnly(expiresAt)}
    </div>
  );
}

interface Payment {
  permit: PermitDetail;
  paymentsEnabled?: boolean;
  externalPayUrl?: string;
  payInstructions?: string;
  amountDue?: string | null;
  busy?: boolean;
  startPermitCheckout: () => void;
}

function PayFee({ permit, paymentsEnabled, externalPayUrl, payInstructions, amountDue, busy, startPermitCheckout }: Payment) {
  // Checkout refuses these; a balance still owed is settled with the city.
  if (UNPAYABLE_STATUSES.includes(permit.status)) return null;
  return (
    <>
      {paymentsEnabled && amountDue && (
        <div className="gap-around">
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
        <div className="gap-around">
          <a
            className="btn sm primary"
            href={buildPaymentUrl(externalPayUrl, permit.permit_number, owedCents(permit))}
            target="_blank"
            rel="noreferrer"
          >
            Pay Fee Online ({amountDue})
          <span className="sr-only"> (opens in new tab)</span></a>
        </div>
      )}
      {/* Shown whether or not paying online is offered, since it can fail. */}
      {amountDue && (
        <div className="surface box-pad-sm gap-above-sm keep-lines">
          <strong>Other ways to pay:</strong> by check or in person at City Hall. Give your permit number, {permit.permit_number}.
          {payInstructions && <div>{payInstructions}</div>}
        </div>
      )}
    </>
  );
}

/** A fee of zero is not "unpaid". */
const nothingToPay = (permit: PermitDetail) => permit.payment_status === 'unpaid' && /^\$?0+(\.0+)?$/.test(permit.fee_amount || '')
  && !Number(permit.fee_summary?.balance_due_cents || 0) && !Number(permit.fee_summary?.escrow_due_cents || 0);

/** What the applicant sees of the review. */
export default function ApplicantStatus({ permit, ...pay }: Payment) {
  return (
    <div className="record-facts">
      <div><strong>Status:</strong> {formatStatusLabel(permit.status)}</div>
      <div><strong>Fee:</strong> {moneyText(permit.fee_amount) || 'TBD'} ({nothingToPay(permit) ? 'Nothing due' : formatStatusLabel(permit.payment_status)})</div>
      <PayFee permit={permit} {...pay} />
      {permit.expires_at && <Expiry expiresAt={permit.expires_at} />}
      {permit.review_notes && (
        <div className="box-warn box-pad-sm gap-above-sm">
          <strong>Staff Notes:</strong> {permit.review_notes}
        </div>
      )}
    </div>
  );
}
