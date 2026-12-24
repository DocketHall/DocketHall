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
    <div className="card flush-bottom">
      <div className="between card-band wraps">
        <div>
          <h2 className="cod-snapshot-heading">City Transparency Snapshot</h2>
          <span className="muted small-text gap-left">Live public counts (YTD &amp; upcoming)</span>
        </div>
        <button type="button" className="btn sm" onClick={() => onSelectTab('transparency')}>
          Full Performance Dashboard <span aria-hidden="true">→</span>
        </button>
      </div>
      <div className="cod-stat-grid">
        {metrics.map((m) => (
          <button
            key={m.label}
            type="button"
            onClick={() => onSelectTab(m.tab)}
            className="cod-pick"
          >
            <div className="text-accent stat-value">{m.value}</div>
            <div className="muted small-text">{m.label}</div>
          </button>
        ))}
      </div>
    </div>
  );
}
