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
import { api } from '../../core/api.js';
import { useToast } from '../../core/toast.jsx';
import { editedFields } from '../../core/recordForm.js';
import BusyButton from '../../core/BusyButton.jsx';
import { useViewFocus } from '../../core/useViewFocus.js';
import { holdFocus } from '../../core/holdFocus.js';
import AssetSummary from './AssetSummary.jsx';
import AssetFormPanel from './AssetFormPanel.jsx';
import AssetInventory from './AssetInventory.jsx';
import type { FormEvent } from 'react';
import type { Asset, AssetSummaryData, Thrown } from './types.js';
import { counted } from '../../core/words.js';
import type { AssetPageOut, MaintenanceOrdersOut, StaffWorkOrderOut } from '../../core/apiTypes/index.js';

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
  maintenance_interval_days: 0 as number | string, // the number input holds text while it is edited
  last_maintained_at: '',
  notes: '',
};

export type AssetForm = typeof EMPTY_ASSET;

// The entries are EMPTY_ASSET's own keys, which TypeScript cannot follow through fromEntries.
const assetToForm = (a: Asset) => (Object.fromEntries(
  Object.entries(EMPTY_ASSET).map(([key, empty]) => [key, a[key as keyof AssetForm] || empty]),
) as AssetForm);

export default function AssetsManageTab({ canDelete }: { canDelete: boolean }) {
  const workOrdersOn = useFeature('complaints', 'work_orders');
  const showToast = useToast();
  const [summary, setSummary] = useState<AssetSummaryData | null>(null);
  const [assets, setAssets] = useState<Asset[]>([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState('');
  const seqRef = useRef(0);
  const [catFilter, setCatFilter] = useState('');
  const [dueOnly, setDueOnly] = useState(false);

  const [editingId, setEditingId] = useState<number | null>(null);
  const [baseForm, setBaseForm] = useState(EMPTY_ASSET);
  const [form, setForm] = useState(EMPTY_ASSET);
  const [saving, setSaving] = useState(false);
  const [generatingPm, setGeneratingPm] = useState(false);
  const [saveErr, setSaveErr] = useState<unknown>(null);
  const formHeadingRef = useViewFocus(editingId);

  const loadAssets = useCallback(async () => {
    const seq = ++seqRef.current;
    setLoading(true);
    setLoadError('');
    try {
      const qs = new URLSearchParams();
      if (catFilter) qs.set('category', catFilter);
      if (dueOnly) qs.set('due_only', 'true');
      const res = await api<AssetPageOut>(`/api/complaints/assets?${qs.toString()}`);
      if (seq !== seqRef.current) return;
      setSummary(res.summary || null);
      setAssets(res.items || []);
    } catch (err) {
      if (seq === seqRef.current) setLoadError((err as Thrown).message || 'Failed to load municipal assets');
    } finally {
      if (seq === seqRef.current) setLoading(false);
    }
  }, [catFilter, dueOnly]);

  useEffect(() => {
    void loadAssets();
  }, [loadAssets]);

  async function saveAsset(e: FormEvent<HTMLFormElement>) {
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
          opened: baseForm,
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

  function startEdit(a: Asset) {
    setEditingId(a.id);
    setBaseForm(assetToForm(a));
    setForm(assetToForm(a));
  }

  useEditAddress('asset', {
    rows: assets, editingId, open: startEdit,
    close: () => { setEditingId(null); setForm(EMPTY_ASSET); setSaveErr(null); },
  });

  async function deleteAsset(a: Asset) {
    const restore = holdFocus();
    try {
      await api(`/api/complaints/assets/${a.id}`, { method: 'DELETE' });
      showToast('Asset deleted', 'ok');
      await loadAssets();
      restore();
    } catch (err) {
      showToast((err as Thrown).message, 'error');
    }
  }

  async function generateDuePm() {
    setGeneratingPm(true);
    try {
      const res = await api<MaintenanceOrdersOut>('/api/complaints/assets/generate-pm-orders', {
        method: 'POST',
        body: JSON.stringify({}),
      });
      showToast(`Generated ${counted(res.created_count || 0, 'preventive maintenance work order')}`, 'ok');
      await loadAssets();
    } catch (err) {
      showToast((err as Thrown).message || 'Failed to generate PM work orders', 'error');
    } finally {
      setGeneratingPm(false);
    }
  }

  async function createWoForAsset(a: Asset) {
    const restore = holdFocus();
    try {
      const wo = await api<StaffWorkOrderOut>('/api/complaints/work-orders', {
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
      showToast((err as Thrown).message || 'Failed to create work order', 'error');
    }
  }

  return (
    <div className="stack-lg">
      {summary && (
        <AssetSummary summary={summary} />
      )}

      {workOrdersOn && (
        <div className="actions">
          <BusyButton
            type="button"
            className="btn"
            busy={generatingPm || !summary?.pm_to_order}
            onClick={generateDuePm}
          >
            {generatingPm ? 'Generating…' : `Generate Due PM Work Orders (${summary?.pm_to_order ?? 0})`}
          </BusyButton>
        </div>
      )}

      <AssetFormPanel
        editingId={editingId}
        assets={assets}
        formHeadingRef={formHeadingRef}
        saveAsset={saveAsset}
        form={form}
        setForm={setForm}
        saveErr={saveErr}
        saving={saving}
        setEditingId={setEditingId}
        EMPTY_ASSET={EMPTY_ASSET}
        setSaveErr={setSaveErr}
      />

      <AssetInventory
        assets={assets}
        catFilter={catFilter}
        setCatFilter={setCatFilter}
        dueOnly={dueOnly}
        setDueOnly={setDueOnly}
        loadError={loadError}
        loadAssets={loadAssets}
        loading={loading}
        workOrdersOn={workOrdersOn}
        createWoForAsset={createWoForAsset}
        startEdit={startEdit}
        deleteAsset={canDelete ? deleteAsset : null}
      />
    </div>
  );
}
