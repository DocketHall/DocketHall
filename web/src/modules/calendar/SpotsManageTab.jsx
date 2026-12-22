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

import React, { useCallback, useEffect, useState } from 'react';
import LoadingSkeleton from '../../core/LoadingSkeleton.jsx';
import { api } from '../../core/api.js';
import SpotMapsPanel from './SpotMapsPanel.jsx';
import SpotOrdersPanel from './SpotOrdersPanel.jsx';
import SpotPeriodsPanel from './SpotPeriodsPanel.jsx';

const BASE = '/api/calendar/spots';
const VIEWS = [['orders', 'Reservations'], ['maps', 'Maps & Layout'], ['periods', 'Seasons & Sales']];

export default function SpotsManageTab() {
  const [view, setView] = useState('orders');
  const [maps, setMaps] = useState([]);
  const [periods, setPeriods] = useState([]);
  const [permitTypes, setPermitTypes] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const reload = useCallback(async () => {
    try {
      const [m, p, t] = await Promise.all([api(`${BASE}/maps`), api(`${BASE}/periods`), api(`${BASE}/permit-types`)]);
      setMaps(m);
      setPeriods(p);
      setPermitTypes(t);
      setError('');
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { reload(); }, [reload]);

  return (
    <div>
      <div className="row" role="group" aria-label="Spot reservation views" style={{ marginBottom: '1rem' }}>
        {VIEWS.map(([id, label]) => (
          <button key={id} type="button" className={`category-chip${view === id ? ' active' : ''}`} aria-pressed={view === id} onClick={() => setView(id)}>
            {label}
          </button>
        ))}
      </div>
      {error && <div role="alert" className="error-msg">{error} <button type="button" className="btn sm" onClick={reload}>Try Again</button></div>}
      {loading ? <LoadingSkeleton variant="table" />
        : view === 'maps' ? <SpotMapsPanel maps={maps} permitTypes={permitTypes} onChange={reload} />
          : view === 'periods' ? <SpotPeriodsPanel maps={maps} periods={periods} onChange={reload} />
            : <SpotOrdersPanel maps={maps} periods={periods} />}
    </div>
  );
}
