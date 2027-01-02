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

import React, { useState } from 'react';
import { formatCents } from '../../core/money.js';
import SpotDiagram from './SpotDiagram.jsx';
import { canPick } from './spotState.js';
import { span, wallTime } from './saleDates.js';
import LoadError from '../../core/LoadError.jsx';
import type { PublicSpot, PublicSpotMap, PublicSpotPeriod } from './types.js';

/** A kept spot looks taken, and one's own of last season looks open. The words tell them apart. */
const LOOKS_LIKE: Partial<Record<PublicSpot['state'], string>> = { kept: 'taken', yours: 'open' };

/** Which spots are open for a season at a place, as a diagram or a list. */
export default function SpotPicker({ periods, period, mapId, layout, layoutError, onRetry, picked, canBuy, canPay = canBuy, onPeriod, onMap, onToggle }: {
  periods: PublicSpotPeriod[];
  period: PublicSpotPeriod;
  mapId: string;
  layout: PublicSpotMap | null;
  layoutError: string;
  onRetry: () => void;
  picked: Map<number, unknown>;
  canBuy: boolean;
  canPay?: boolean;
  onPeriod: (id: string) => void;
  onMap: (id: string) => void;
  onToggle: (spot: PublicSpot) => void;
}) {
  const [asList, setAsList] = useState(false);
  const open = (layout?.groups || []).flatMap((g) => g.spots).filter(canPick);

  return (
    <>
      <div className="form-stack">
        <div className="field-row">
          <div className="field">
            <label htmlFor="spot-period">What to reserve</label>
            <select id="spot-period" value={period.id} onChange={(e) => onPeriod(e.target.value)}>
              {periods.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
            </select>
          </div>
          <div className="field">
            <label htmlFor="spot-map">Location</label>
            <select id="spot-map" value={mapId} onChange={(e) => onMap(e.target.value)}>
              {period.maps.map((m) => <option key={m.id} value={m.id}>{m.name}</option>)}
            </select>
          </div>
        </div>
      </div>
      <p className="muted">{span(period)} · {formatCents(period.price_cents)} per spot</p>
      {!period.on_sale && (
        <p>
          <strong>{period.sales_closed
            ? `Sales closed ${wallTime(period.sales_close_at || period.ends_at)}.`
            : `Sales open ${wallTime(period.sales_open_at)}.`}</strong>
        </p>
      )}
      {period.on_sale && !canPay && <p>Online payment is not available. Please contact city hall to reserve.</p>}
      {layoutError && <LoadError message={`The spots could not be loaded: ${layoutError}`} onRetry={onRetry} />}
      {!layout && !layoutError && <p className="muted" role="status">Loading diagram…</p>}
      {layout && (
        <>
          {layout.description && <p>{layout.description}</p>}
          <button type="button" className="btn sm" aria-pressed={asList} onClick={() => setAsList(!asList)}>
            Show as a list
          </button>
          {asList ? (
            <fieldset>
              <legend>Open spots at {layout.name}</legend>
              {!open.length && <p className="muted">Nothing is open here.</p>}
              {open.map((s) => (
                <label key={s.id} className="spot-list-item">
                  <input type="checkbox" disabled={!canBuy} checked={picked.has(s.id)} onChange={() => onToggle(s)} /> Spot {s.label}{s.state === 'yours' && ' (yours last season)'}
                </label>
              ))}
            </fieldset>
          ) : (
            <SpotDiagram
              groups={layout.groups}
              look={layout}
              selected={new Set(picked.keys())}
              describe={(s) => ({ text: s.state, kind: LOOKS_LIKE[s.state] ?? s.state, disabled: !canPick(s) })}
              onPick={canBuy ? onToggle : undefined}
            />
          )}
        </>
      )}
    </>
  );
}
