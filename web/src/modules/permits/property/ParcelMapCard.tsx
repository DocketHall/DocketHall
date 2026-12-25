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
import { buildPins, buildProjection } from './mapData.js';
import GeoJsonMap from './GeoJsonMap.jsx';
import MapParcelList from './MapParcelList.jsx';
import MapToolbar from './MapToolbar.jsx';
import ParcelTileMap from './ParcelTileMap.jsx';
import type { MapParcel } from '../detailTypes.js';
import type { ParcelMap } from './useParcelMap.js';

export default function ParcelMapCard({ map, mapParcels, mapRegion, setMapRegion, openParcel, mapError, onRetry }: {
  map: ParcelMap; mapParcels: MapParcel[]; mapRegion: string; setMapRegion: (region: string) => void;
  openParcel: (parcelId: string, address: string) => void; mapError?: string; onRetry: () => void;
}) {
  const {
    mapView, setMapView, mapZoom, setMapZoom, setSelectedMapParcelId,
    geoCache, geojsonFeatures, setGeojsonFeatures, activeMapParcel, activeMapQuery,
  } = map;
  const proj = buildProjection(geojsonFeatures, mapParcels);

  const selectedMp = activeMapParcel;
  const mapQuery = activeMapQuery;
  const coords = (selectedMp && selectedMp.latitude != null && selectedMp.longitude != null)
    ? { lat: Number(selectedMp.latitude), lon: Number(selectedMp.longitude) }
    : geoCache[mapQuery];
  const mapPins = buildPins(mapParcels, mapRegion, geoCache);
  const centerCoords = coords || (mapPins[0] ? { lat: mapPins[0].lat, lon: mapPins[0].lon } : null);
  const googleOpenUrl = `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(mapQuery)}`;

  const selectMapParcel = (mp: MapParcel) => {
    setSelectedMapParcelId(mp.id);
    openParcel(mp.parcel_id || '', mp.address || '');
  };

  return (
    <div className="card">
      <MapToolbar
        mapView={mapView}
        setMapView={setMapView}
        mapRegion={mapRegion}
        setMapRegion={setMapRegion}
        googleOpenUrl={googleOpenUrl}
        setGeojsonFeatures={setGeojsonFeatures}
      />

      {mapError && (
        <div role="alert" className="error-msg">
          Mapped parcels could not be loaded, so the map may be incomplete: {mapError}{' '}
          <button type="button" className="btn sm" onClick={onRetry}>Try Again</button>
        </div>
      )}

      {mapView === 'map' ? (
        <div className="parcel-map-layout">
          {!centerCoords ? (
            <p className="muted">Enter your city, state and ZIP above, or add coordinates to a parcel, to show the map.</p>
          ) : (
            <ParcelTileMap
              centerLat={centerCoords.lat}
              centerLon={centerCoords.lon}
              zoom={mapZoom}
              onZoomChange={setMapZoom}
              pins={mapPins}
              selectedId={selectedMp?.id}
              onSelectPin={selectMapParcel}
            />
          )}
          <MapParcelList mapParcels={mapParcels} selectedMp={selectedMp} onSelect={selectMapParcel} />
        </div>
      ) : (
        <GeoJsonMap geojsonFeatures={geojsonFeatures} mapParcels={mapParcels} proj={proj} openParcel={openParcel} />
      )}
      <div className="muted small-text gap-above-sm">
        Showing: <strong>{mapQuery}</strong>. Click any parcel to focus the map and open its Property &amp; Parcel Profile. Pins: ✓ (green) = clear, P (blue) = active permits, ! (red) = open code enforcement.
        {mapView === 'map' && ' Addresses without saved coordinates are looked up with OpenStreetMap, an outside service, which receives the address.'}
      </div>
    </div>
  );
}
