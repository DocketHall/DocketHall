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
import Tag from '../../../core/Tag.jsx';
import React from 'react';
import BusyButton from '../../../core/BusyButton.jsx';
import { formatDateOnly } from '../../../core/api.js';
import { permitExpiryInfo } from '../MyPermitsPage.jsx';
import { buildPaymentUrl, payerFromPermit } from '../../../core/paymentUrl.js';
import { owedCents } from '../permitFees.js';
import type { PermitDetail } from '../detailTypes.js';
import { inWords } from '../../../core/words.js';

function Expiry({ expiresAt }: { expiresAt: string }) {
  const exp = permitExpiryInfo(expiresAt);
  return (
    <div>
      <strong>Expires:</strong>{' '}
      {exp?.tone
        ? <Tag tone={exp.tone}>{exp.label}</Tag>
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
            href={buildPaymentUrl(externalPayUrl, permit.permit_number, owedCents(permit), payerFromPermit(permit))}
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

/** What the applicant sees of the review. */
export default function ApplicantStatus({ permit, ...pay }: Payment) {
  return (
    <div className="record-facts">
      <div><strong>Status:</strong> {inWords('permit_status', permit.status)}</div>
      {permit.what_next && <div><strong>What happens next:</strong> {permit.what_next}</div>}
      <div><strong>Fee:</strong> {permit.fee_amount ? `${moneyText(permit.fee_amount)} (${permit.payment_text})` : permit.payment_text}{permit.fee_on_bill && <> {permit.fee_on_bill.text}</>}</div>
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
