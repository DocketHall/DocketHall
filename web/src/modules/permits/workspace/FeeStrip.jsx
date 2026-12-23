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
const DUE = { padding: '.4rem .7rem', border: '1px solid #f59e0b', borderRadius: 6, background: '#fffbeb', fontSize: '.84rem' };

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
        <strong style={{ color: '#92400e' }}>{fmtUsd(balance)}</strong>
        <span style={{ marginLeft: '.4rem', color: '#b45309', fontWeight: 600 }}>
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
          <strong style={{ color: '#92400e' }}>{fmtUsd(balance)}</strong>
          <span style={{ marginLeft: '.4rem', color: '#b45309', fontWeight: 600 }}>· Pay Online →</span>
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
        <strong style={{ color: '#92400e' }}>{fmtUsd(balance)}</strong>
        <span style={{ marginLeft: '.4rem', color: '#b45309', fontWeight: 600 }}>· View Fees →</span>
      </button>
    );
  }
  return (
    <div style={{ padding: '.4rem .7rem', border: '1px solid #86efac', borderRadius: 6, background: '#f0fdf4', fontSize: '.84rem' }}>
      <span className="muted">Balance Due: </span>
      <strong style={{ color: '#166534' }}>{fmtUsd(balance)}</strong>
    </div>
  );
}

export default function FeeStrip({ permit, ...pay }) {
  const fs = permit.fee_summary || {};
  const assessed = Number(fs.fees_assessed_cents || 0);
  const paid = Number(fs.payments_cents || 0) + Number(fs.waivers_cents || 0);
  const balance = Number(fs.balance_due_cents || 0);
  return (
    <div style={{ display: 'flex', flexWrap: 'wrap', gap: '.5rem', marginBottom: '.75rem' }}>
      <div style={{ padding: '.4rem .7rem', border: '1px solid #e2e8f0', borderRadius: 6, background: '#f8fafc', fontSize: '.84rem' }}>
        <span className="muted">Total Assessed: </span>
        <strong>{assessed > 0 ? fmtUsd(assessed) : (permit.fee_amount || '$0.00')}</strong>
      </div>
      <div style={{ padding: '.4rem .7rem', border: '1px solid #e2e8f0', borderRadius: 6, background: '#f8fafc', fontSize: '.84rem' }}>
        <span className="muted">Total Paid: </span>
        <strong>{fmtUsd(paid)}</strong>
      </div>
      {Number(fs.escrow_due_cents || 0) > 0 && (
        <div style={{ padding: '.4rem .7rem', border: '1px solid #f59e0b', borderRadius: 6, background: '#fffbeb', fontSize: '.84rem' }}>
          <span className="muted">Refundable Escrow Due: </span>
          <strong style={{ color: '#92400e' }}>{fmtUsd(fs.escrow_due_cents)}</strong>
        </div>
      )}
      <BalanceDue permit={permit} balance={balance} {...pay} />
    </div>
  );
}
