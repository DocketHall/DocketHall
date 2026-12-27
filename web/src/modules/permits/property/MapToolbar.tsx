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
import type { GeoFeature } from './mapData.js';
import { UPLOAD_TYPES } from '../../../core/uploadTypes.js';

export default function MapToolbar({ mapView, setMapView, mapRegion, setMapRegion, googleOpenUrl, setGeojsonFeatures }: {
  mapView: string; setMapView: (view: string) => void; mapRegion: string; setMapRegion: (region: string) => void;
  googleOpenUrl: string; setGeojsonFeatures: (features: GeoFeature[]) => void;
}) {
  const showToast = useToast();
  return (
    <div className="between wraps-head">
      <div className="cluster-center">
        <h2 className="flush">Interactive Parcel &amp; GIS Map</h2>
        <div className="tabs flush" role="tablist" aria-label="Property profile sections" onKeyDown={handleTabListKeyDown}>
          <button role="tab" aria-selected={mapView === 'map'} tabIndex={mapView === 'map' ? 0 : -1} type="button" className={`btn sm${mapView === 'map' ? ' active' : ''}`} onClick={() => setMapView('map')}>
            Interactive Map
          </button>
          <button role="tab" aria-selected={mapView === 'geojson'} tabIndex={mapView === 'geojson' ? 0 : -1} type="button" className={`btn sm${mapView === 'geojson' ? ' active' : ''}`} onClick={() => setMapView('geojson')}>
            GeoJSON / Offline
          </button>
        </div>
      </div>
      <div className="actions">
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
                className="col-actions"
              />
            </label>
            <a className="btn sm" href={googleOpenUrl} target="_blank" rel="noreferrer">
              Open in Google Maps &rarr;
            <span className="sr-only"> (opens in new tab)</span></a>
          </>
        )}
        {mapView === 'geojson' && (
          <label className="btn sm">
            Load GeoJSON Layer (.geojson / .json)
            <input
              type="file"
              accept={UPLOAD_TYPES.map}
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
