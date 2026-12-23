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

import React, { useCallback, useEffect, useRef, useState } from 'react';
import { useEditAddress } from '../../core/useEditAddress.js';
import { useFeature } from '../../core/features.js';
import { confirmAction } from '../../core/ConfirmDialog.jsx';
import DataTable from '../../core/DataTable.jsx';
import LoadingSkeleton from '../../core/LoadingSkeleton.jsx';
import StatusBadge from '../../core/StatusBadge.jsx';
import { api } from '../../core/api.js';
import CreatePanel from '../../core/CreatePanel.jsx';
import { useToast } from '../../core/toast.jsx';
import { editedFields } from '../../core/recordForm.js';
import LoadError from '../../core/LoadError.jsx';
import BusyButton from '../../core/BusyButton.jsx';
import FormError from '../../core/FormError.jsx';
import { useViewFocus } from '../../core/useViewFocus.js';
import { holdFocus } from '../../core/holdFocus.js';
import RowActions from '../../core/RowActions.jsx';

const ASSET_CATEGORIES = [
  'Streets & Sidewalks',
  'Water & Hydrants',
  'Stormwater & Culverts',
  'Streetlights & Signals',
  'Parks & Facilities',
  'Fleet & Equipment',
];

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
  maintenance_interval_days: /** @type {number | string} */ (0),
  last_maintained_at: '',
  notes: '',
};

const assetToForm = (a) => /** @type {typeof EMPTY_ASSET} */ (Object.fromEntries(
  Object.entries(EMPTY_ASSET).map(([key, empty]) => [key, a[key] || empty]),
));

