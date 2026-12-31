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

import { useWatch } from 'react-hook-form';
import { api } from '../../../core/api.js';
import { NOT_SENT, useAppForm } from '../../../core/form.js';
import { useToast } from '../../../core/toast.jsx';
import BusyButton from '../../../core/BusyButton.jsx';
import Form from '../../../core/Form.jsx';
import type { PermitDetail } from '../detailTypes.js';
import type { PermitDetailOut } from '../../../core/apiTypes/index.js';

/** Works out permit and plan review fees from a valuation or floor area, and adds them to the ledger. */
export default function FeeCalculator({ permit, onUpdated }: { permit: PermitDetail; onUpdated: (permit: PermitDetail) => void }) {
  // As on applying by project value: plan review is charged for work that needs plans.
  const checklist = permit.document_checklist || [];
  const needsPlans = !checklist.length || checklist.some((item) => item.name === 'Design Plans');
  const showToast = useToast();
  const form = useAppForm({
    values: { valuation_dollars: '', square_feet: '', plan_review_pct: needsPlans ? '65' : '0' },
    record: permit.id,
    send: async (values) => {
      const valuation = Number(values.valuation_dollars) || 0;
      const area = Number(values.square_feet) || 0;
      if (!valuation && !area) return NOT_SENT;
      return api<PermitDetailOut>(`/api/permits/${permit.id}/fees/calculate`, {
        method: 'POST',
        body: JSON.stringify({
          valuation_dollars: valuation, square_feet: area, plan_review_pct: Number(values.plan_review_pct) || 0, add_to_ledger: true,
        }),
      });
    },
    done: (updated) => {
      onUpdated(updated);
      showToast('Calculated permit & plan review fees added to ledger', 'ok');
    },
  });
  const [valuation, area] = useWatch({ control: form.control, name: ['valuation_dollars', 'square_feet'] });
  const ids = { valuation_dollars: `fee-calc-val-${permit.id}`, square_feet: `fee-calc-sqft-${permit.id}`, plan_review_pct: `fee-calc-pct-${permit.id}` };

  return (
    <Form of={form} fields={ids} noValidate className="subpanel">
      <div className="row-title"><h3 className="plain-heading">Automated Valuation / Sq-Ft Fee Calculator</h3></div>
      <div className="row inline-entry">
        <div className="field field-grow">
          <label htmlFor={ids.valuation_dollars}>Valuation ($)</label>
          <input id={ids.valuation_dollars} type="number" min="0" placeholder="e.g. 50000" {...form.register('valuation_dollars')} />
        </div>
        <div className="field field-grow">
          <label htmlFor={ids.square_feet}>OR Sq. Ft.</label>
          <input id={ids.square_feet} type="number" min="0" placeholder="e.g. 1200" {...form.register('square_feet')} />
        </div>
        <div className="field field-short">
          <label htmlFor={ids.plan_review_pct}>Plan Review %</label>
          <input id={ids.plan_review_pct} type="number" min="0" max="100" {...form.register('plan_review_pct')} />
        </div>
        <BusyButton type="submit" className="btn sm" busy={form.busy || (!Number(valuation) && !Number(area))}>
          Calculate &amp; Add to Ledger
        </BusyButton>
      </div>
    </Form>
  );
}
