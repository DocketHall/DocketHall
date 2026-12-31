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
import { publicFetch } from './publicFetch.js';
import type { KeyboardEvent, MouseEvent } from 'react';
import { latToWorldY, lonToWorldX, tilesAround, worldXToLon, worldYToLat } from './mapTiles.js';
import type { BrandingOut } from './apiTypes/index.js';

// The size of .map-picker-tiles in area-services.css.
const WIDTH = 720;
const HEIGHT = 320;
const STEP = 32;
const STEPS: Record<string, [number, number]> = { ArrowLeft: [-STEP, 0], ArrowRight: [STEP, 0], ArrowUp: [0, -STEP], ArrowDown: [0, STEP] };

interface Point { lat: number; lon: number }

/** The middle of the city, asked of OpenStreetMap by the city's name. */
async function cityCentre(): Promise<Point | null> {
  const branding = await publicFetch<BrandingOut>('/api/branding');
  const city = String(branding?.city_title || '').trim();
  if (!city) return null;
  const found = await (await fetch(`https://nominatim.openstreetmap.org/search?format=json&limit=1&q=${encodeURIComponent(city)}`)).json();
  const first = Array.isArray(found) && found[0];
  return first ? { lat: Number(first.lat), lon: Number(first.lon) } : null;
}

/**
 * A map on which a press chooses a place. The chosen place is kept in the middle, so pressing near an edge also
 * moves the map that way. The arrow keys move it in small steps and Enter chooses the middle.
 */
export default function PointPicker({ point, onPick }: { point: Point | null; onPick: (point: Point) => void }) {
  const [centre, setCentre] = useState<Point | null>(point);
  const [failed, setFailed] = useState(false);
  const [zoom, setZoom] = useState(15);
  const shown = point || centre;

  const looking = !shown && !failed;
  useEffect(() => {
    if (!looking) return;
    cityCentre().then((found) => (found ? setCentre(found) : setFailed(true))).catch(() => setFailed(true));
  }, [looking]);

  if (!shown) {
    return (
      <p role="status" className="muted flush">
        {failed ? 'The map cannot be shown. Use your location, or describe the place.' : 'Loading the map…'}
      </p>
    );
  }

  const move = (dx: number, dy: number) => onPick({
    lat: worldYToLat(latToWorldY(shown.lat, zoom) + dy, zoom),
    lon: worldXToLon(lonToWorldX(shown.lon, zoom) + dx, zoom),
  });
  const press = (e: MouseEvent<HTMLButtonElement>) => {
    // A press from the keyboard has no position.
    if (!e.detail) { move(0, 0); return; }
    const box = e.currentTarget.getBoundingClientRect();
    move(e.clientX - box.left - box.width / 2, e.clientY - box.top - box.height / 2);
  };
  const keys = (e: KeyboardEvent) => {
    const step = STEPS[e.key];
    if (!step) return;
    e.preventDefault();
    move(...step);
  };

  return (
    <div className="map-picker">
      <button
        type="button"
        className="map-picker-area"
        aria-label="Map. Press to choose the place, or move with the arrow keys and press Enter."
        onClick={press}
        onKeyDown={keys}
      >
        <span className="map-picker-tiles">
          {tilesAround(shown.lat, shown.lon, zoom, WIDTH, HEIGHT).map((t) => (
            <img key={t.key} src={t.src} alt="" draggable={false} style={{ left: t.left, top: t.top }} />
          ))}
        </span>
        {point && <span className="map-picker-pin" aria-hidden="true" />}
      </button>
      <div className="prm-zoom">
        <button type="button" className="btn sm" onClick={() => setZoom((z) => Math.min(18, z + 1))} aria-label="Zoom in">+</button>
        <button type="button" className="btn sm" onClick={() => setZoom((z) => Math.max(11, z - 1))} aria-label="Zoom out">&minus;</button>
      </div>
      <div className="prm-map-credit">&copy; OpenStreetMap contributors</div>
    </div>
  );
}
