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
import CreatePanel from '../../core/CreatePanel.jsx';
import BusyButton from '../../core/BusyButton.jsx';
import FormError from '../../core/FormError.jsx';
import { ASSET_CATEGORIES } from './assetCategories.js';
import type { Dispatch, FormEvent, Ref, SetStateAction } from 'react';
import type { AssetForm } from './AssetsManageTab.jsx';
import type { Asset } from './types.js';

export default function AssetFormPanel({
  editingId,
  assets,
  formHeadingRef,
  saveAsset,
  form,
  setForm,
  saveErr,
  saving,
  setEditingId,
  EMPTY_ASSET,
  setSaveErr,
}: {
  editingId: number | null;
  assets: Asset[];
  formHeadingRef: Ref<HTMLHeadingElement>;
  saveAsset: (e: FormEvent<HTMLFormElement>) => void;
  form: AssetForm;
  setForm: Dispatch<SetStateAction<AssetForm>>;
  saveErr: unknown;
  saving: boolean;
  setEditingId: (id: number | null) => void;
  EMPTY_ASSET: AssetForm;
  setSaveErr: (error: unknown) => void;
}) {
  return (
    <CreatePanel label="+ Add Asset" editing={Boolean(editingId)} savedCount={assets.length}>
      <div className="card">
        <h2 ref={formHeadingRef} tabIndex={-1} className="flush-top">{editingId ? 'Edit Municipal Asset' : 'Add Municipal Asset'}</h2>
        <form onSubmit={saveAsset} className="stack">
          <div className="field-row">
            <div>
              <label htmlFor="assetsmanagetab-asset-tag-auto-if-blank" className="muted hint-label">Asset Tag (auto if blank)</label>
              <input id="assetsmanagetab-asset-tag-auto-if-blank" className="input" value={form.asset_tag} onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, asset_tag: value })); }} placeholder="e.g. HYD-014" />
            </div>
            <div>
              <label htmlFor="assetsmanagetab-asset-name" className="muted hint-label">Asset Name (required)</label>
              <input id="assetsmanagetab-asset-name" className="input" required value={form.name} onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, name: value })); }} placeholder="e.g. Oak & Main Fire Hydrant" />
            </div>
            <div>
              <label htmlFor="assetsmanagetab-category" className="muted hint-label">Category</label>
              <select id="assetsmanagetab-category" className="input" value={form.category} onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, category: value })); }}>
                {ASSET_CATEGORIES.map((c) => <option key={c} value={c}>{c}</option>)}
              </select>
            </div>
            <div>
              <label htmlFor="assetsmanagetab-location" className="muted hint-label">Location</label>
              <input id="assetsmanagetab-location" className="input" value={form.location} onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, location: value })); }} placeholder="Address or intersection" />
            </div>
            <div>
              <label htmlFor="assetsmanagetab-status" className="muted hint-label">Status</label>
              <select id="assetsmanagetab-status" className="input" value={form.status} onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, status: value })); }}>
                <option value="operational">Operational</option>
                <option value="needs_maintenance">Needs Maintenance</option>
                <option value="out_of_service">Out of Service</option>
                <option value="retired">Retired</option>
              </select>
            </div>
            <div>
              <label htmlFor="assetsmanagetab-condition" className="muted hint-label">Condition</label>
              <select id="assetsmanagetab-condition" className="input" value={form.condition} onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, condition: value })); }}>
                <option value="excellent">Excellent</option>
                <option value="good">Good</option>
                <option value="fair">Fair</option>
                <option value="poor">Poor</option>
                <option value="critical">Critical</option>
              </select>
            </div>
            <div>
              <label htmlFor="assetsmanagetab-pm-interval-days-0-none" className="muted hint-label">PM Interval (Days, 0 = none)</label>
              <input id="assetsmanagetab-pm-interval-days-0-none" className="input" type="number" min={0} max={3650} value={form.maintenance_interval_days} onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, maintenance_interval_days: value })); }} />
            </div>
            <div>
              <label htmlFor="assetsmanagetab-last-maintained" className="muted hint-label">Last Maintained</label>
              <input id="assetsmanagetab-last-maintained" className="input" type="date" value={form.last_maintained_at} onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, last_maintained_at: value })); }} />
            </div>
            <div>
              <label htmlFor="assetsmanagetab-installed-date" className="muted hint-label">Installed Date</label>
              <input id="assetsmanagetab-installed-date" className="input" type="date" value={form.installed_date} onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, installed_date: value })); }} />
            </div>
            <div>
              <label htmlFor="assetsmanagetab-manufacturer" className="muted hint-label">Manufacturer</label>
              <input id="assetsmanagetab-manufacturer" className="input" value={form.manufacturer} onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, manufacturer: value })); }} />
            </div>
            <div>
              <label htmlFor="assetsmanagetab-model-serial" className="muted hint-label">Model / Serial #</label>
              <input id="assetsmanagetab-model-serial" className="input" value={form.model_serial} onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, model_serial: value })); }} />
            </div>
          </div>
          <div>
            <label htmlFor="assetsmanagetab-notes" className="muted hint-label">Notes</label>
            <input id="assetsmanagetab-notes" className="input" value={form.notes} onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, notes: value })); }} placeholder="Maintenance specifications or warranty notes" />
          </div>
        <FormError error={saveErr} fields={{ asset_tag: 'assetsmanagetab-asset-tag-auto-if-blank', name: 'assetsmanagetab-asset-name', category: 'assetsmanagetab-category', location: 'assetsmanagetab-location', status: 'assetsmanagetab-status', condition: 'assetsmanagetab-condition', maintenance_interval_days: 'assetsmanagetab-pm-interval-days-0-none', last_maintained_at: 'assetsmanagetab-last-maintained', installed_date: 'assetsmanagetab-installed-date', manufacturer: 'assetsmanagetab-manufacturer', model_serial: 'assetsmanagetab-model-serial', notes: 'assetsmanagetab-notes' }} />
          <div className="actions">
            <BusyButton type="submit" className="btn sm primary" busy={saving}>
              {saving ? 'Saving…' : (editingId ? 'Save Asset' : 'Add Asset')}
            </BusyButton>
            {editingId && (
              <button type="button" className="btn sm" onClick={() => { setEditingId(null); setForm(EMPTY_ASSET); setSaveErr(null); }}>
                Cancel
              </button>
            )}
          </div>
        </form>
      </div>
    </CreatePanel>
  );
}
