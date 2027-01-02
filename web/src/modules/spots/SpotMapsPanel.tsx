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

import React, { useRef, useState } from 'react';
import { announce } from '../../core/announce.js';
import BusyButton from '../../core/BusyButton.jsx';
import RowTextBox from '../../core/RowTextBox.jsx';
import { NewGroupForm, NewMapForm } from './SpotMapForms.jsx';
import SpotDiagram from './SpotDiagram.jsx';
import { api } from '../../core/api.js';
import { refresh } from '../../core/loaded.js';
import { useToast } from '../../core/toast.jsx';
import type { MouseEvent } from 'react';
import type { StaffSpot, StaffSpotGroup, StaffSpotMap } from './types.js';
import type { DeletedOut, SpotMapOut } from '../../core/apiTypes/index.js';

const BASE = '/api/calendar/spots';
const SCENE_CHOICES: [string, string][] = [['', 'Nothing'], ['lake', 'Lake and beach'], ['road', 'Road']];
const WAITLIST_CHOICES: [string, string][] = [['', 'None'], ['everyone', 'Anyone with an account can join'], ['residents', 'Residents can join'], ['staff', 'Only staff add people']];
const STYLE_CHOICES: [string, string][] = [['', 'Plain boxes'], ['rack', 'Storage racks']];
export default function SpotMapsPanel({ maps, permitTypes, canChoosePermit = false }: {
  maps: StaffSpotMap[];
  permitTypes: { id: number; name: string }[];
  canChoosePermit?: boolean;
}) {
  const showToast = useToast();
  const [mapId, setMapId] = useState('');
  const [busy, setBusy] = useState(false);
  const queue = useRef<Promise<unknown>>(Promise.resolve());
  const current = maps.find((m) => String(m.id) === String(mapId)) || maps[0] || null;

  /** Resolves to the answer, or null. A refusal is a toast. */
  async function run<T>(action: () => Promise<T>, done = '') {
    setBusy(true);
    try {
      const result = await action();
      if (done) showToast(done);
      await refresh('/api/calendar/spots');
      return result;
    } catch (err) {
      showToast((err as Error).message, 'error');
      return null;
    } finally {
      setBusy(false);
    }
  }

  const removeMap = (id: number) => run(() => api<DeletedOut>(`${BASE}/maps/${id}`, { method: 'DELETE' }), 'Deleted');
  const removeGroup = (id: number) => run(() => api<SpotMapOut>(`${BASE}/groups/${id}`, { method: 'DELETE' }), 'Deleted');

  /** Save one setting. Choices made quickly are saved in the order they were made. */
  function change(body: Record<string, unknown>, opened?: Record<string, unknown>) {
    const path = `${BASE}/maps/${current.id}`;
    queue.current = queue.current.then(() => run(() => api<SpotMapOut>(path, { method: 'PATCH', body, opened }), 'Saved'));
    return queue.current;
  }

  async function move(e: MouseEvent<HTMLButtonElement>, g: StaffSpotGroup, name: string, dr: number, dc: number) {
    const button = e.currentTarget;
    const place = { pos_row: g.pos_row + dr, pos_col: g.pos_col + dc };
    if (!await run(() => api<SpotMapOut>(`${BASE}/groups/${g.id}`, { method: 'PATCH', body: place }))) return;
    announce(`${name} is now in diagram row ${place.pos_row}, column ${place.pos_col}`);
    // The groups are drawn in order, and moving a button in the page takes the focus from it.
    if (button.isConnected && document.activeElement === document.body) button.focus();
  }

  async function toggle(s: StaffSpot) {
    const blocked = !s.is_blocked;
    if (await run(() => api<SpotMapOut>(`${BASE}/spots/${s.id}`, { method: 'PATCH', body: { is_blocked: blocked } }))) {
      announce(`Spot ${s.label} is ${blocked ? 'blocked' : 'open'}`);
    }
  }

  return (
    <>
      <div className="card">
        <h2>Maps</h2>
        <NewMapForm onAdded={(id) => setMapId(String(id))} />
        {current && (
          <div className="row gap-above">
            <div className="field">
              <label htmlFor="spot-map-pick">Editing</label>
              <select id="spot-map-pick" value={current.id} onChange={(e) => setMapId(e.target.value)}>
                {maps.map((m) => <option key={m.id} value={m.id}>{m.name}</option>)}
              </select>
            </div>
            <div className="field field-main">
              <label htmlFor="spot-map-description">Description</label>
              <RowTextBox
                key={current.id}
                id="spot-map-description"
                aria-label="Description"
                aria-describedby="spot-map-description-note"
                maxLength={10000}
                saved={current.description}
                onSave={(description, was) => change({ description }, { description: was })}
              />
              <p id="spot-map-description-note" className="muted gap-above-sm flush-bottom">Residents see this above the map.</p>
            </div>
            <div className="field">
              <label htmlFor="spot-map-permit">Issue this permit with each spot</label>
              <select id="spot-map-permit" value={current.permit_type_id || ''} disabled={!canChoosePermit} aria-describedby={canChoosePermit ? undefined : 'spot-map-permit-note'} onChange={(e) => change({ permit_type_id: e.target.value ? Number(e.target.value) : null })}>
                <option value="">No permit</option>
                {permitTypes.map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}
              </select>
              {!canChoosePermit && (
                <p id="spot-map-permit-note" className="muted gap-above-sm flush-bottom">
                  Each sale issues this permit without a review, so only staff who manage permits can change it. You can still sell spots.
                </p>
              )}
            </div>
            {([
              ['scene_above', 'Picture above the spots', SCENE_CHOICES],
              ['scene_below', 'Picture below the spots', SCENE_CHOICES],
              ['group_style', 'Draw groups as', STYLE_CHOICES],
              ['waitlist', 'Waiting list', WAITLIST_CHOICES],
            ] as const).map(([key, label, choices]) => (
              <div className="field" key={key}>
                <label htmlFor={`spot-map-${key}`}>{label}</label>
                <select id={`spot-map-${key}`} value={current[key] || ''} onChange={(e) => change({ [key]: e.target.value })}>
                  {choices.map(([value, text]) => <option key={value} value={value}>{text}</option>)}
                </select>
              </div>
            ))}
            <label>
              <input type="checkbox" checked={current.is_active} onChange={(e) => change({ is_active: e.target.checked })} /> Shown to the public
            </label>
            <BusyButton className="btn sm danger" busy={busy} onClick={() => removeMap(current.id)}>Delete map</BusyButton>
          </div>
        )}
      </div>

      {current && (
        <>
          <div className="card">
            <h2>Add a group of spots</h2>
            <NewGroupForm mapId={current.id} />
          </div>
          <div className="card">
            <h2>{current.name}</h2>
            <p className="muted">Select a spot to block it from sale, or to open it again.</p>
            <SpotDiagram
              groups={current.groups}
              look={current}
              describe={(s) => ({ text: s.is_blocked ? 'blocked' : 'open', kind: s.is_blocked ? 'unavailable' : 'open' })}
              busy={busy}
              onPick={toggle}
              groupActions={(g, name) => {
                const arrow = (way: string, sign: string, dr: number, dc: number, atEdge: boolean) => (
                  <BusyButton className="btn sm" busy={busy} unavailable={atEdge} aria-label={`Move ${name} ${way}`} onClick={(e) => move(e, g, name, dr, dc)}>{sign}</BusyButton>
                );
                return (
                  <div className="spot-group-actions">
                    {arrow('left', '←', 0, -1, g.pos_col <= 1)}
                    {arrow('right', '→', 0, 1, g.pos_col >= 12)}
                    {arrow('up', '↑', -1, 0, g.pos_row <= 1)}
                    {arrow('down', '↓', 1, 0, g.pos_row >= 50)}
                    <BusyButton className="btn sm danger" busy={busy} aria-label={`Delete ${name}`} onClick={() => removeGroup(g.id)}>Delete</BusyButton>
                  </div>
                );
              }}
            />
          </div>
        </>
      )}
    </>
  );
}
