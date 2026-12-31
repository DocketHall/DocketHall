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
import { api } from '../../../core/api.js';
import { useToast } from '../../../core/toast.jsx';
import BusyButton from '../../../core/BusyButton.jsx';
import FormError from '../../../core/FormError.jsx';
import type { PermitDetail } from '../detailTypes.js';
import type { PermitDetailOut } from '../../../core/apiTypes/index.js';

/** Works out permit and plan review fees from a valuation or floor area, and adds them to the ledger. */
export default function FeeCalculator({ permit, busy, setBusy, onUpdated }: {
  permit: PermitDetail; busy: boolean; setBusy: (busy: boolean) => void; onUpdated: (permit: PermitDetail) => void;
}) {
  const [calcError, setCalcError] = useState<unknown>(null);
  const [calcVal, setCalcVal] = useState('');
  const [calcSqft, setCalcSqft] = useState('');
  // As on applying by project value: plan review is charged for work that needs plans.
  const checklist = permit.document_checklist || [];
  const [calcPlanPct, setCalcPlanPct] = useState(
    checklist.length > 0 && !checklist.some((item) => item.name === 'Design Plans') ? '0' : '65',
  );
  const showToast = useToast();

  return (
    <div className="subpanel">
      <div className="row-title"><h3 className="plain-heading">Automated Valuation / Sq-Ft Fee Calculator</h3></div>
      <FormError
        error={calcError}
        fields={{ valuation_dollars: `fee-calc-val-${permit.id}`, square_feet: `fee-calc-sqft-${permit.id}`, plan_review_pct: `fee-calc-pct-${permit.id}` }}
      />
      <div className="row inline-entry">
        <div className="field field-grow">
          <label htmlFor={`fee-calc-val-${permit.id}`}>Valuation ($)</label>
          <input id={`fee-calc-val-${permit.id}`} type="number" min="0" placeholder="e.g. 50000" value={calcVal} onChange={(e) => setCalcVal(e.target.value)} />
        </div>
        <div className="field field-grow">
          <label htmlFor={`fee-calc-sqft-${permit.id}`}>OR Sq. Ft.</label>
          <input id={`fee-calc-sqft-${permit.id}`} type="number" min="0" placeholder="e.g. 1200" value={calcSqft} onChange={(e) => setCalcSqft(e.target.value)} />
        </div>
        <div className="field field-short">
          <label htmlFor={`fee-calc-pct-${permit.id}`}>Plan Review %</label>
          <input id={`fee-calc-pct-${permit.id}`} type="number" min="0" max="100" value={calcPlanPct} onChange={(e) => setCalcPlanPct(e.target.value)} />
        </div>
        <BusyButton
          type="button"
          className="btn sm"
          busy={busy || (!Number(calcVal) && !Number(calcSqft))}
          onClick={async () => {
            setCalcError(null);
            setBusy(true);
            try {
              const updated = await api<PermitDetailOut>(`/api/permits/${permit.id}/fees/calculate`, {
                method: 'POST',
                body: JSON.stringify({
                  valuation_dollars: Number(calcVal) || 0,
                  square_feet: Number(calcSqft) || 0,
                  plan_review_pct: Number(calcPlanPct) || 0,
                  add_to_ledger: true,
                }),
              });
              onUpdated(updated);
              showToast('Calculated permit & plan review fees added to ledger', 'ok');
            } catch (err) {
              setCalcError(err);
            } finally {
              setBusy(false);
            }
          }}
        >
          Calculate &amp; Add to Ledger
        </BusyButton>
      </div>
    </div>
  );
}