export default function AssetsManageTab() {
  const workOrdersOn = useFeature('complaints', 'work_orders');
  const showToast = useToast();
  const [summary, setSummary] = useState(null);
  const [assets, setAssets] = useState([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState('');
  const seqRef = useRef(0);
  const [catFilter, setCatFilter] = useState('');
  const [dueOnly, setDueOnly] = useState(false);

  const [editingId, setEditingId] = useState(null);
  const [baseForm, setBaseForm] = useState(EMPTY_ASSET);
  const [form, setForm] = useState(EMPTY_ASSET);
  const [saving, setSaving] = useState(false);
  const [generatingPm, setGeneratingPm] = useState(false);
  const [saveErr, setSaveErr] = useState(null);
  const formHeadingRef = useViewFocus(editingId);

  const loadAssets = useCallback(async () => {
    const seq = ++seqRef.current;
    setLoading(true);
    setLoadError('');
    try {
      const qs = new URLSearchParams();
      if (catFilter) qs.set('category', catFilter);
      if (dueOnly) qs.set('due_only', 'true');
      const res = await api(`/api/complaints/assets?${qs.toString()}`);
      if (seq !== seqRef.current) return;
      setSummary(res.summary || null);
      setAssets(res.items || []);
    } catch (err) {
      if (seq === seqRef.current) setLoadError(err.message || 'Failed to load municipal assets');
    } finally {
      if (seq === seqRef.current) setLoading(false);
    }
  }, [catFilter, dueOnly]);

  useEffect(() => {
    loadAssets();
  }, [loadAssets]);

  async function saveAsset(e) {
    e.preventDefault();
    setSaving(true);
    setSaveErr(null);
    try {
      const payload = editingId ? editedFields(baseForm, form) : { ...form };
      if ('maintenance_interval_days' in payload) {
        payload.maintenance_interval_days = Number(payload.maintenance_interval_days || 0);
      }
      if (editingId) {
        await api(`/api/complaints/assets/${editingId}`, {
          method: 'PATCH',
          body: JSON.stringify(payload),
        });
        showToast('Asset updated', 'ok');
      } else {
        await api('/api/complaints/assets', {
          method: 'POST',
          body: JSON.stringify(payload),
        });
        showToast('Asset added to inventory', 'ok');
      }
      setEditingId(null);
      setForm(EMPTY_ASSET);
      await loadAssets();
    } catch (err) {
      setSaveErr(err);
    } finally {
      setSaving(false);
    }
  }

  function startEdit(a) {
    setEditingId(a.id);
    setBaseForm(assetToForm(a));
    setForm(assetToForm(a));
  }

  useEditAddress('asset', {
    rows: assets, editingId, open: startEdit,
    close: () => { setEditingId(null); setForm(EMPTY_ASSET); setSaveErr(null); },
  });

  async function deleteAsset(a) {
    const restore = holdFocus();
    if (!(await confirmAction(`Delete asset ${a.asset_tag} (${a.name})?`))) return;
    try {
      await api(`/api/complaints/assets/${a.id}`, { method: 'DELETE' });
      showToast('Asset deleted', 'ok');
      await loadAssets();
      restore();
    } catch (err) {
      showToast(err.message, 'error');
    }
  }

  async function generateDuePm() {
    setGeneratingPm(true);
    try {
      const res = await api('/api/complaints/assets/generate-pm-orders', {
        method: 'POST',
        body: JSON.stringify({}),
      });
      showToast(`Generated ${res.created_count || 0} preventive maintenance work order(s)`, 'ok');
      await loadAssets();
    } catch (err) {
      showToast(err.message || 'Failed to generate PM work orders', 'error');
    } finally {
      setGeneratingPm(false);
    }
  }

  async function createWoForAsset(a) {
    const restore = holdFocus();
    try {
      const wo = await api('/api/complaints/work-orders', {
        method: 'POST',
        body: JSON.stringify({
          category: a.category || 'Infrastructure',
          asset_id: a.asset_tag,
          asset_record_id: a.id,
          location: a.location,
          description: `Inspection / maintenance for ${a.name} (${a.asset_tag})`,
          priority: a.condition === 'critical' || a.condition === 'poor' ? 'high' : 'normal',
        }),
      });
      showToast(`Created work order ${wo.work_order_number} for ${a.asset_tag}`, 'ok');
      await loadAssets();
      restore();
    } catch (err) {
      showToast(err.message || 'Failed to create work order', 'error');
    }
  }

  return (
    <div style={{ display: 'grid', gap: '1rem' }}>
      {summary && (
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(150px, 1fr))', gap: 10 }}>
          <div className="card" style={{ margin: 0, padding: '.75rem 1rem' }}>
            <div className="muted" style={{ fontSize: '.75rem' }}>Total Assets</div>
            <div style={{ fontSize: '1.3rem', fontWeight: 700 }}>{summary.total}</div>
          </div>
          <div className="card" style={{ margin: 0, padding: '.75rem 1rem' }}>
            <div className="muted" style={{ fontSize: '.75rem' }}>Operational</div>
            <div style={{ fontSize: '1.3rem', fontWeight: 700, color: 'var(--cd-green-800)' }}>{summary.operational}</div>
          </div>
          <div className="card" style={{ margin: 0, padding: '.75rem 1rem' }}>
            <div className="muted" style={{ fontSize: '.75rem' }}>Needs Attention</div>
            <div style={{ fontSize: '1.3rem', fontWeight: 700, color: summary.needs_attention ? 'var(--cd-amber-700)' : 'inherit' }}>
              {summary.needs_attention}
            </div>
          </div>
          <div className="card" style={{ margin: 0, padding: '.75rem 1rem' }}>
            <div className="muted" style={{ fontSize: '.75rem' }}>PM Due / Overdue</div>
            <div style={{ fontSize: '1.3rem', fontWeight: 700, color: summary.pm_due ? 'var(--cd-red-800)' : 'inherit' }}>
              {summary.pm_due}
            </div>
          </div>
        </div>
      )}

      {workOrdersOn && (
        <div className="actions">
          <BusyButton
            type="button"
            className="btn"
            busy={generatingPm || !summary?.pm_due}
            onClick={generateDuePm}
          >
            {generatingPm ? 'Generating…' : `Generate Due PM Work Orders (${summary?.pm_due ?? 0})`}
          </BusyButton>
        </div>
      )}

      <CreatePanel label="+ Add Asset" editing={Boolean(editingId)} savedCount={assets.length}>
        <div className="card">
          <h2 ref={formHeadingRef} tabIndex={-1} style={{ marginTop: 0 }}>{editingId ? 'Edit Municipal Asset' : 'Add Municipal Asset'}</h2>
          <form onSubmit={saveAsset} style={{ display: 'grid', gap: '.65rem' }}>
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(min(240px, 100%), 1fr))', gap: '.6rem' }}>
              <div>
                <label htmlFor="assetsmanagetab-asset-tag-auto-if-blank" className="muted" style={{ fontSize: '.78rem', display: 'block' }}>Asset Tag (auto if blank)</label>
                <input id="assetsmanagetab-asset-tag-auto-if-blank" className="input" value={form.asset_tag} onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, asset_tag: value })); }} placeholder="e.g. HYD-014" />
              </div>
              <div>
                <label htmlFor="assetsmanagetab-asset-name" className="muted" style={{ fontSize: '.78rem', display: 'block' }}>Asset Name (required)</label>
                <input id="assetsmanagetab-asset-name" className="input" required value={form.name} onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, name: value })); }} placeholder="e.g. Oak & Main Fire Hydrant" />
              </div>
              <div>
                <label htmlFor="assetsmanagetab-category" className="muted" style={{ fontSize: '.78rem', display: 'block' }}>Category</label>
                <select id="assetsmanagetab-category" className="input" value={form.category} onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, category: value })); }}>
                  {ASSET_CATEGORIES.map((c) => <option key={c} value={c}>{c}</option>)}
                </select>
              </div>
              <div>
                <label htmlFor="assetsmanagetab-location" className="muted" style={{ fontSize: '.78rem', display: 'block' }}>Location</label>
                <input id="assetsmanagetab-location" className="input" value={form.location} onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, location: value })); }} placeholder="Address or intersection" />
              </div>
              <div>
                <label htmlFor="assetsmanagetab-status" className="muted" style={{ fontSize: '.78rem', display: 'block' }}>Status</label>
                <select id="assetsmanagetab-status" className="input" value={form.status} onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, status: value })); }}>
                  <option value="operational">Operational</option>
                  <option value="needs_maintenance">Needs Maintenance</option>
                  <option value="out_of_service">Out of Service</option>
                  <option value="retired">Retired</option>
                </select>
              </div>
              <div>
                <label htmlFor="assetsmanagetab-condition" className="muted" style={{ fontSize: '.78rem', display: 'block' }}>Condition</label>
                <select id="assetsmanagetab-condition" className="input" value={form.condition} onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, condition: value })); }}>
                  <option value="excellent">Excellent</option>
                  <option value="good">Good</option>
                  <option value="fair">Fair</option>
                  <option value="poor">Poor</option>
                  <option value="critical">Critical</option>
                </select>
              </div>
              <div>
                <label htmlFor="assetsmanagetab-pm-interval-days-0-none" className="muted" style={{ fontSize: '.78rem', display: 'block' }}>PM Interval (Days, 0 = none)</label>
                <input id="assetsmanagetab-pm-interval-days-0-none" className="input" type="number" min={0} max={3650} value={form.maintenance_interval_days} onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, maintenance_interval_days: value })); }} />
              </div>
              <div>
                <label htmlFor="assetsmanagetab-last-maintained" className="muted" style={{ fontSize: '.78rem', display: 'block' }}>Last Maintained</label>
                <input id="assetsmanagetab-last-maintained" className="input" type="date" value={form.last_maintained_at} onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, last_maintained_at: value })); }} />
              </div>
              <div>
                <label htmlFor="assetsmanagetab-installed-date" className="muted" style={{ fontSize: '.78rem', display: 'block' }}>Installed Date</label>
                <input id="assetsmanagetab-installed-date" className="input" type="date" value={form.installed_date} onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, installed_date: value })); }} />
              </div>
              <div>
                <label htmlFor="assetsmanagetab-manufacturer" className="muted" style={{ fontSize: '.78rem', display: 'block' }}>Manufacturer</label>
                <input id="assetsmanagetab-manufacturer" className="input" value={form.manufacturer} onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, manufacturer: value })); }} />
              </div>
              <div>
                <label htmlFor="assetsmanagetab-model-serial" className="muted" style={{ fontSize: '.78rem', display: 'block' }}>Model / Serial #</label>
                <input id="assetsmanagetab-model-serial" className="input" value={form.model_serial} onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, model_serial: value })); }} />
              </div>
            </div>
            <div>
              <label htmlFor="assetsmanagetab-notes" className="muted" style={{ fontSize: '.78rem', display: 'block' }}>Notes</label>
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

      <div className="card">
        <div className="between" style={{ flexWrap: 'wrap', gap: '.5rem', marginBottom: '.75rem' }}>
          <h2 style={{ margin: 0 }}>Asset Inventory ({assets.length})</h2>
          <div style={{ display: 'flex', gap: '.5rem', flexWrap: 'wrap', alignItems: 'center' }}>
            <select value={catFilter} onChange={(e) => setCatFilter(e.target.value)} aria-label="Filter assets by category" style={{ width: 'auto' }}>
              <option value="">All Categories</option>
              {ASSET_CATEGORIES.map((c) => <option key={c} value={c}>{c}</option>)}
            </select>
            <label style={{ display: 'inline-flex', alignItems: 'center', gap: '.35rem', fontSize: '.85rem' }}>
              <input type="checkbox" checked={dueOnly} onChange={(e) => setDueOnly(e.target.checked)} />
              PM Due Only
            </label>
          </div>
        </div>

        {loadError && <LoadError message={loadError} onRetry={loadAssets} />}
        {loading && !assets.length ? (
          <LoadingSkeleton variant="table" label="Loading assets…" />
        ) : assets.length === 0 ? !loadError && (
          <div className="empty-state">No municipal assets match the current filter.</div>
        ) : (
          <div role="region" aria-label="Asset Inventory" tabIndex={0} style={{ overflowX: 'auto' }}>
            <DataTable aria-label="Asset Inventory" className="table" style={{ width: '100%' }}>
              <thead>
                <tr>
                  <th scope="col">Tag &amp; Asset</th>
                  <th scope="col">Category &amp; Location</th>
                  <th scope="col">Status / Condition</th>
                  <th scope="col">Preventive Maintenance</th>
                  {workOrdersOn && <th scope="col">Work Orders</th>}
                  <th scope="col">Actions</th>
                </tr>
              </thead>
              <tbody>
                {assets.map((a) => (
                  <tr key={a.id}>
                    <td>
                      <strong style={{ fontFamily: 'monospace' }}>{a.asset_tag}</strong>
                      <div>{a.name}</div>
                    </td>
                    <td style={{ fontSize: '.84rem' }}>
                      <div>{a.category}</div>
                      {a.location && <div className="muted">{a.location}</div>}
                    </td>
                    <td style={{ fontSize: '.82rem', whiteSpace: 'nowrap' }}>
                      <StatusBadge status={a.status} />{' '}
                      <span className="badge">{a.condition}</span>
                    </td>
                    <td style={{ fontSize: '.82rem' }}>
                      {a.maintenance_interval_days > 0 ? (
                        <div>
                          Every {a.maintenance_interval_days}d
                          {a.next_maintenance_due && (
                            <div style={{ color: a.is_pm_due ? 'var(--cd-red-800)' : 'inherit', fontWeight: a.is_pm_due ? 700 : 400 }}>
                              Due: {a.next_maintenance_due}{a.is_pm_due ? ' (OVERDUE)' : ''}
                            </div>
                          )}
                        </div>
                      ) : (
                        <span className="muted">Ad-hoc</span>
                      )}
                    </td>
                    {workOrdersOn && (
                      <td style={{ fontSize: '.84rem', whiteSpace: 'nowrap' }}>
                        <strong>{a.open_work_orders}</strong> open / {a.total_work_orders} total
                      </td>
                    )}
                    <td style={{ whiteSpace: 'nowrap' }}>
                      <RowActions label={`More actions for asset ${a.asset_tag}`} focusGroup="asset-delete">
                        {workOrdersOn && (
                          <button type="button" className="btn sm primary" aria-label={`+ Work Order: ${a.asset_tag}`} data-focus-key={`asset-wo-${a.id}`} onClick={() => createWoForAsset(a)}>
                            + Work Order
                          </button>
                        )}
                        <button type="button" className="btn sm" aria-label={`Edit asset ${a.asset_tag}`} data-focus-key={`asset-edit-${a.id}`} onClick={() => startEdit(a)}>Edit</button>
                        <button type="button" className="btn sm danger" aria-label={`Delete asset ${a.asset_tag}`} data-focus-group="asset-delete" onClick={() => deleteAsset(a)}>Delete</button>
                      </RowActions>
                    </td>
                  </tr>
                ))}
              </tbody>
            </DataTable>
          </div>
        )}
      </div>
    </div>
  );
}
