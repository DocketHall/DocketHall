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
import Field from '../../../core/Field.jsx';
import { upfrontFeeCents } from '../permitFees.js';
import { documentChecklist } from './missingDocuments.js';
import type { Catalog, PermitType, PermitUse } from '../detailTypes.js';
import type { ApplicationForm } from './useApplicationFields.js';
import type { Labels } from './applicationLabels.js';

export function TypeAndUseSelects({ catalog, form, labels, availableUses, selectedType }: {
  catalog: Catalog; form: ApplicationForm; labels: Labels; availableUses: PermitUse[]; selectedType?: PermitType | null;
}) {
  const { typeId, useId, setTypeId, setUseId } = form;
  return (
    <>
      <Field label={labels.permit_type_id} required>
        <select
          id="permit-type-sel"
          name="permit_type_id"
          value={typeId}
          onChange={(e) => {
            const nextType = e.target.value;
            setTypeId(nextType);
            const typeUses = (catalog.uses || []).filter(u => String(u.permit_type_id) === nextType);
            setUseId(typeUses.length === 1 ? String(typeUses[0].id) : '');
          }}
        >
          <option value="">Choose a permit type…</option>
          {(catalog.types || []).map(t => (
            <option key={t.id} value={t.id}>{t.name}</option>
          ))}
        </select>
      </Field>
      <Field label={labels.permit_use_id} required>
        <select id="permit-use-sel" name="permit_use_id" value={useId} disabled={!typeId} onChange={(e) => setUseId(e.target.value)}>
          <option value="">{typeId ? 'Choose what the permit is for…' : 'Choose a permit type first'}</option>
          {availableUses.map(u => (
            <option key={u.id} value={u.id}>{u.name}{upfrontFeeCents(selectedType, u) == null && u.fee_amount ? ` (${moneyText(u.fee_amount)})` : ''}</option>
          ))}
        </select>
      </Field>
    </>
  );
}

export function PermitNotices({ selectedType, selectedUse }: { selectedType?: PermitType | null; selectedUse?: PermitUse | null }) {
  return (
    <>
      {selectedType?.comes_with_purchase && (
        <div role="alert">
          This permit comes with a reservation, so there is no application here.{' '}
          <a href="/reserve">Make a reservation</a> to get it.
        </div>
      )}

      {documentChecklist(selectedUse).length > 0 && (
        <div className="field-hint">
          <strong>Checklist for this permit:</strong>{' '}
          {documentChecklist(selectedUse).map((d) => (d.required ? d.name : `${d.name} (optional)`)).join(' · ')}
        </div>
      )}
    </>
  );
}
