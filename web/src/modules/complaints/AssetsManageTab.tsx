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
import { useEditAddress } from '../../core/useEditAddress.js';
import { useFeature } from '../../core/features.js';
import { api } from '../../core/api.js';
import { listOf, refresh } from '../../core/loaded.js';
import { useApi } from '../../core/useApi.js';
import { useToast } from '../../core/toast.jsx';
import BusyButton from '../../core/BusyButton.jsx';
import { useViewFocus } from '../../core/useViewFocus.js';
import { holdFocus } from '../../core/holdFocus.js';
import AssetSummary from './AssetSummary.jsx';
import AssetFormPanel from './AssetFormPanel.jsx';
import AssetInventory from './AssetInventory.jsx';
import type { Asset, Thrown } from './types.js';
import { counted } from '../../core/words.js';
import type { AssetPageOut, MaintenanceOrdersOut, StaffWorkOrderOut } from '../../core/apiTypes/index.js';

export default function AssetsManageTab({ canDelete }: { canDelete: boolean }) {
  const workOrdersOn = useFeature('complaints', 'work_orders');
  const showToast = useToast();
  const [catFilter, setCatFilter] = useState('');
  const [dueOnly, setDueOnly] = useState(false);

  const [editing, setEditing] = useState<Asset | null>(null);
  const [generatingPm, setGeneratingPm] = useState(false);
  const formHeadingRef = useViewFocus(editing?.id);

  const params = new URLSearchParams();
  if (catFilter) params.set('category', catFilter);
  if (dueOnly) params.set('due_only', 'true');
  const loaded = useApi<AssetPageOut>(`/api/complaints/assets?${params}`, { keep: true, fallback: 'Failed to load municipal assets' });
  const summary = loaded.data?.summary;
  const assets = listOf<Asset>(loaded.data?.items);

  useEditAddress('asset', { rows: assets, editingId: editing?.id, open: setEditing, close: () => setEditing(null) });

  async function deleteAsset(a: Asset) {
    const restore = holdFocus();
    try {
      await api(`/api/complaints/assets/${a.id}`, { method: 'DELETE' });
      showToast('Asset deleted', 'ok');
      await refresh('/api/complaints');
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
      await refresh('/api/complaints');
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
      await refresh('/api/complaints');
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

      <AssetFormPanel editing={editing} savedCount={assets.length} headingRef={formHeadingRef} onClose={() => setEditing(null)} />

      <AssetInventory
        assets={assets}
        catFilter={catFilter}
        setCatFilter={setCatFilter}
        dueOnly={dueOnly}
        setDueOnly={setDueOnly}
        loadError={loaded.error}
        onRetry={loaded.reload}
        loading={loaded.asking}
        workOrdersOn={workOrdersOn}
        createWoForAsset={createWoForAsset}
        startEdit={setEditing}
        deleteAsset={canDelete ? deleteAsset : null}
      />
    </div>
  );
}
