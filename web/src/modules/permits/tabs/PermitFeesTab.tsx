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

import React, { useState } from 'react';
import RequestAccessibleVersionButton from '../../../core/RequestAccessibleVersionButton.jsx';
import FeeSummaryCards from './FeeSummaryCards.jsx';
import FeeCalculator from './FeeCalculator.jsx';
import FeeEntryForm from './FeeEntryForm.jsx';
import FeeLedgerTable from './FeeLedgerTable.jsx';
import { formatLedgerCents as fmt } from './feeLedgerFormat.js';
import type { FeeSummary, Me, PermitDetail } from '../detailTypes.js';

export default function PermitFeesTab({ permit, me = null, isManager, paymentAsked = 0, onUpdated }: {
  permit: PermitDetail; me?: Me | null; isManager?: boolean; paymentAsked?: number; onUpdated: (permit: PermitDetail) => void;
}) {
  const [busy, setBusy] = useState(false);

  const fs: FeeSummary = permit.fee_summary || {};
  const entries = permit.fee_entries || [];

  return (
    <div className="card">
      <div className="between section-heading">
        <h2>Itemized Fee &amp; Escrow Ledger</h2>
        <div className="actions">
          <a className="btn sm" href={`/api/permits/${permit.id}/receipt`} target="_blank" rel="noreferrer">
            Download Receipt or Fee Statement PDF
          <span className="sr-only"> (opens in new tab)</span></a>
          {!isManager && (
            <RequestAccessibleVersionButton documentTitle={`Receipt for permit ${permit.permit_number}`} documentUrl={`/api/permits/${permit.id}/receipt`} me={me} />
          )}
        </div>
      </div>

      <FeeSummaryCards fs={fs} />

      {isManager && (
        <>
          <FeeCalculator permit={permit} busy={busy} setBusy={setBusy} onUpdated={onUpdated} />
          <FeeEntryForm permit={permit} paymentAsked={paymentAsked} busy={busy} setBusy={setBusy} onUpdated={onUpdated} />
          {!entries.length && Number(fs.fees_assessed_cents) > 0 && (
            <p className="muted flush-top">
              This permit has a quoted fee of {fmt(fs.fees_assessed_cents)}. Itemized fees you add here replace the quote;
              payments and waivers are applied to it.
            </p>
          )}
        </>
      )}

      <FeeLedgerTable permit={permit} entries={entries} isManager={isManager} busy={busy} setBusy={setBusy} onUpdated={onUpdated} />
    </div>
  );
}
