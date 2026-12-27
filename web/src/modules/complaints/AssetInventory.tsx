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
import Tag from '../../core/Tag.jsx';
import DataTable from '../../core/DataTable.jsx';
import LoadingSkeleton from '../../core/LoadingSkeleton.jsx';
import StatusBadge from '../../core/StatusBadge.jsx';
import LoadError from '../../core/LoadError.jsx';
import RowActions from '../../core/RowActions.jsx';
import { ASSET_CATEGORIES } from './assetCategories.js';
import type { Asset } from './types.js';
import { formatDateOnly } from '../../core/format.js';
import { inWords } from '../../core/words.js';

export default function AssetInventory({
  assets,
  catFilter,
  setCatFilter,
  dueOnly,
  setDueOnly,
  loadError,
  loadAssets,
  loading,
  workOrdersOn,
  createWoForAsset,
  startEdit,
  deleteAsset,
}: {
  assets: Asset[];
  catFilter: string;
  setCatFilter: (category: string) => void;
  dueOnly: boolean;
  setDueOnly: (dueOnly: boolean) => void;
  loadError: string;
  loadAssets: () => void;
  loading: boolean;
  workOrdersOn: boolean;
  createWoForAsset: (asset: Asset) => void;
  startEdit: (asset: Asset) => void;
  /** null for staff who may not delete. */
  deleteAsset: ((asset: Asset) => void) | null;
}) {
  return (
    <div className="card">
      <div className="between wraps-head">
        <h2 className="flush">Asset Inventory ({assets.length})</h2>
        <div className="cluster-center">
          <select value={catFilter} onChange={(e) => setCatFilter(e.target.value)} aria-label="Filter assets by category" className="fit-width">
            <option value="">All Categories</option>
            {ASSET_CATEGORIES.map((c) => <option key={c} value={c}>{c}</option>)}
          </select>
          <label className="icon-label small-text">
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
        <div role="region" aria-label="Asset Inventory" tabIndex={0} className="scroll-x">
          <DataTable aria-label="Asset Inventory" className="table">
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
                    <strong className="code-text">{a.asset_tag}</strong>
                    <div>{a.name}</div>
                  </td>
                  <td className="small-text">
                    <div>{a.category}</div>
                    {a.location && <div className="muted">{a.location}</div>}
                  </td>
                  <td className="small-text nowrap">
                    <StatusBadge kind="asset_status" status={a.status} />{' '}
                    <Tag>{inWords('asset_condition', a.condition)}</Tag>
                  </td>
                  <td className="small-text">
                    {a.maintenance_interval_days > 0 ? (
                      <div>
                        Every {a.maintenance_interval_days}d
                        {a.next_maintenance_due && (
                          <div style={{ color: a.is_pm_due ? 'var(--cd-red-800)' : 'inherit', fontWeight: a.is_pm_due ? 700 : 400 }}>
                            Due: {formatDateOnly(a.next_maintenance_due)}{a.is_pm_due ? ' (OVERDUE)' : ''}
                          </div>
                        )}
                      </div>
                    ) : (
                      <span className="muted">Ad-hoc</span>
                    )}
                  </td>
                  {workOrdersOn && (
                    <td className="small-text nowrap">
                      <strong>{a.open_work_orders}</strong> open / {a.total_work_orders} total
                    </td>
                  )}
                  <td className="nowrap">
                    <RowActions label={`More actions for asset ${a.asset_tag}`} focusGroup="asset-delete">
                      {workOrdersOn && a.status !== 'retired' && (
                        <button type="button" className="btn sm primary" aria-label={`+ Work Order: ${a.asset_tag}`} data-focus-key={`asset-wo-${a.id}`} onClick={() => createWoForAsset(a)}>
                          + Work Order
                        </button>
                      )}
                      <button type="button" className="btn sm" aria-label={`Edit asset ${a.asset_tag}`} data-focus-key={`asset-edit-${a.id}`} onClick={() => startEdit(a)}>Edit</button>
                      {deleteAsset && <button type="button" className="btn sm danger" aria-label={`Delete asset ${a.asset_tag}`} data-focus-group="asset-delete" onClick={() => deleteAsset(a)}>Delete</button>}
                    </RowActions>
                  </td>
                </tr>
              ))}
            </tbody>
          </DataTable>
        </div>
      )}
    </div>
  );
}
