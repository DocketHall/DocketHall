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

import React, { useCallback, useState } from 'react';
import { publicFetch } from '../../core/publicFetch.js';
import LoadError from '../../core/LoadError.jsx';
import { useLoad } from '../../core/useLoad.js';
import type { SelectTab } from '../types.js';
import type { TransparencyMetricOut, TransparencyOut } from '../../core/apiTypes/index.js';

/** One count from `/api/public/transparency`. */
type Metric = TransparencyMetricOut;

export default function TransparencySnapshotBar({ onSelectTab }: { onSelectTab: SelectTab }) {
  const [metrics, setMetrics] = useState<Metric[]>([]);
  const load = useCallback(async () => {
    const d = await publicFetch<TransparencyOut>('/api/public/transparency', { ifRefused: { metrics: [] } });
    setMetrics(Array.isArray(d.metrics) ? d.metrics : []);
  }, []);
  const { loadError, reload } = useLoad(load);
  if (loadError) return <LoadError what="City statistics" onRetry={reload} />;
  if (!metrics.length) return null;
  return (
    <div className="card flush-bottom">
      <div className="between card-band wraps">
        <div>
          <h2 className="card-title">City Transparency Snapshot</h2>
          <span className="muted small-text">Live public counts (YTD &amp; upcoming)</span>
        </div>
        <button type="button" className="btn sm" onClick={() => onSelectTab('transparency')}>
          Full Performance Dashboard <span aria-hidden="true">→</span>
        </button>
      </div>
      <div className="cluster">
        {metrics.map((m) => (
          <button
            key={m.label}
            type="button"
            onClick={() => onSelectTab(m.tab)}
            className="item surface field-sm"
          >
            <div className="text-accent stat-value">{m.value}</div>
            <div className="muted small-text">{m.label}</div>
          </button>
        ))}
      </div>
    </div>
  );
}
