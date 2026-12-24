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
import { handleTabListKeyDown } from '../../../core/a11y.js';
import { useToast } from '../../../core/toast.jsx';

export default function MapToolbar({ mapView, setMapView, mapRegion, setMapRegion, googleOpenUrl, setGeojsonFeatures }) {
  const showToast = useToast();
  return (
    <div className="between u-mb-65 u-wrap-wrap u-gap-50">
      <div className="u-display-flex u-items-center u-gap-50 u-wrap-wrap">
        <h2 className="u-m-0">Interactive Parcel &amp; GIS Map</h2>
        <div className="tabs u-m-0" role="tablist" aria-label="Property profile sections" onKeyDown={handleTabListKeyDown}>
          <button role="tab" aria-selected={mapView === 'map'} tabIndex={mapView === 'map' ? 0 : -1} type="button" className={`btn sm${mapView === 'map' ? ' active' : ''}`} onClick={() => setMapView('map')}>
            Interactive Map
          </button>
          <button role="tab" aria-selected={mapView === 'geojson'} tabIndex={mapView === 'geojson' ? 0 : -1} type="button" className={`btn sm${mapView === 'geojson' ? ' active' : ''}`} onClick={() => setMapView('geojson')}>
            GeoJSON / Offline
          </button>
        </div>
      </div>
      <div className="actions u-wrap-wrap">
        {mapView === 'map' && (
          <>
            <label className="labelled-field">
              <span>City, State, ZIP</span>
              <input
                type="text"
                aria-label="City, State, ZIP for map geocoding"
                placeholder="City, ST ZIP (e.g. Oakridge, MN 55110)"
                value={mapRegion}
                onChange={(e) => setMapRegion(e.target.value)}
                className="u-w-240px u-p-p28rem-p5rem u-fs-82"
              />
            </label>
            <a className="btn sm" href={googleOpenUrl} target="_blank" rel="noreferrer">
              Open in Google Maps &rarr;
            <span className="sr-only"> (opens in new tab)</span></a>
          </>
        )}
        {mapView === 'geojson' && (
          <label className="btn sm u-cursor-pointer">
            Load GeoJSON Layer (.geojson / .json)
            <input
              type="file"
              accept=".geojson,.json,application/geo+json,application/json"
              className="sr-only"
              onChange={async (e) => {
                const file = e.target.files?.[0];
                if (!file) return;
                try {
                  const parsed = JSON.parse(await file.text());
                  setGeojsonFeatures(Array.isArray(parsed.features) ? parsed.features : []);
                  showToast(`Loaded ${(parsed.features || []).length} GeoJSON parcel feature(s)`, 'ok');
                } catch {
                  showToast('Invalid GeoJSON file', 'error');
                }
              }}
            />
          </label>
        )}
      </div>
    </div>
  );
}
