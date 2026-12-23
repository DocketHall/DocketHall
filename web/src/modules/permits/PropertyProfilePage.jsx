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

import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { handleTabListKeyDown } from '../../core/a11y.js';
import DataTable from '../../core/DataTable.jsx';
import EmptyState from '../../core/EmptyState.jsx';
import StatusBadge, { formatStatusLabel } from '../../core/StatusBadge.jsx';
import { api, formatDate, formatDateOnly } from '../../core/api.js';
import { confirmAction } from '../../core/ConfirmDialog.jsx';
import { useToast } from '../../core/toast.jsx';
import Pagination, { usePagination } from '../../core/Pagination.jsx';
import ParcelAutocompleteInput from './ParcelAutocompleteInput.jsx';
import { changedRecordFields } from './useRecordForm.js';
import BusyButton from '../../core/BusyButton.jsx';
import { useKeepFocus } from '../records/shared/useKeepFocus.js';
import FormError from '../../core/FormError.jsx';
import { useViewFocus } from '../../core/useViewFocus.js';
import { usePageTitle } from '../../core/pageTitle.js';

const TILE_SIZE = 256;
const GEOCODE_DELAY_MS = 800;

/** `[minX, maxX, minY, maxY]` in one pass; spreading a large layer into Math.min overflows the stack. */
export function pointBounds(points) {
  const b = [Infinity, -Infinity, Infinity, -Infinity];
  for (const [x, y] of points) {
    if (x < b[0]) b[0] = x;
    if (x > b[1]) b[1] = x;
    if (y < b[2]) b[2] = y;
    if (y > b[3]) b[3] = y;
  }
  return points.length ? b : [0, 1, 0, 1];
}

function lonToWorldX(lon, zoom) {
  return ((lon + 180) / 360) * (2 ** zoom) * TILE_SIZE;
}

function latToWorldY(lat, zoom) {
  const clamped = Math.max(-85.0511, Math.min(85.0511, lat));
  const rad = (clamped * Math.PI) / 180;
  return ((1 - Math.log(Math.tan(rad) + 1 / Math.cos(rad)) / Math.PI) / 2) * (2 ** zoom) * TILE_SIZE;
}

/** Status as a glyph and words, so map pins do not rely on colour alone (WCAG 1.4.1). */
function parcelStatus(p) {
  if (p.open_code_cases > 0) return { glyph: '!', label: 'open code case' };
  if (p.active_permits > 0) return { glyph: 'P', label: 'active permit' };
  return { glyph: '✓', label: 'clear' };
}

function ParcelTileMap({ centerLat, centerLon, zoom, onZoomChange, pins, selectedId, onSelectPin }) {
  const width = 720;
  const height = 380;
  const cx = lonToWorldX(centerLon, zoom);
  const cy = latToWorldY(centerLat, zoom);
  const vx0 = cx - width / 2;
  const vy0 = cy - height / 2;
  const maxTile = 2 ** zoom;

  const minTx = Math.floor(vx0 / TILE_SIZE);
  const maxTx = Math.floor((vx0 + width) / TILE_SIZE);
  const minTy = Math.max(0, Math.floor(vy0 / TILE_SIZE));
  const maxTy = Math.min(maxTile - 1, Math.floor((vy0 + height) / TILE_SIZE));

  const tiles = [];
  for (let tx = minTx; tx <= maxTx; tx += 1) {
    const wrappedTx = ((tx % maxTile) + maxTile) % maxTile;
    for (let ty = minTy; ty <= maxTy; ty += 1) {
      tiles.push({
        key: `${zoom}-${tx}-${ty}`,
        left: tx * TILE_SIZE - vx0,
        top: ty * TILE_SIZE - vy0,
        src: `https://tile.openstreetmap.org/${zoom}/${wrappedTx}/${ty}.png`,
      });
    }
  }

  return (
    <div style={{ position: 'relative', width: '100%', height, overflow: 'hidden', borderRadius: 8, border: '1px solid #cbd5e1', background: '#e2e8f0' }}>
      <div style={{ position: 'relative', width, height, margin: '0 auto' }}>
        {tiles.map((t) => (
          <img
            key={t.key}
            src={t.src}
            alt=""
            draggable={false}
            style={{ position: 'absolute', left: t.left, top: t.top, width: TILE_SIZE, height: TILE_SIZE, userSelect: 'none', pointerEvents: 'none' }}
          />
        ))}
        {pins.map((p) => {
          const px = lonToWorldX(p.lon, zoom) - vx0;
          const py = latToWorldY(p.lat, zoom) - vy0;
          if (px < -30 || px > width + 30 || py < -30 || py > height + 30) return null;
          const isSel = selectedId === p.id;
          return (
            <button
              key={p.id}
              type="button"
              title={`${p.parcel_id} — ${p.address} (${parcelStatus(p).label})`}
              aria-pressed={isSel}
              onClick={() => onSelectPin(p)}
              style={{
                position: 'absolute',
                left: px,
                top: py,
                transform: 'translate(-50%, -50%)',
                width: isSel ? 28 : 24,
                height: isSel ? 28 : 24,
                borderRadius: '50%',
                background: p.color,
                border: isSel ? '3px solid #0f172a' : '2px solid #fff',
                boxShadow: '0 2px 6px rgba(15,23,42,.38)',
                cursor: 'pointer',
                padding: 0,
                zIndex: isSel ? 10 : 5,
                color: '#fff',
                fontSize: '.8rem',
                fontWeight: 700,
                lineHeight: 1,
              }}
              aria-label={`Select parcel ${p.parcel_id} ${p.address} (${parcelStatus(p).label})`}
            >
              <span aria-hidden="true">{parcelStatus(p).glyph}</span>
            </button>
          );
        })}
      </div>
      <div style={{ position: 'absolute', top: 10, right: 10, display: 'grid', gap: 4, zIndex: 20 }}>
        <button type="button" className="btn sm" style={{ background: '#fff', minWidth: 28, padding: '2px 8px' }} onClick={() => onZoomChange(Math.min(18, zoom + 1))} aria-label="Zoom in">+</button>
        <button type="button" className="btn sm" style={{ background: '#fff', minWidth: 28, padding: '2px 8px' }} onClick={() => onZoomChange(Math.max(11, zoom - 1))} aria-label="Zoom out">&minus;</button>
      </div>
      <div style={{ position: 'absolute', bottom: 4, right: 8, background: 'rgba(255,255,255,.85)', padding: '1px 6px', borderRadius: 4, fontSize: '.7rem', color: '#334155', zIndex: 20 }}>
        &copy; OpenStreetMap contributors
      </div>
    </div>
  );
}

