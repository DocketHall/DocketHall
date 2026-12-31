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

import { api } from '../../../core/api.js';
import { refresh } from '../../../core/loaded.js';
import { useSubmit } from '../../../core/useSubmit.js';
import BusyButton from '../../../core/BusyButton.jsx';
import FormError from '../../../core/FormError.jsx';
import PermitCategoryCard from './PermitCategoryCard.jsx';
import type { CatalogAdmin } from './useCatalogAdmin.js';

export default function PermitCategoriesCard({ vm }: { vm: CatalogAdmin }) {
  const { setExpandSignal, newTypeName, setTypeError, types, newTypeKind, newTypeExpRule, setNewTypeName, typeError, setNewTypeKind, setNewTypeExpRule, uses, showToast, expandSignal } = vm;
  const [adding, addCategory] = useSubmit(async () => {
    setTypeError(null);
    if (!newTypeName.trim()) {
      setTypeError({ message: 'Type a name for the new category.', detail: [{ loc: ['name'], msg: 'Type a name for the new category.' }] });
      return;
    }
    try {
      await api('/api/permits/admin/types', {
        method: 'POST',
        body: JSON.stringify({
          name: newTypeName.trim(),
          sort_order: types.length + 1,
          kind: newTypeKind,
          expiration_rule: newTypeExpRule,
        }),
      });
      setNewTypeName('');
      await refresh('/api/permits');
    } catch (err) {
      setTypeError(err);
    }
  });
  return (
    <div className="card">
      <div className="between card-heading">
        <h2>Permit Categories &amp; Items</h2>
        <div className="actions">
          <button type="button" className="btn sm" onClick={() => setExpandSignal({ open: true, v: Date.now() })}>
            Expand All
          </button>
          <button type="button" className="btn sm" onClick={() => setExpandSignal({ open: false, v: Date.now() })}>
            Collapse All
          </button>
        </div>
      </div>
      <p className="muted card-intro">
        Each <strong>Permit Category</strong> (e.g., Building Permit, Variance Application) defines the form fields and renewal rules.
        Inside each category, add specific <strong>Permit Items</strong> (e.g., Deck, New Home) with their fee and required attachments (COI, Plans, Survey).
      </p>

      <form
        className="row ruled gap-below"
        onSubmit={addCategory}
      >
        <FormError error={typeError} />
        <div className="field field-wide">
          <label htmlFor="permitcatalogadminpage-new-permit-category">New Permit Category</label>
          <input id="permitcatalogadminpage-new-permit-category" placeholder="e.g. Small Craft Permits, Golf Cart Permits" name="name" value={newTypeName} onChange={(e) => setNewTypeName(e.target.value)} />
        </div>
        <div className="field field-grow">
          <label htmlFor="permitcatalogadminpage-form-style-2">Form Style</label>
          <select id="permitcatalogadminpage-form-style-2"
            name="kind" value={newTypeKind}
            onChange={(e) => {
              const k = e.target.value;
              setNewTypeKind(k);
              if (k === 'annual_license' && newTypeExpRule === 'none') setNewTypeExpRule('calendar_year');
            }}
          >
            <option value="construction">Zoning / Construction</option>
            <option value="annual_license">Annual License / Permit</option>
          </select>
        </div>
        <div className="field field-grow">
          <label htmlFor="permitcatalogadminpage-auto-expiration-on-issue">Auto-Expiration on Issue</label>
          <select id="permitcatalogadminpage-auto-expiration-on-issue" name="expiration_rule" value={newTypeExpRule} onChange={(e) => setNewTypeExpRule(e.target.value)}>
            <option value="none">None</option>
            <option value="calendar_year">End of Year (Dec 31)</option>
            <option value="one_year">1 Year (365 days)</option>
          </select>
        </div>
        <BusyButton type="submit" className="btn sm primary" busy={adding}>{adding ? 'Adding…' : '+ Add Category'}</BusyButton>
      </form>

      {types.map((t) => (
        <PermitCategoryCard
          key={t.id}
          permitType={t}
          uses={uses.filter(u => u.permit_type_id === t.id)}
          showToast={showToast}
          expandSignal={expandSignal}
        />
      ))}
    </div>
  );
}
