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
import LoadingSkeleton from '../../core/LoadingSkeleton.jsx';
import { api, hasPermission } from '../../core/api.js';
import SpotMapsPanel from './SpotMapsPanel.jsx';
import SpotOrdersPanel from './SpotOrdersPanel.jsx';
import SpotPeriodsPanel from './SpotPeriodsPanel.jsx';
import { useKeepFocus } from '../../core/useKeepFocus.js';
import { useLoad } from '../../core/useLoad.js';
import { usePageTitle } from '../../core/pageTitle.js';
import { useUrlTab } from '../../core/useUrlTab.js';

const BASE = '/api/calendar/spots';
const VIEWS = [['orders', 'Reservations'], ['maps', 'Maps & Layout'], ['periods', 'Seasons & Sales']];
const VIEW_IDS = VIEWS.map(([id]) => id);

export default function SpotsManagePage({ me = null, initialTab = '' }) {
  const [view, setView] = useUrlTab('spots', VIEW_IDS, 'orders', initialTab);
  usePageTitle(VIEWS.find(([id]) => id === view)?.[1]);
  const keepRef = useKeepFocus();
  const [maps, setMaps] = useState([]);
  const [periods, setPeriods] = useState([]);
  const [permitTypes, setPermitTypes] = useState([]);

  const fetchAll = useCallback(async () => {
    const [m, p, t] = await Promise.all([api(`${BASE}/maps`), api(`${BASE}/periods`), api(`${BASE}/permit-types`)]);
    setMaps(m);
    setPeriods(p);
    setPermitTypes(t);
  }, []);
  const { loading, loadError: error, reload } = useLoad(fetchAll, 'Spot sales could not be loaded.', { quiet: true });

  return (
    <section id="section-spots" ref={keepRef}>
      <h1>Pick-a-Spot</h1>
      <div className="row" role="group" aria-label="Spot reservation views" style={{ marginBottom: '1rem' }}>
        {VIEWS.map(([id, label]) => (
          <button key={id} type="button" className={`category-chip${view === id ? ' active' : ''}`} aria-pressed={view === id} onClick={() => setView(id)}>
            {label}
          </button>
        ))}
      </div>
      {error && <div role="alert" className="error-msg">{error} <button type="button" className="btn sm" onClick={reload}>Try Again</button></div>}
      {loading ? <LoadingSkeleton variant="table" />
        : view === 'maps' ? <SpotMapsPanel maps={maps} permitTypes={permitTypes} canChoosePermit={hasPermission(me, 'permits.manage')} onChange={reload} />
          : view === 'periods' ? <SpotPeriodsPanel maps={maps} periods={periods} onChange={reload} />
            : <SpotOrdersPanel maps={maps} periods={periods} />}
    </section>
  );
}
