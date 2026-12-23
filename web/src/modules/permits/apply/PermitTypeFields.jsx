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
    <div className="row" style={{ marginBottom: '.85rem' }}>
      <div className="field" style={{ flex: 1, minWidth: '220px' }}>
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
      <div className="field" style={{ flex: 2, minWidth: '260px' }}>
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
      {selectedType?.comes_with_purchase && (
        <div role="alert" style={{ marginBottom: '.85rem' }}>
          This permit comes with a reservation, so there is no application here.{' '}
          <a href="/reserve">Make a reservation</a> to get it.
        </div>
      )}

      {selectedUse && (selectedUse.requires_coi || selectedUse.requires_plans || selectedUse.requires_survey) && (
        <div className="muted" style={{ fontSize: '.86rem', marginBottom: '.85rem' }}>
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
