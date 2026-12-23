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
import { buildPermitPaymentUrl } from '../../../core/paymentUrl.js';

const fmtUsd = (c) => `$${(c / 100).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
const DUE = { padding: '.4rem .7rem', border: '1px solid var(--c-amber-500)', borderRadius: 6, background: 'var(--c-amber-50)', fontSize: '.84rem' };

/** The balance, as whatever paying it takes: checkout, the city's payment site, or the fees tab. */
function BalanceDue({ permit, balance, paymentsEnabled, externalPayUrl, busy, startPermitCheckout, setTab }) {
  if (balance > 0 && paymentsEnabled) {
    return (
      <BusyButton
        type="button"
        busy={busy}
        onClick={startPermitCheckout}
        style={{ margin: 0, width: 'auto', ...DUE, cursor: 'pointer' }}
      >
        <span className="muted">Balance Due: </span>
        <strong className="u-color-amber-800">{fmtUsd(balance)}</strong>
        <span className="u-margin-left-0p4rem u-color-amber-700 u-font-weight-600">
          {busy ? 'Redirecting…' : '· Pay Now →'}
        </span>
      </BusyButton>
    );
  }
  if (balance > 0 && externalPayUrl) {
    return (
      <a
        href={buildPermitPaymentUrl(externalPayUrl, permit)}
        target="_blank"
        rel="noreferrer"
        style={{ ...DUE, textDecoration: 'none', display: 'inline-block' }}
      >
          <span className="muted">Balance Due: </span>
          <strong className="u-color-amber-800">{fmtUsd(balance)}</strong>
          <span className="u-margin-left-0p4rem u-color-amber-700 u-font-weight-600">· Pay Online →</span>
        <span className="sr-only"> (opens in new tab)</span></a>
    );
  }
  if (balance > 0) {
    return (
      <button
        type="button"
        onClick={() => setTab('fees')}
        style={{ margin: 0, width: 'auto', ...DUE, cursor: 'pointer' }}
      >
        <span className="muted">Balance Due: </span>
        <strong className="u-color-amber-800">{fmtUsd(balance)}</strong>
        <span className="u-margin-left-0p4rem u-color-amber-700 u-font-weight-600">· View Fees →</span>
      </button>
    );
  }
  return (
    <div className="u-padding-0p4rem-0p7rem u-border-1px-solid-green-300 u-border-radius-6px u-background-green-50 u-font-size-0p84rem">
      <span className="muted">Balance Due: </span>
      <strong className="u-color-green-800">{fmtUsd(balance)}</strong>
    </div>
  );
}

export default function FeeStrip({ permit, ...pay }) {
  const fs = permit.fee_summary || {};
  const assessed = Number(fs.fees_assessed_cents || 0);
  const paid = Number(fs.payments_cents || 0) + Number(fs.waivers_cents || 0);
  const balance = Number(fs.balance_due_cents || 0);
  return (
    <div className="u-display-flex u-flex-wrap-wrap u-gap-0p5rem u-margin-bottom-0p75rem">
      <div className="u-padding-0p4rem-0p7rem u-border-1px-solid-slate-200 u-border-radius-6px u-background-slate-50 u-font-size-0p84rem">
        <span className="muted">Total Assessed: </span>
        <strong>{assessed > 0 ? fmtUsd(assessed) : (permit.fee_amount || '$0.00')}</strong>
      </div>
      <div className="u-padding-0p4rem-0p7rem u-border-1px-solid-slate-200 u-border-radius-6px u-background-slate-50 u-font-size-0p84rem">
        <span className="muted">Total Paid: </span>
        <strong>{fmtUsd(paid)}</strong>
      </div>
      {Number(fs.escrow_due_cents || 0) > 0 && (
        <div className="u-padding-0p4rem-0p7rem u-border-1px-solid-amber-500 u-border-radius-6px u-background-amber-50 u-font-size-0p84rem">
          <span className="muted">Refundable Escrow Due: </span>
          <strong className="u-color-amber-800">{fmtUsd(fs.escrow_due_cents)}</strong>
        </div>
      )}
      <BalanceDue permit={permit} balance={balance} {...pay} />
    </div>
  );
}
