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
import { upfrontFeeCents } from '../permitFees.js';

export function TypeAndUseSelects({ catalog, form, availableUses, selectedType }) {
  const { typeId, useId, setTypeId, setUseId } = form;
  return (
    <div className="row u-margin-bottom-0p85rem">
      <div className="field u-flex-1 u-min-width-220px">
        <label htmlFor="permit-type-sel">Permit Type (required)</label>
        <select
          id="permit-type-sel"
          required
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
      </div>
      <div className="field u-flex-2 u-min-width-260px">
        <label htmlFor="permit-use-sel">Permit Application / Use (required)</label>
        <select id="permit-use-sel" required value={useId} disabled={!typeId} onChange={(e) => setUseId(e.target.value)}>
          <option value="">{typeId ? 'Choose what the permit is for…' : 'Choose a permit type first'}</option>
          {availableUses.map(u => (
            <option key={u.id} value={u.id}>{u.name}{upfrontFeeCents(selectedType, u) == null && u.fee_amount ? ` (${u.fee_amount})` : ''}</option>
          ))}
        </select>
      </div>
    </div>
  );
}

export function PermitNotices({ selectedType, selectedUse }) {
  return (
    <>
      {selectedType?.sold_by_spot && (
        <div role="alert" className="u-margin-bottom-0p85rem">
          This permit comes with a reserved spot, so there is no application here.{' '}
          <a href="/reserve">Choose your spot</a> to get it.
        </div>
      )}

      {selectedUse && (selectedUse.requires_coi || selectedUse.requires_plans || selectedUse.requires_survey) && (
        <div className="muted u-font-size-0p86rem u-margin-bottom-0p85rem">
          <strong>Checklist for this permit:</strong>{' '}
          {[
            selectedUse.requires_coi && 'Certificate of Insurance',
            selectedUse.requires_plans && 'Design Plans',
            selectedUse.requires_survey && 'Land Survey / Photos',
          ].filter(Boolean).join(' · ')}
        </div>
      )}
    </>
  );
}
