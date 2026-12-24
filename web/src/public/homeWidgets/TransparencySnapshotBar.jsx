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

import React, { useEffect, useState } from 'react';
import { publicOptionalData } from '../../core/publicRequest.js';
import MissingPart from './MissingPart.jsx';

export default function TransparencySnapshotBar({ onSelectTab }) {
  const [metrics, setMetrics] = useState([]);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    publicOptionalData('/api/public/transparency', { metrics: [] })
      .then((d) => setMetrics(Array.isArray(d.metrics) ? d.metrics : []))
      .catch(() => setFailed(true));
  }, []);
  if (failed) return <MissingPart>City statistics could not be loaded.</MissingPart>;
  if (!metrics.length) return null;
  return (
    <div className="card u-mb-0">
      <div className="between card-band u-wrap-wrap u-gap-50">
        <div>
          <h2 className="u-m-0 u-fs-90 u-display-inline">City Transparency Snapshot</h2>
          <span className="muted u-fs-80 u-ml-50">Live public counts (YTD &amp; upcoming)</span>
        </div>
        <button type="button" className="btn sm" onClick={() => onSelectTab('transparency')}>
          Full Performance Dashboard <span aria-hidden="true">→</span>
        </button>
      </div>
      <div className="u-display-grid u-cols-repeat-auto-fit-minmax-min-100pct-150px-1fr u-gap-50">
        {metrics.map((m) => (
          <button
            key={m.label}
            type="button"
            onClick={() => onSelectTab(m.tab)}
            className="u-text-align-left u-p-p5rem-p75rem u-border-1px-solid-border-interactive u-bg-slate-50 u-cursor-pointer"
          >
            <div className="u-fs-125 u-fw-700 u-text-primary">{m.value}</div>
            <div className="muted u-fs-80">{m.label}</div>
          </button>
        ))}
      </div>
    </div>
  );
}