export default function PropertyProfilePage({ onNavigate, initialParcel = '', initialAddress = '' }) {
  const keepRef = useKeepFocus();
  const [surveyError, setSurveyError] = useState(null);
  const [parcelError, setParcelError] = useState(null);
  const [parcels, setParcels] = useState([]);
  const [mapParcels, setMapParcels] = useState([]);
  const [parcelsError, setParcelsError] = useState('');
  const [profileQuery, setProfileQuery] = useState(null);
  const [showMap, setShowMap] = useState(false);
  const [mapView, setMapView] = useState('map');
  const [mapZoom, setMapZoom] = useState(15);
  const [selectedMapParcelId, setSelectedMapParcelId] = useState(null);
  const [geoCache, setGeoCache] = useState({});
  const [mapRegion, setMapRegion] = useState(() => {
    try { return localStorage.getItem('dockethall.mapRegion') || ''; } catch { return ''; }
  });
  const [geojsonFeatures, setGeojsonFeatures] = useState([]);
  const [parcelId, setParcelId] = useState(initialParcel);
  const [address, setAddress] = useState(initialAddress);
  const [profile, setProfile] = useState(null);
  const profileHeadingRef = useViewFocus(profile?.parcel?.parcel_id);
  const [showSurveyForm, setShowSurveyForm] = useState(false);
  const [surveyType, setSurveyType] = useState('boundary');
  const [surveyDate, setSurveyDate] = useState('');
  const [surveyorName, setSurveyorName] = useState('');
  const [surveyNotes, setSurveyNotes] = useState('');
  const [surveyFile, setSurveyFile] = useState(null);
  const [surveyBusy, setSurveyBusy] = useState(false);
  const [loading, setLoading] = useState(false);
  const [editingParcel, setEditingParcel] = useState(null);
  const parcelHeadingRef = useViewFocus(editingParcel ? editingParcel.original?.parcel_id || 'new' : null);
  const [savingParcel, setSavingParcel] = useState(false);
  const [showSavedList, setShowSavedList] = useState(false);
  const [parcelFilter, setParcelFilter] = useState('');
  const allParcels = useMemo(() => (mapParcels.length > 0 ? mapParcels : parcels), [mapParcels, parcels]);
  const parcelQueryNorm = (parcelFilter || parcelId || address).trim().toLowerCase();
  const filteredParcels = useMemo(() => (
    parcelQueryNorm
      ? allParcels.filter((pr) => (
        (pr.parcel_id || '').toLowerCase().includes(parcelQueryNorm)
        || (pr.address || '').toLowerCase().includes(parcelQueryNorm)
        || (pr.owner_name || '').toLowerCase().includes(parcelQueryNorm)
      ))
      : allParcels
  ), [allParcels, parcelQueryNorm]);
  const parcelPg = usePagination(filteredParcels, 25);
  const showToast = useToast();

  async function saveParcel(e) {
    e.preventDefault();
    setParcelError(null);
    if (!editingParcel) return;
    const pid = (editingParcel.parcel_id || '').trim();
    if (!pid) {
      setParcelError({ message: 'Parcel ID is required', detail: [{ loc: ['parcel_id'], msg: 'Parcel ID is required' }] });
      return;
    }
    const { original, ...values } = editingParcel;
    // Saving under another ID creates or updates that parcel; it does not rename this one.
    if (original && pid !== original.parcel_id && !(await confirmAction({
      message: `Save these details as parcel ${pid}? Parcel ${original.parcel_id} stays unchanged.`,
      confirmLabel: 'Save Parcel',
    }))) return;
    setSavingParcel(true);
    try {
      const saved = await api('/api/permits/parcels', {
        method: 'POST',
        body: JSON.stringify({ ...changedRecordFields(values, original && pid === original.parcel_id ? original : {}), parcel_id: pid }),
      });
      showToast(`Saved parcel ${saved.parcel_id}`, 'ok');
      setEditingParcel(null);
      setParcelId(saved.parcel_id || '');
      setAddress(saved.address || '');
      loadParcels();
      loadProfile(saved.parcel_id || '', saved.address || '');
    } catch (err) {
      setParcelError(err);
    } finally {
      setSavingParcel(false);
    }
  }

  const loadParcels = useCallback(() => {
    api('/api/permits/parcels')
      .then((rows) => {
        setParcels(Array.isArray(rows) ? rows : []);
        setParcelsError('');
      })
      .catch((err) => setParcelsError(err.message || 'Saved parcels could not be loaded.'));
    api('/api/permits/parcels/map')
      .then((rows) => setMapParcels(Array.isArray(rows) ? rows : []))
      .catch(() => {});
  }, []);

  useEffect(() => {
    loadParcels();
    api('/api/branding')
      .then((b) => {
        setMapRegion((prev) => {
          if (prev) return prev;
          const t = (b?.city_title || '').trim();
          return t;
        });
      })
      .catch(() => {});
  }, [loadParcels]);

  useEffect(() => {
    const onAiAction = () => loadParcels();
    window.addEventListener('dockethall:ai-action', onAiAction);
    return () => window.removeEventListener('dockethall:ai-action', onAiAction);
  }, [loadParcels]);

  useEffect(() => {
    try {
      if (mapRegion) localStorage.setItem('dockethall.mapRegion', mapRegion);
    } catch { /* ignore */ }
  }, [mapRegion]);

  const activeMapParcel = mapParcels.find((m) => m.id === selectedMapParcelId)
    || mapParcels.find((m) => (parcelId && m.parcel_id === parcelId) || (address && m.address === address))
    || mapParcels[0]
    || null;

  const activeMapQuery = (() => {
    if (activeMapParcel && activeMapParcel.latitude != null && activeMapParcel.longitude != null) {
      return `${activeMapParcel.latitude},${activeMapParcel.longitude}`;
    }
    const rawAddr = (activeMapParcel?.address || address || '').trim();
    const reg = mapRegion.trim();
    if (!rawAddr) return reg;
    if (/\b\d{5}\b/.test(rawAddr) || /,\s*[A-Z]{2}\b/.test(rawAddr) || !reg) {
      return rawAddr;
    }
    return `${rawAddr}, ${reg}`;
  })();

  useEffect(() => {
    if (!showMap || mapView !== 'map') return undefined;
    if (activeMapParcel && activeMapParcel.latitude != null && activeMapParcel.longitude != null) {
      return undefined;
    }
    if (!activeMapQuery || geoCache[activeMapQuery] !== undefined) return undefined;
    const ctrl = new AbortController();
    // Wait until typing stops: every lookup goes to an outside service.
    const timer = setTimeout(() => {
      fetch(`https://nominatim.openstreetmap.org/search?format=json&limit=1&q=${encodeURIComponent(activeMapQuery)}`, {
        signal: ctrl.signal,
      })
        .then((r) => (r.ok ? r.json() : []))
        .then((rows) => {
          const first = Array.isArray(rows) && rows[0];
          setGeoCache((prev) => ({
            ...prev,
            [activeMapQuery]: first ? { lat: Number(first.lat), lon: Number(first.lon) } : null,
          }));
        })
        .catch(() => {});
    }, GEOCODE_DELAY_MS);
    return () => {
      clearTimeout(timer);
      ctrl.abort();
    };
  }, [showMap, mapView, activeMapParcel, activeMapQuery, geoCache]);

  const loadProfile = useCallback((pid, addr) => {
    if (pid.trim() || addr.trim()) setProfileQuery({ pid: pid.trim(), addr: addr.trim() });
  }, []);

  useEffect(() => {
    if (!profileQuery) return undefined;
    let active = true;
    setLoading(true);
    const params = new URLSearchParams();
    if (profileQuery.pid) params.set('parcel_id', profileQuery.pid);
    if (profileQuery.addr) params.set('address', profileQuery.addr);
    api(`/api/permits/parcels/profile?${params.toString()}`)
      .then((res) => { if (active) setProfile(res); })
      .catch((err) => { if (active) showToast(err.message, 'error'); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [profileQuery, showToast]);

  useEffect(() => {
    if (initialParcel || initialAddress) {
      setParcelId(initialParcel);
      setAddress(initialAddress);
      loadProfile(initialParcel, initialAddress);
    }
  }, [initialParcel, initialAddress, loadProfile]);

  usePageTitle(profile?.parcel ? profile.parcel.address || `Parcel ${profile.parcel.parcel_id}` : null);

  return (
    <section ref={keepRef} id="section-properties">
        <div className="between" style={{ marginBottom: '1rem', flexWrap: 'wrap', gap: '.5rem' }}>
          <div>
            <h1 style={{ margin: 0 }}>Property &amp; Parcel Profile</h1>
            <p className="muted" style={{ margin: '.2rem 0 0' }}>
              Unified property history linking Permits, Field Inspections, Recurring Compliance Programs, and Code Enforcement cases.
            </p>
          </div>
          <button type="button" className="btn sm" aria-expanded={showMap} onClick={() => setShowMap((v) => !v)}>
            {showMap ? 'Hide Parcel & GIS Map' : 'Interactive Parcel / GIS Map'}
          </button>
        </div>

        {showMap && (() => {
          const allPts = [];
          for (const f of geojsonFeatures) {
            const rings = f.geometry?.type === 'Polygon' ? f.geometry.coordinates : (f.geometry?.type === 'MultiPolygon' ? f.geometry.coordinates.flat() : []);
            for (const ring of rings) {
              for (const pt of ring) {
                if (Array.isArray(pt) && pt.length >= 2) allPts.push([Number(pt[0]), Number(pt[1])]);
              }
            }
          }
          for (const mp of mapParcels) {
            if (mp.longitude != null && mp.latitude != null) allPts.push([Number(mp.longitude), Number(mp.latitude)]);
          }
          const [minX, maxX, minY, maxY] = pointBounds(allPts);
          const spanX = Math.max(0.0001, maxX - minX);
          const spanY = Math.max(0.0001, maxY - minY);
          const proj = (lon, lat) => [30 + ((lon - minX) / spanX) * 540, 270 - ((lat - minY) / spanY) * 240];

          const selectedMp = activeMapParcel;
          const mapQuery = activeMapQuery;
          const coords = (selectedMp && selectedMp.latitude != null && selectedMp.longitude != null)
            ? { lat: Number(selectedMp.latitude), lon: Number(selectedMp.longitude) }
            : geoCache[mapQuery];
          const mapPins = mapParcels
            .map((mp) => {
              const q = (mp.latitude != null && mp.longitude != null)
                ? null
                : (/\b\d{5}\b/.test(mp.address || '') || /,\s*[A-Z]{2}\b/.test(mp.address || '') || !mapRegion.trim()
                    ? (mp.address || '').trim()
                    : `${(mp.address || '').trim()}, ${mapRegion.trim()}`);
              const c = (mp.latitude != null && mp.longitude != null)
                ? { lat: Number(mp.latitude), lon: Number(mp.longitude) }
                : (q ? geoCache[q] : null);
              if (!c) return null;
              return {
                ...mp,
                lat: c.lat,
                lon: c.lon,
                color: mp.open_code_cases > 0 ? '#dc2626' : (mp.active_permits > 0 ? '#2563eb' : '#15803d'),
              };
            })
            .filter(Boolean);
          const centerCoords = coords || (mapPins[0] ? { lat: mapPins[0].lat, lon: mapPins[0].lon } : null);
          const googleOpenUrl = `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(mapQuery)}`;

          return (
            <div className="card" style={{ overflow: 'visible' }}>
              <div className="between" style={{ marginBottom: '.65rem', flexWrap: 'wrap', gap: '.5rem' }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: '.5rem', flexWrap: 'wrap' }}>
                  <h2 style={{ margin: 0 }}>Interactive Parcel &amp; GIS Map</h2>
                  <div className="tabs" style={{ margin: 0 }} role="tablist" aria-label="Property profile sections" onKeyDown={handleTabListKeyDown}>
                    <button role="tab" aria-selected={mapView === 'map'} tabIndex={mapView === 'map' ? 0 : -1} type="button" className={`btn sm${mapView === 'map' ? ' active' : ''}`} onClick={() => setMapView('map')}>
                      Interactive Map
                    </button>
                    <button role="tab" aria-selected={mapView === 'geojson'} tabIndex={mapView === 'geojson' ? 0 : -1} type="button" className={`btn sm${mapView === 'geojson' ? ' active' : ''}`} onClick={() => setMapView('geojson')}>
                      GeoJSON / Offline
                    </button>
                  </div>
                </div>
                <div className="actions" style={{ flexWrap: 'wrap' }}>
                  {mapView === 'map' && (
                    <>
                      <input
                        type="text"
                        aria-label="City, State, ZIP for map geocoding"
                        placeholder="City, ST ZIP (e.g. Oakridge, MN 55110)"
                        value={mapRegion}
                        onChange={(e) => setMapRegion(e.target.value)}
                        style={{ width: '240px', padding: '.28rem .5rem', fontSize: '.82rem' }}
                      />
                      <a className="btn sm" href={googleOpenUrl} target="_blank" rel="noreferrer">
                        Open in Google Maps &rarr;
                      <span className="sr-only"> (opens in new tab)</span></a>
                    </>
                  )}
                  {mapView === 'geojson' && (
                    <label className="btn sm" style={{ cursor: 'pointer' }}>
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
                    onSelectPin={(mp) => {
                      setSelectedMapParcelId(mp.id);
                      setParcelId(mp.parcel_id || '');
                      setAddress(mp.address || '');
                      loadProfile(mp.parcel_id || '', mp.address || '');
                    }}
                  />
                  )}
                  <div style={{ border: '1px solid #e2e8f0', borderRadius: 8, maxHeight: 380, overflowY: 'auto', padding: '.4rem', display: 'grid', gap: '.35rem', background: '#f8fafc' }}>
                    <div style={{ fontSize: '.78rem', fontWeight: 700, color: '#475569', padding: '.15rem .35rem' }}>
                      Registered Parcels ({mapParcels.length})
                    </div>
                    {!mapParcels.length ? (
                      <div className="muted" style={{ fontSize: '.84rem', padding: '.35rem' }}>
                        No registered parcels yet. Add a parcel below or search any address above.
                      </div>
                    ) : mapParcels.map((mp) => {
                      const isSel = selectedMp && selectedMp.id === mp.id;
                      const dotColor = mp.open_code_cases > 0 ? '#dc2626' : (mp.active_permits > 0 ? '#2563eb' : '#15803d');
                      return (
                        <button
                          key={mp.id}
                          type="button"
                          aria-pressed={Boolean(isSel)}
                          onClick={() => {
                            setSelectedMapParcelId(mp.id);
                            setParcelId(mp.parcel_id || '');
                            setAddress(mp.address || '');
                            loadProfile(mp.parcel_id || '', mp.address || '');
                          }}
                          style={{
                            textAlign: 'left',
                            padding: '.45rem .55rem',
                            borderRadius: 6,
                            border: isSel ? '1px solid #2563eb' : '1px solid #e2e8f0',
                            background: isSel ? '#eff6ff' : '#fff',
                            cursor: 'pointer',
                            display: 'grid',
                            gap: '.15rem',
                          }}
                        >
                          <div style={{ display: 'flex', alignItems: 'center', gap: '.4rem', fontWeight: 600, fontSize: '.86rem', color: '#0f172a' }}>
                            <span aria-hidden="true" style={{ width: 16, height: 16, borderRadius: '50%', background: dotColor, color: '#fff', fontSize: '.7rem', fontWeight: 700, display: 'inline-flex', alignItems: 'center', justifyContent: 'center', flexShrink: 0 }}>{parcelStatus(mp).glyph}</span>
                            <span className="sr-only">{parcelStatus(mp).label}: </span>
                            <span>{mp.address || mp.parcel_id}</span>
                          </div>
                          <div className="muted" style={{ fontSize: '.76rem' }}>
                            {mp.parcel_id}
                            {mp.zoning_district ? ` · ${mp.zoning_district}` : ''}
                            {mp.owner_name ? ` · ${mp.owner_name}` : ''}
                          </div>
                          {(mp.active_permits > 0 || mp.open_code_cases > 0) && (
                            <div style={{ fontSize: '.74rem', color: '#334155' }}>
                              {mp.active_permits > 0 ? `${mp.active_permits} active permit(s)` : ''}
                              {mp.active_permits > 0 && mp.open_code_cases > 0 ? ' · ' : ''}
                              {mp.open_code_cases > 0 ? `${mp.open_code_cases} open code case(s)` : ''}
                            </div>
                          )}
                        </button>
                      );
                    })}
                  </div>
                </div>
              ) : (
                <>
                <p id="parcel-map-summary" className="sr-only">
                  GeoJSON parcel map displaying {geojsonFeatures.length} parcel feature{geojsonFeatures.length === 1 ? '' : 's'}.
                </p>
                <svg role="group" aria-label="GeoJSON parcel map" aria-describedby="parcel-map-summary" viewBox="0 0 600 300" style={{ width: '100%', maxHeight: 320, background: '#f8fafc', border: '1px solid #64748b', borderRadius: 8 }}>
                  <title>GeoJSON parcel map ({geojsonFeatures.length} parcel{geojsonFeatures.length === 1 ? '' : 's'})</title>
                  {geojsonFeatures.map((f, idx) => {
                    const rings = f.geometry?.type === 'Polygon' ? f.geometry.coordinates : (f.geometry?.type === 'MultiPolygon' ? f.geometry.coordinates.flat() : []);
                    const props = f.properties || {};
                    const fPid = props.parcel_id || props.PARCEL_ID || props.PIN || '';
                    const fAddr = props.address || props.ADDRESS || props.SITE_ADDR || '';
                    const selectFeature = () => {
                      if (fPid || fAddr) {
                        setParcelId(String(fPid));
                        setAddress(String(fAddr));
                        loadProfile(String(fPid), String(fAddr));
                      }
                    };
                    return rings.map((ring, rIdx) => {
                      const pts = ring.map((c) => proj(Number(c[0]), Number(c[1])).join(',')).join(' ');
                      return (
                        <polygon
                          key={`${idx}-${rIdx}`}
                          role="button"
                          tabIndex={0}
                          aria-label={`Select parcel ${fPid || fAddr || `#${idx + 1}`}`}
                          points={pts}
                          fill="#dbeafe"
                          stroke="#1d4ed8"
                          strokeWidth="1.2"
                          style={{ cursor: 'pointer' }}
                          onClick={selectFeature}
                          onKeyDown={(e) => {
                            if (e.key === 'Enter' || e.key === ' ') {
                              e.preventDefault();
                              selectFeature();
                            }
                          }}
                        >
                          <title>{fPid || fAddr || `Parcel #${idx + 1}`}</title>
                        </polygon>
                      );
                    });
                  })}
                  {mapParcels.map((mp, idx) => {
                    const [cx, cy] = (mp.longitude != null && mp.latitude != null)
                      ? proj(Number(mp.longitude), Number(mp.latitude))
                      : [55 + (idx % 8) * 68, 48 + Math.floor(idx / 8) * 58];
                    const fill = mp.open_code_cases > 0 ? '#dc2626' : (mp.active_permits > 0 ? '#1d4ed8' : '#15803d');
                    const selectParcel = () => {
                      setParcelId(mp.parcel_id || '');
                      setAddress(mp.address || '');
                      loadProfile(mp.parcel_id || '', mp.address || '');
                    };
                    return (
                      <g
                        key={mp.id}
                        role="button"
                        tabIndex={0}
                        aria-label={`Open parcel ${mp.parcel_id || ''} ${mp.address || ''} (${parcelStatus(mp).label})`}
                        style={{ cursor: 'pointer' }}
                        onClick={selectParcel}
                        onKeyDown={(e) => {
                          if (e.key === 'Enter' || e.key === ' ') {
                            e.preventDefault();
                            selectParcel();
                          }
                        }}
                      >
                        <circle aria-hidden="true" cx={cx} cy={cy} r="9" fill={fill} stroke="#fff" strokeWidth="2" />
                        <text aria-hidden="true" x={cx} y={cy + 4} textAnchor="middle" fontSize="11" fontWeight="700" fill="#fff">
                          {parcelStatus(mp).glyph}
                        </text>
                        <text aria-hidden="true" x={cx} y={cy + 20} textAnchor="middle" fontSize="9" fill="#334155">
                          {mp.parcel_id}
                        </text>
                        <title>{`${mp.parcel_id} — ${mp.address} (Permits: ${mp.active_permits}, Code: ${mp.open_code_cases})`}</title>
                      </g>
                    );
                  })}
                </svg>
                </>
              )}
              <div className="muted" style={{ fontSize: '.8rem', marginTop: '.4rem' }}>
                Showing: <strong>{mapQuery}</strong>. Click any parcel to focus the map and open its Property &amp; Parcel Profile. Pins: ✓ (green) = clear, P (blue) = active permits, ! (red) = open code enforcement.
                {mapView === 'map' && ' Addresses without saved coordinates are looked up with OpenStreetMap, an outside service, which receives the address.'}
              </div>
            </div>
          );
        })()}

      <div className="card" style={{ overflow: 'visible' }}>
        <form
          className="row"
          style={{ alignItems: 'flex-end' }}
          onSubmit={(e) => {
            e.preventDefault();
            loadProfile(parcelId, address);
          }}
        >
          <div className="field" style={{ flex: 1, minWidth: 160 }}>
            <label htmlFor="prop-pid">Parcel ID</label>
            <ParcelAutocompleteInput
              id="prop-pid"
              placeholder="e.g. 12-030-21-01"
              value={parcelId}
              onChange={setParcelId}
              parcels={mapParcels.length > 0 ? mapParcels : parcels}
              listboxLabel="Matching parcels by ID"
              onSelect={(pr) => {
                setParcelId(pr.parcel_id || '');
                setAddress(pr.address || '');
                loadProfile(pr.parcel_id || '', pr.address || '');
              }}
            />
          </div>
          <div className="field" style={{ flex: 2, minWidth: 220 }}>
            <label htmlFor="prop-addr">Street Address</label>
            <ParcelAutocompleteInput
              id="prop-addr"
              placeholder="e.g. 312 Cedar Lane"
              value={address}
              onChange={setAddress}
              parcels={mapParcels.length > 0 ? mapParcels : parcels}
              listboxLabel="Matching properties"
              onSelect={(pr) => {
                setParcelId(pr.parcel_id || '');
                setAddress(pr.address || '');
                loadProfile(pr.parcel_id || '', pr.address || '');
              }}
            />
          </div>
          <BusyButton type="submit" className="btn primary" busy={loading || (!parcelId.trim() && !address.trim())}>
            {loading ? 'Loading…' : 'Open Property Profile'}
          </BusyButton>
          <button
            type="button"
            className="btn"
            onClick={() => setEditingParcel({
              parcel_id: parcelId.trim(),
              address: address.trim(),
              owner_name: '',
              lot: '',
              block: '',
              section: '',
              zoning_district: '',
              building_name: '',
              suite_name: '',
              notes: '',
            })}
          >
            + Add Property
          </button>
        </form>

        {parcelsError && (
          <div className="error-msg" role="alert" style={{ marginTop: '.75rem' }}>
            {parcelsError} <button type="button" className="btn sm" onClick={loadParcels}>Try Again</button>
          </div>
        )}

        {allParcels.length > 0 && (() => {
          const q = parcelQueryNorm;
          const filtered = filteredParcels;
          const showTable = showSavedList || Boolean(parcelFilter.trim());
          return (
            <div style={{ marginTop: '.75rem', borderTop: '1px solid #e2e8f0', paddingTop: '.65rem' }}>
              <div className="between" style={{ gap: '.5rem', flexWrap: 'wrap' }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: '.5rem', flexWrap: 'wrap' }}>
                  <button
                    type="button"
                    className="btn sm"
                    aria-expanded={showTable}
                    onClick={() => { setShowSavedList(!showTable); if (showTable) setParcelFilter(''); }}
                  >
                    <span aria-hidden="true">{showTable ? '▾' : '▸'}</span>{' '}
                    {showTable ? 'Hide Saved Parcels' : `Browse Saved Parcels (${allParcels.length})`}
                  </button>
                  <input
                    aria-label="Filter saved parcels"
                    placeholder="Quick filter by address, PIN, or owner…"
                    value={parcelFilter}
                    onChange={(e) => setParcelFilter(e.target.value)}
                    style={{ fontSize: '.82rem', padding: '.28rem .55rem', minWidth: 'min(285px, 100%)', width: 'min(285px, 100%)' }}
                  />
                </div>
                {showTable && (
                  <span className="muted" style={{ fontSize: '.8rem' }}>
                    {filtered.length} matching
                  </span>
                )}
              </div>
              {showTable && (
                <>
                  <div style={{ marginTop: '.55rem', maxHeight: 280, overflow: 'auto', border: '1px solid #e2e8f0', borderRadius: 6 }}>
                    {filtered.length === 0 ? (
                      <div className="muted" style={{ padding: '.6rem .75rem', fontSize: '.85rem' }}>
                        No saved parcels match &ldquo;{q}&rdquo;.
                      </div>
                    ) : (
                      <div role="region" tabIndex={0} aria-label="Saved parcels" style={{ overflowX: 'auto' }}>
                      <DataTable aria-label="Saved parcels" style={{ margin: 0 }}>
                        <thead>
                          <tr><th scope="col">Address</th><th scope="col">Parcel ID</th><th scope="col">Owner</th></tr>
                        </thead>
                        <tbody>
                          {parcelPg.pageItems.map((pr) => (
                            <tr
                              key={pr.id}
                              onClick={() => {
                                setParcelId(pr.parcel_id || '');
                                setAddress(pr.address || '');
                                loadProfile(pr.parcel_id || '', pr.address || '');
                              }}
                              style={{ cursor: 'pointer' }}
                            >
                              <td><button type="button" className="link-btn" onClick={(e) => { e.stopPropagation(); setParcelId(pr.parcel_id || ''); setAddress(pr.address || ''); loadProfile(pr.parcel_id || '', pr.address || ''); }}><strong>{pr.address || pr.parcel_id || 'View property'}</strong></button></td>
                              <td><code>{pr.parcel_id}</code></td>
                              <td className="muted">{pr.owner_name || '—'}</td>
                            </tr>
                          ))}
                        </tbody>
                      </DataTable>
                      </div>
                    )}
                  </div>
                  <Pagination
                    page={parcelPg.page}
                    totalPages={parcelPg.totalPages}
                    totalItems={parcelPg.totalItems}
                    pageSize={parcelPg.pageSize}
                    onPageChange={parcelPg.setPage}
                    onPageSizeChange={parcelPg.setPageSize}
                  />
                </>
              )}
            </div>
          );
        })()}
      </div>

      {editingParcel && (
        <form className="card" onSubmit={saveParcel}>
          <FormError error={parcelError} fields={{ parcel_id: 'propertyprofilepage-parcel-id', address: 'propertyprofilepage-street-address', owner_name: 'propertyprofilepage-owner-name', zoning_district: 'propertyprofilepage-zoning-district', lot: 'propertyprofilepage-lot', block: 'propertyprofilepage-block', section: 'propertyprofilepage-section', notes: 'propertyprofilepage-notes' }} />
          <div className="between" style={{ marginBottom: '.65rem' }}>
            <h2 ref={parcelHeadingRef} tabIndex={-1} style={{ margin: 0 }}>{editingParcel.original ? 'Edit Property / Parcel' : 'Register Property / Parcel'}</h2>
            <button type="button" className="btn sm" onClick={() => setEditingParcel(null)}>Cancel</button>
          </div>
          <div className="row" style={{ marginBottom: '.55rem' }}>
            <div className="field" style={{ flex: 1, minWidth: 160 }}>
              <label htmlFor="propertyprofilepage-parcel-id">Parcel ID (required)</label>
              <input id="propertyprofilepage-parcel-id"
                required
                value={editingParcel.parcel_id}
                onChange={(e) => { const { value } = e.target; setEditingParcel((p) => ({ ...p, parcel_id: value })); }}
                placeholder="e.g. 1903021330001"
              />
            </div>
            <div className="field" style={{ flex: 2, minWidth: 220 }}>
              <label htmlFor="propertyprofilepage-street-address">Street Address</label>
              <input id="propertyprofilepage-street-address"
                value={editingParcel.address}
                onChange={(e) => { const { value } = e.target; setEditingParcel((p) => ({ ...p, address: value })); }}
                placeholder="e.g. 127 WILDWOOD AVE"
              />
            </div>
            <div className="field" style={{ flex: 1, minWidth: 180 }}>
              <label htmlFor="propertyprofilepage-owner-name">Owner Name</label>
              <input id="propertyprofilepage-owner-name"
                value={editingParcel.owner_name}
                onChange={(e) => { const { value } = e.target; setEditingParcel((p) => ({ ...p, owner_name: value })); }}
              />
            </div>
          </div>
          <div className="row" style={{ marginBottom: '.55rem' }}>
            <div className="field" style={{ flex: 1, minWidth: 110 }}>
              <label htmlFor="propertyprofilepage-zoning-district">Zoning District</label>
              <input id="propertyprofilepage-zoning-district"
                value={editingParcel.zoning_district}
                onChange={(e) => { const { value } = e.target; setEditingParcel((p) => ({ ...p, zoning_district: value })); }}
                placeholder="e.g. R-1"
              />
            </div>
            <div className="field" style={{ flex: 1, minWidth: 90 }}>
              <label htmlFor="propertyprofilepage-lot">Lot</label>
              <input id="propertyprofilepage-lot" value={editingParcel.lot} onChange={(e) => { const { value } = e.target; setEditingParcel((p) => ({ ...p, lot: value })); }} />
            </div>
            <div className="field" style={{ flex: 1, minWidth: 90 }}>
              <label htmlFor="propertyprofilepage-block">Block</label>
              <input id="propertyprofilepage-block" value={editingParcel.block} onChange={(e) => { const { value } = e.target; setEditingParcel((p) => ({ ...p, block: value })); }} />
            </div>
            <div className="field" style={{ flex: 1, minWidth: 90 }}>
              <label htmlFor="propertyprofilepage-section">Section</label>
              <input id="propertyprofilepage-section" value={editingParcel.section} onChange={(e) => { const { value } = e.target; setEditingParcel((p) => ({ ...p, section: value })); }} />
            </div>
          </div>
          <div className="field" style={{ marginBottom: '.65rem' }}>
            <label htmlFor="propertyprofilepage-notes">Notes</label>
            <input id="propertyprofilepage-notes"
              value={editingParcel.notes}
              onChange={(e) => { const { value } = e.target; setEditingParcel((p) => ({ ...p, notes: value })); }}
              placeholder="Plat, acreage, easements, or property notes"
            />
          </div>
          <div className="actions">
            <BusyButton type="submit" className="btn primary sm" busy={savingParcel}>
              {savingParcel ? 'Saving…' : 'Save Property'}
            </BusyButton>
            <button type="button" className="btn sm" onClick={() => setEditingParcel(null)}>Cancel</button>
          </div>
        </form>
      )}

      {profile && (
        <>
          <div className="card" style={{ overflow: 'visible' }}>
            <div className="between" style={{ flexWrap: 'wrap', gap: '.5rem' }}>
              <div>
                <h2 ref={profileHeadingRef} tabIndex={-1} style={{ margin: 0 }}>{profile.parcel.address || `Parcel ${profile.parcel.parcel_id}`}</h2>
                <div className="muted" style={{ fontSize: '.88rem', marginTop: 4 }}>
                  Parcel ID: <strong>{profile.parcel.parcel_id || '—'}</strong>
                  {profile.parcel.owner_name && <> · Owner: <strong>{profile.parcel.owner_name}</strong></>}
                  {profile.parcel.zoning_district && <> · Zoning: <strong>{profile.parcel.zoning_district}</strong></>}
                  {(profile.parcel.lot || profile.parcel.block) && (
                    <> · Lot {profile.parcel.lot || '—'} / Block {profile.parcel.block || '—'}</>
                  )}
                </div>
              </div>
              <div style={{ display: 'flex', gap: '.4rem', flexWrap: 'wrap', alignItems: 'center' }}>
                <button
                  type="button"
                  className="btn sm"
                  onClick={() => setEditingParcel({
                    parcel_id: profile.parcel.parcel_id || '',
                    address: profile.parcel.address || '',
                    owner_name: profile.parcel.owner_name || '',
                    lot: profile.parcel.lot || '',
                    block: profile.parcel.block || '',
                    section: profile.parcel.section || '',
                    zoning_district: profile.parcel.zoning_district || '',
                    building_name: profile.parcel.building_name || '',
                    suite_name: profile.parcel.suite_name || '',
                    notes: profile.parcel.notes || '',
                    original: profile.parcel.id ? profile.parcel : null,
                  })}
                >
                  Edit Property
                </button>
                <span className="badge neutral">Permits: {profile.permits.length}</span>
                <span className="badge neutral">Inspections: {profile.inspections.length}</span>
                <span className="badge neutral">Compliance: {profile.compliance_programs.length}</span>
                <span className={`badge ${profile.code_enforcement.length > 0 ? 'disabled' : 'active'}`}>
                  Code Cases: {profile.code_enforcement.length}
                </span>
              </div>
            </div>
          </div>

          <div className="card" style={{ overflow: 'visible' }}>
            <h2 style={{ marginTop: 0 }}>Permits ({profile.permits.length})</h2>
            {!profile.permits.length ? (
              <EmptyState>No permits linked to this property.</EmptyState>
            ) : (
              <div role="region" tabIndex={0} aria-label="Permits" style={{ overflowX: 'auto' }}>
              <DataTable aria-label="Permits">
                <thead>
                  <tr><th scope="col">Permit #</th><th scope="col">Type / Use</th><th scope="col">Contractor</th><th scope="col">Status</th><th scope="col">Submitted</th><th scope="col">Open</th></tr>
                </thead>
                <tbody>
                  {profile.permits.map((p) => (
                    <tr key={p.id}>
                      <td><strong>{p.permit_number}</strong></td>
                      <td>{p.permit_type_name} — {p.permit_use_name}</td>
                      <td>{p.contractor_name || '—'} {p.contractor_license ? `(${p.contractor_license})` : ''}</td>
                      <td><StatusBadge status={p.status} /></td>
                      <td>{formatDate(p.created_at)}</td>
                      <td>
                        <button type="button" className="btn sm" aria-label={`Open permit ${p.permit_number || p.id}`} onClick={() => onNavigate(`#permits-review/${p.id}`)}>Open</button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </DataTable>
              </div>
            )}
          </div>

          <div className="card" style={{ overflow: 'visible' }}>
            <div className="between" style={{ marginBottom: '.6rem', flexWrap: 'wrap', gap: '.5rem' }}>
              <h2 style={{ margin: 0 }}>Surveys on File ({(profile.surveys || []).length})</h2>
              {profile.parcel?.id && (
                <button
                  type="button"
                  className="btn sm primary"
                  aria-expanded={showSurveyForm}
                  onClick={() => setShowSurveyForm((v) => !v)}
                >
                  {showSurveyForm ? 'Cancel' : '+ Upload Historical Survey'}
                </button>
              )}
            </div>
            {showSurveyForm && profile.parcel?.id && (
              <form
                style={{ background: '#f8fafc', border: '1px solid #e2e8f0', borderRadius: 6, padding: '.75rem', marginBottom: '.85rem' }}
                onSubmit={async (e) => {
                  e.preventDefault();
                  setSurveyError(null);
                  if (!surveyFile) return;
                  setSurveyBusy(true);
                  try {
                    const fd = new FormData();
                    fd.append('file', surveyFile);
                    fd.append('survey_type', surveyType);
                    fd.append('survey_date', surveyDate);
                    fd.append('surveyor_name', surveyorName.trim());
                    fd.append('notes', surveyNotes.trim());
                    await api(`/api/permits/parcels/${profile.parcel.id}/surveys`, { method: 'POST', body: fd });
                    setShowSurveyForm(false);
                    setSurveyDate('');
                    setSurveyorName('');
                    setSurveyNotes('');
                    setSurveyFile(null);
                    loadProfile(profile.parcel.parcel_id, profile.parcel.address);
                    showToast('Historical survey uploaded', 'ok');
                  } catch (err) {
                    setSurveyError(err);
                  } finally {
                    setSurveyBusy(false);
                  }
                }}
              >
                <FormError error={surveyError} />
                <div className="row" style={{ marginBottom: '.5rem' }}>
                  <div className="field" style={{ flex: 1, minWidth: 150 }}>
                    <label htmlFor="propertyprofilepage-survey-type">Survey Type</label>
                    <select id="propertyprofilepage-survey-type" name="survey_type" value={surveyType} onChange={(e) => setSurveyType(e.target.value)}>
                      <option value="boundary">Boundary</option>
                      <option value="topographic">Topographic</option>
                      <option value="as_built">As-Built</option>
                      <option value="wetland_shoreland">Wetland / Shoreland</option>
                      <option value="other">Other</option>
                    </select>
                  </div>
                  <div className="field" style={{ flex: 1, minWidth: 140 }}>
                    <label htmlFor="propertyprofilepage-survey-date">Survey Date</label>
                    <input id="propertyprofilepage-survey-date" type="date" name="survey_date" value={surveyDate} onChange={(e) => setSurveyDate(e.target.value)} />
                  </div>
                  <div className="field" style={{ flex: 1, minWidth: 160 }}>
                    <label htmlFor="propertyprofilepage-surveyor-firm">Surveyor / Firm</label>
                    <input id="propertyprofilepage-surveyor-firm" placeholder="e.g. Northwoods Surveying" name="surveyor_name" value={surveyorName} onChange={(e) => setSurveyorName(e.target.value)} />
                  </div>
                </div>
                <div className="row" style={{ alignItems: 'flex-end' }}>
                  <div className="field" style={{ flex: 2, minWidth: 180 }}>
                    <label htmlFor="propertyprofilepage-notes-optional">Notes (optional)</label>
                    <input id="propertyprofilepage-notes-optional" placeholder="e.g. 2019 lot line & impervious calc" name="notes" value={surveyNotes} onChange={(e) => setSurveyNotes(e.target.value)} />
                  </div>
                  <div className="field" style={{ flex: 1, minWidth: 180 }}>
                    <label htmlFor="propertyprofilepage-survey-pdf-file">Survey PDF / File (required)</label>
                    <input id="propertyprofilepage-survey-pdf-file" type="file" required onChange={(e) => setSurveyFile(e.target.files?.[0] || null)} />
                  </div>
                  <BusyButton type="submit" className="btn sm primary" busy={surveyBusy || !surveyFile}>
                    {surveyBusy ? 'Uploading…' : 'Save Survey'}
                  </BusyButton>
                </div>
              </form>
            )}
            {!(profile.surveys || []).length ? (
              <EmptyState>No surveys on file for this property yet.</EmptyState>
            ) : (
              <div role="region" tabIndex={0} aria-label="Surveys on file" style={{ overflowX: 'auto' }}>
              <DataTable aria-label="Surveys on file">
                <thead>
                  <tr><th scope="col">Survey Date</th><th scope="col">Type</th><th scope="col">Surveyor</th><th scope="col">Source Permit #</th><th scope="col">Download</th></tr>
                </thead>
                <tbody>
                  {profile.surveys.map((s) => (
                    <tr key={s.id}>
                      <td>{s.survey_date || formatDate(s.created_at) || '—'}</td>
                      <td><span className="badge neutral">{formatStatusLabel(s.survey_type || 'other')}</span></td>
                      <td>{s.surveyor_name || '—'}</td>
                      <td>{s.permit_number || 'Historical Upload'}</td>
                      <td>
                        <a className="btn sm" href={`/api/permits/surveys/${s.id}/download`} target="_blank" rel="noreferrer">
                          Download PDF
                        <span className="sr-only"> (opens in new tab)</span></a>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </DataTable>
              </div>
            )}
          </div>

          <div className="card" style={{ overflow: 'visible' }}>
            <h2 style={{ marginTop: 0 }}>Field Inspections ({profile.inspections.length})</h2>
            {!profile.inspections.length ? (
              <EmptyState>No permit inspections recorded for this property.</EmptyState>
            ) : (
              <div role="region" tabIndex={0} aria-label="Field Inspections" style={{ overflowX: 'auto' }}>
              <DataTable aria-label="Field Inspections">
                <thead>
                  <tr><th scope="col">Permit #</th><th scope="col">Inspection Type</th><th scope="col">Date</th><th scope="col">Inspector</th><th scope="col">Result</th><th scope="col">Notes</th></tr>
                </thead>
                <tbody>
                  {profile.inspections.map((ins) => (
                    <tr key={ins.id}>
                      <td><strong>{ins.permit_number}</strong></td>
                      <td>{ins.inspection_type}</td>
                      <td>{formatDateOnly(ins.scheduled_date, '—')}</td>
                      <td>{ins.inspector || '—'}</td>
                      <td><span className={`badge ${ins.result === 'passed' ? 'active' : (ins.result === 'failed' ? 'disabled' : 'draft')}`}>{ins.result}</span></td>
                      <td className="muted">{ins.notes || '—'}</td>
                    </tr>
                  ))}
                </tbody>
              </DataTable>
              </div>
            )}
          </div>

          <div className="card" style={{ overflow: 'visible' }}>
            <h2 style={{ marginTop: 0 }}>Recurring Compliance Programs ({profile.compliance_programs.length})</h2>
            {!profile.compliance_programs.length ? (
              <EmptyState>No Rental / STR / Fire recurring compliance programs on this property.</EmptyState>
            ) : (
              <div role="region" tabIndex={0} aria-label="Recurring Compliance Programs" style={{ overflowX: 'auto' }}>
              <DataTable aria-label="Recurring Compliance Programs">
                <thead>
                  <tr><th scope="col">Program</th><th scope="col">Owner / Agent</th><th scope="col">Next Due</th><th scope="col">Last Result</th><th scope="col">Status</th></tr>
                </thead>
                <tbody>
                  {profile.compliance_programs.map((cp) => (
                    <tr key={cp.id}>
                      <td><strong>{cp.program_type}</strong> ({cp.unit_count} unit{cp.unit_count === 1 ? '' : 's'})</td>
                      <td>{cp.owner_name || '—'} {cp.local_agent_name ? `· Agent: ${cp.local_agent_name}` : ''}</td>
                      <td>{formatDateOnly(cp.next_inspection_date, '—')}</td>
                      <td>{cp.last_result}</td>
                      <td><StatusBadge status={cp.due_status} /></td>
                    </tr>
                  ))}
                </tbody>
              </DataTable>
              </div>
            )}
          </div>

          <div className="card" style={{ overflow: 'visible' }}>
            <h2 style={{ marginTop: 0 }}>Code Enforcement Cases ({profile.code_enforcement.length})</h2>
            {!profile.code_enforcement.length ? (
              <EmptyState>No code enforcement cases on record for this address.</EmptyState>
            ) : (
              <div role="region" tabIndex={0} aria-label="Code Enforcement Cases" style={{ overflowX: 'auto' }}>
              <DataTable aria-label="Code Enforcement Cases">
                <thead>
                  <tr><th scope="col">Case #</th><th scope="col">Ordinance</th><th scope="col">Stage</th><th scope="col">Status</th><th scope="col">Reinspection / NOV</th><th scope="col">Open</th></tr>
                </thead>
                <tbody>
                  {profile.code_enforcement.map((ce) => (
                    <tr key={ce.id}>
                      <td><strong>{ce.complaint_number}</strong></td>
                      <td>{ce.ordinance_section || '—'}</td>
                      <td><span className="badge neutral">{formatStatusLabel(ce.enforcement_stage)}</span></td>
                      <td><StatusBadge status={ce.status} /></td>
                      <td className="muted">{ce.reinspection_date || ce.nov_compliance_deadline || '—'}</td>
                      <td>
                        <button type="button" className="btn sm" aria-label={`Open code enforcement case ${ce.complaint_number || ce.id}`} onClick={() => onNavigate(`#complaints-manage/${ce.id}`)}>Open</button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </DataTable>
              </div>
            )}
          </div>
        </>
      )}
    </section>
  );
}
