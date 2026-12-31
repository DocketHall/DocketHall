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
import RequiredMark from '../../core/RequiredMark.jsx';
import CreatePanel from '../../core/CreatePanel.jsx';
import BusyButton from '../../core/BusyButton.jsx';
import Form from '../../core/Form.jsx';
import { useAppForm } from '../../core/form.js';
import { api } from '../../core/api.js';
import { refresh } from '../../core/loaded.js';
import { useToast } from '../../core/toast.jsx';
import { ASSET_CATEGORIES } from './assetCategories.js';
import type { Ref } from 'react';
import type { Asset } from './types.js';
import WordOptions from '../../core/WordOptions.jsx';
import type { ComplaintAssetOut } from '../../core/apiTypes/index.js';

const EMPTY_ASSET = {
  asset_tag: '',
  name: '',
  category: 'Streets & Sidewalks',
  location: '',
  status: 'operational',
  condition: 'good',
  manufacturer: '',
  model_serial: '',
  installed_date: '',
  warranty_expires: '',
  maintenance_interval_days: '0',
  last_maintained_at: '',
  notes: '',
};

type AssetForm = typeof EMPTY_ASSET;

// The entries are EMPTY_ASSET's own keys, which TypeScript cannot follow through fromEntries.
const assetToForm = (a: Asset) => (Object.fromEntries(
  Object.entries(EMPTY_ASSET).map(([key, empty]) => [key, String(a[key as keyof AssetForm] || empty)]),
) as AssetForm);

/** With the days as a number, where they are among the fields. */
const payloadOf = ({ maintenance_interval_days: days, ...form }: Partial<AssetForm>) => ({
  ...form, ...(days !== undefined && { maintenance_interval_days: Number(days || 0) }),
});

const FIELDS = {
  asset_tag: 'assetsmanagetab-asset-tag-auto-if-blank',
  name: 'assetsmanagetab-asset-name',
  category: 'assetsmanagetab-category',
  location: 'assetsmanagetab-location',
  status: 'assetsmanagetab-status',
  condition: 'assetsmanagetab-condition',
  maintenance_interval_days: 'assetsmanagetab-pm-interval-days-0-none',
  last_maintained_at: 'assetsmanagetab-last-maintained',
  installed_date: 'assetsmanagetab-installed-date',
  manufacturer: 'assetsmanagetab-manufacturer',
  model_serial: 'assetsmanagetab-model-serial',
  notes: 'assetsmanagetab-notes',
};

/** Adds an asset, or changes the one being edited. */
function AssetFields({ asset, onClose }: { asset: Asset | null; onClose: () => void }) {
  const showToast = useToast();
  const form = useAppForm({
    values: asset ? assetToForm(asset) : EMPTY_ASSET,
    blankAfter: !asset,
    send: (values, { changes }) => (asset
      ? api<ComplaintAssetOut>(`/api/complaints/assets/${asset.id}`, { method: 'PATCH', body: JSON.stringify(payloadOf(changes)), opened: asset })
      : api<ComplaintAssetOut>('/api/complaints/assets', { method: 'POST', body: JSON.stringify(payloadOf(values)) })),
    done: async () => {
      showToast(asset ? 'Asset updated' : 'Asset added to inventory', 'ok');
      onClose();
      await refresh('/api/complaints');
    },
  });
  return (
    <Form of={form} className="stack" fields={FIELDS}>
      <div className="field-row">
        <div>
          <label htmlFor="assetsmanagetab-asset-tag-auto-if-blank" className="muted hint-label">Asset Tag (auto if blank)</label>
          <input id="assetsmanagetab-asset-tag-auto-if-blank" className="input" {...form.register('asset_tag')} placeholder="e.g. HYD-014" />
        </div>
        <div>
          <label htmlFor="assetsmanagetab-asset-name" className="muted hint-label">Asset Name<RequiredMark /></label>
          <input id="assetsmanagetab-asset-name" className="input" required {...form.register('name')} placeholder="e.g. Oak & Main Fire Hydrant" />
        </div>
        <div>
          <label htmlFor="assetsmanagetab-category" className="muted hint-label">Category</label>
          <select id="assetsmanagetab-category" className="input" {...form.register('category')}>
            {ASSET_CATEGORIES.map((c) => <option key={c} value={c}>{c}</option>)}
          </select>
        </div>
        <div>
          <label htmlFor="assetsmanagetab-location" className="muted hint-label">Location</label>
          <input id="assetsmanagetab-location" className="input" {...form.register('location')} placeholder="Address or intersection" />
        </div>
        <div>
          <label htmlFor="assetsmanagetab-status" className="muted hint-label">Status</label>
          <select id="assetsmanagetab-status" className="input" {...form.register('status')}>
            <WordOptions kind="asset_status" />
          </select>
        </div>
        <div>
          <label htmlFor="assetsmanagetab-condition" className="muted hint-label">Condition</label>
          <select id="assetsmanagetab-condition" className="input" {...form.register('condition')}>
            <WordOptions kind="asset_condition" />
          </select>
        </div>
        <div>
          <label htmlFor="assetsmanagetab-pm-interval-days-0-none" className="muted hint-label">PM Interval (Days, 0 = none)</label>
          <input id="assetsmanagetab-pm-interval-days-0-none" className="input" type="number" min={0} max={3650} {...form.register('maintenance_interval_days')} />
        </div>
        <div>
          <label htmlFor="assetsmanagetab-last-maintained" className="muted hint-label">Last Maintained</label>
          <input id="assetsmanagetab-last-maintained" className="input" type="date" {...form.register('last_maintained_at')} />
        </div>
        <div>
          <label htmlFor="assetsmanagetab-installed-date" className="muted hint-label">Installed Date</label>
          <input id="assetsmanagetab-installed-date" className="input" type="date" {...form.register('installed_date')} />
        </div>
        <div>
          <label htmlFor="assetsmanagetab-manufacturer" className="muted hint-label">Manufacturer</label>
          <input id="assetsmanagetab-manufacturer" className="input" {...form.register('manufacturer')} />
        </div>
        <div>
          <label htmlFor="assetsmanagetab-model-serial" className="muted hint-label">Model / Serial #</label>
          <input id="assetsmanagetab-model-serial" className="input" {...form.register('model_serial')} />
        </div>
      </div>
      <div>
        <label htmlFor="assetsmanagetab-notes" className="muted hint-label">Notes</label>
        <input id="assetsmanagetab-notes" className="input" {...form.register('notes')} placeholder="Maintenance specifications or warranty notes" />
      </div>
      <div className="actions">
        <BusyButton type="submit" className="btn sm primary" busy={form.busy}>
          {form.busy ? 'Saving…' : (asset ? 'Save Asset' : 'Add Asset')}
        </BusyButton>
        {asset && <button type="button" className="btn sm" onClick={onClose}>Cancel</button>}
      </div>
    </Form>
  );
}

export default function AssetFormPanel({ editing, savedCount, headingRef, onClose }: {
  editing: Asset | null;
  savedCount: number;
  headingRef: Ref<HTMLHeadingElement>;
  onClose: () => void;
}) {
  return (
    <CreatePanel label="+ Add Asset" editing={Boolean(editing)} savedCount={savedCount}>
      <div className="card">
        <h2 ref={headingRef} tabIndex={-1} className="flush-top">{editing ? 'Edit Municipal Asset' : 'Add Municipal Asset'}</h2>
        <AssetFields key={editing?.id ?? 'new'} asset={editing} onClose={onClose} />
      </div>
    </CreatePanel>
  );
}
