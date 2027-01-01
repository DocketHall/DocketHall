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


import { formatCents, moneyText } from '../../../core/money.js';
import React from 'react';
import BusyButton from '../../../core/BusyButton.jsx';
import { buildPaymentUrl, payerFromPermit } from '../../../core/paymentUrl.js';
import { owedCents } from '../permitFees.js';
import type { FeeSummary, PermitDetail } from '../detailTypes.js';

/** The balance, as whatever paying it takes: checkout, the city's payment site, or the fees tab. */
interface Payment {
  permit: PermitDetail;
  paymentsEnabled?: boolean;
  externalPayUrl?: string;
  busy?: boolean;
  startPermitCheckout: () => void;
  setTab: (tab: string) => void;
}

function BalanceDue({ permit, balance, paymentsEnabled, externalPayUrl, busy, startPermitCheckout, setTab }: Payment & { balance: number }) {
  if (balance > 0 && paymentsEnabled) {
    return (
      <BusyButton
        type="button"
        busy={busy}
        onClick={startPermitCheckout}
        className="box-warn box-pad-sm small-text clickable"
      >
        <span className="muted">Balance Due: </span>
        <strong>{formatCents(balance)}</strong>
        <span className="strong gap-left">
          {busy ? 'Redirecting…' : '· Pay Now →'}
        </span>
      </BusyButton>
    );
  }
  if (balance > 0 && externalPayUrl) {
    return (
      <a
        href={buildPaymentUrl(externalPayUrl, permit.permit_number, owedCents(permit), payerFromPermit(permit))}
        target="_blank"
        rel="noreferrer"
        className="box-warn box-pad-sm small-text clickable"
      >
          <span className="muted">Balance Due: </span>
          <strong>{formatCents(balance)}</strong>
          <span className="strong gap-left">· Pay Online →</span>
        <span className="sr-only"> (opens in new tab)</span></a>
    );
  }
  if (balance > 0) {
    return (
      <button
        type="button"
        onClick={() => setTab('fees')}
        className="box-warn box-pad-sm small-text clickable"
      >
        <span className="muted">Balance Due: </span>
        <strong>{formatCents(balance)}</strong>
        <span className="strong gap-left">· View Fees →</span>
      </button>
    );
  }
  return (
    <div className="box-success box-pad-sm small-text">
      <span className="muted">Balance Due: </span>
      <strong>{formatCents(balance)}</strong>
    </div>
  );
}

/** An amount that most permits do not have. */
function OtherAmount({ label, cents }: { label: string; cents?: number }) {
  if (!cents) return null;
  return (
    <div className="surface box-pad-sm small-text">
      <span className="muted">{label}: </span>
      <strong>{formatCents(cents)}</strong>
    </div>
  );
}

export default function FeeStrip({ permit, ...pay }: Payment) {
  const fs: FeeSummary = permit.fee_summary || {};
  const assessed = Number(fs.fees_assessed_cents || 0);
  const paid = Number(fs.payments_cents || 0);
  const balance = Number(fs.balance_due_cents || 0);
  return (
    <div className="cluster gap-below">
      <div className="surface box-pad-sm small-text">
        <span className="muted">Total Assessed: </span>
        <strong>{assessed > 0 ? formatCents(assessed) : (moneyText(permit.fee_amount) || '$0.00')}</strong>
      </div>
      <div className="surface box-pad-sm small-text">
        <span className="muted">Total Paid: </span>
        <strong>{formatCents(paid)}</strong>
      </div>
      <OtherAmount label="Consultant Costs Above Escrow" cents={fs.escrow_shortfall_cents} />
      <OtherAmount label="Waived" cents={fs.waivers_cents} />
      <OtherAmount label="Not Collected" cents={fs.not_collected_cents} />
      {Number(fs.escrow_due_cents || 0) > 0 && (
        <div className="box-warn box-pad-sm small-text">
          <span className="muted">Refundable Escrow Due: </span>
          <strong>{formatCents(fs.escrow_due_cents)}</strong>
        </div>
      )}
      <BalanceDue permit={permit} balance={balance} {...pay} />
    </div>
  );
}
