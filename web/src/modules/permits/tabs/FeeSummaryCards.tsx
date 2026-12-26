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
import TermTip from '../TermTip.jsx';
import { formatLedgerCents as fmt } from './feeLedgerFormat.js';
import type { FeeSummary } from '../detailTypes.js';

/** What the permit's ledger adds up to. */
export default function FeeSummaryCards({ fs }: { fs: FeeSummary }) {
  return (
    <div className="cluster gap-below">
      <div className="surface box-pad-sm grow min-xs">
        <div className="muted">Fees Assessed</div>
        <strong>{fmt(fs.fees_assessed_cents)}</strong>
      </div>
      <div className="surface box-pad-sm grow min-xs">
        <div className="muted">Paid</div>
        <strong>{fmt(fs.payments_cents)}</strong>
      </div>
      <div className="surface box-pad-sm grow min-xs">
        <div className="muted">Waived</div>
        <strong>{fmt(fs.waivers_cents)}</strong>
      </div>
      <div className={`${(fs.balance_due_cents || 0) > 0 ? 'box-warn' : 'box-success'} box-pad-sm grow min-xs`}>
        <div className="muted">Balance Due</div>
        <strong>{fmt(fs.balance_due_cents)}</strong>
        {(fs.overpaid_cents || 0) > 0 && <div className="help-text text-warn">Overpaid by {fmt(fs.overpaid_cents)}</div>}
        {(fs.not_collected_cents || 0) > 0 && <div className="help-text">{fmt(fs.not_collected_cents)} was unpaid and is not collected</div>}
      </div>
      <div className="box-info box-pad-sm grow min-xs">
        <div className="muted"><TermTip term="Escrow" /> Held</div>
        <strong>{fmt(fs.escrow_held_cents)}</strong>
        {(fs.escrow_due_cents || 0) > 0 && (
          <div className="help-text text-warn">{fmt(fs.escrow_due_cents)} still due before issuance</div>
        )}
      </div>
    </div>
  );
}
