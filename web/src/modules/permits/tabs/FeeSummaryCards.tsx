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
import { formatCents } from '../../../core/money.js';
import type { FeeSummary } from '../detailTypes.js';

/** What the permit's ledger adds up to. */
export default function FeeSummaryCards({ fs }: { fs: FeeSummary }) {
  return (
    <div className="cluster gap-below">
      <div className="surface box-pad-sm grow min-xs">
        <div className="muted">Fees Assessed</div>
        <strong>{formatCents(fs.fees_assessed_cents)}</strong>
      </div>
      <div className="surface box-pad-sm grow min-xs">
        <div className="muted">Paid</div>
        <strong>{formatCents(fs.payments_cents)}</strong>
      </div>
      <div className="surface box-pad-sm grow min-xs">
        <div className="muted">Waived</div>
        <strong>{formatCents(fs.waivers_cents)}</strong>
      </div>
      <div className={`${(fs.balance_due_cents || 0) > 0 ? 'box-warn' : 'box-success'} box-pad-sm grow min-xs`}>
        <div className="muted">Balance Due</div>
        <strong>{formatCents(fs.balance_due_cents)}</strong>
        {(fs.escrow_shortfall_due_cents || 0) > 0 && <div className="help-text">Includes {formatCents(fs.escrow_shortfall_due_cents)} of consultant costs above escrow</div>}
        {(fs.overpaid_cents || 0) > 0 && <div className="help-text text-warn">Overpaid by {formatCents(fs.overpaid_cents)}</div>}
        {(fs.not_collected_cents || 0) > 0 && <div className="help-text">{formatCents(fs.not_collected_cents)} was unpaid and is not collected</div>}
      </div>
      <div className="box-info box-pad-sm grow min-xs">
        <div className="muted"><TermTip term="Escrow" /> Held</div>
        <strong>{formatCents(fs.escrow_held_cents)}</strong>
        {(fs.escrow_charged_cents || 0) > 0 && <div className="help-text">{formatCents(fs.escrow_charged_cents)} of consultant costs recorded</div>}
        {(fs.escrow_due_cents || 0) > 0 && (
          <div className="help-text text-warn">{formatCents(fs.escrow_due_cents)} still due before issuance</div>
        )}
      </div>
    </div>
  );
}
