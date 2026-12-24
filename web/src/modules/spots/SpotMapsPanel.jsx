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
import { confirmAction } from '../../core/ConfirmDialog.jsx';
import SpotDiagram from './SpotDiagram.jsx';
import { api } from '../../core/api.js';
import { useToast } from '../../core/toast.jsx';

const BASE = '/api/calendar/spots';
const SCENE_CHOICES = [['', 'Nothing'], ['lake', 'Lake and beach'], ['road', 'Road']];
const STYLE_CHOICES = [['', 'Plain boxes'], ['rack', 'Storage racks']];
const EMPTY_GROUP = { label: '', rows: 4, cols: 2, first_number: 1, prefix: '', pos_row: 1, pos_col: 1 };

export default function SpotMapsPanel({ maps, permitTypes, canChoosePermit = false, onChange }) {
  const showToast = useToast();
  const [mapId, setMapId] = useState('');
  const [name, setName] = useState('');
  const [group, setGroup] = useState(EMPTY_GROUP);
  const [busy, setBusy] = useState(false);
  const current = maps.find((m) => String(m.id) === String(mapId)) || maps[0] || null;

  async function run(action, done) {
    setBusy(true);
    try {
      const result = await action();
      if (done) showToast(done);
      await onChange();
      return result;
    } catch (err) {
      showToast(err.message, 'error');
      return null;
    } finally {
      setBusy(false);
    }
  }

  async function createMap(e) {
    e.preventDefault();
    const made = await run(() => api(`${BASE}/maps`, { method: 'POST', body: { name } }), 'Map added');
    if (made) {
      setName('');
      setMapId(String(made.id));
    }
  }

  async function addGroup(e) {
    e.preventDefault();
    const body = { ...group };
    for (const key of ['rows', 'cols', 'first_number', 'pos_row', 'pos_col']) body[key] = Number(body[key]);
    const made = await run(() => api(`${BASE}/maps/${current.id}/groups`, { method: 'POST', body }), 'Spots added');
    if (made) setGroup({ ...group, label: '', first_number: body.first_number + body.rows * body.cols });
  }

  async function remove(path, message) {
    if (await confirmAction(message)) await run(() => api(`${BASE}/${path}`, { method: 'DELETE' }), 'Deleted');
  }

  const move = (g, dr, dc) => run(() => api(`${BASE}/groups/${g.id}`, {
    method: 'PATCH',
    body: { pos_row: Math.min(50, Math.max(1, g.pos_row + dr)), pos_col: Math.min(12, Math.max(1, g.pos_col + dc)) },
  }));

  const number = (key, label, min, max) => (
    <div className="field">
      <label htmlFor={`spot-group-${key}`}>{label}</label>
      <input id={`spot-group-${key}`} type="number" required min={min} max={max} value={group[key]} onChange={(e) => setGroup({ ...group, [key]: e.target.value })} />
    </div>
  );

  return (
    <>
      <div className="card">
        <h2>Maps</h2>
        <form className="row" onSubmit={createMap}>
          <div className="field">
            <label htmlFor="spot-new-map">New map name</label>
            <input id="spot-new-map" required maxLength={200} value={name} onChange={(e) => setName(e.target.value)} />
          </div>
          <button type="submit" className="btn primary" disabled={busy}>Add map</button>
        </form>
        {current && (
          <div className="row" style={{ marginTop: '.75rem' }}>
            <div className="field">
              <label htmlFor="spot-map-pick">Editing</label>
              <select id="spot-map-pick" value={current.id} onChange={(e) => setMapId(e.target.value)}>
                {maps.map((m) => <option key={m.id} value={m.id}>{m.name}</option>)}
              </select>
            </div>
            <div className="field">
              <label htmlFor="spot-map-permit">Issue this permit with each spot</label>
              <select id="spot-map-permit" value={current.permit_type_id || ''} disabled={busy || !canChoosePermit} aria-describedby={canChoosePermit ? undefined : 'spot-map-permit-note'} onChange={(e) => run(() => api(`${BASE}/maps/${current.id}`, { method: 'PATCH', body: { permit_type_id: e.target.value ? Number(e.target.value) : null } }), 'Saved')}>
                <option value="">No permit</option>
                {permitTypes.map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}
              </select>
              {!canChoosePermit && (
                <p id="spot-map-permit-note" className="muted" style={{ margin: '.25rem 0 0' }}>
                  Each sale issues this permit without a review, so only staff who manage permits can change it. You can still sell spots.
                </p>
              )}
            </div>
            {/** @type {[string, string, string[][]][]} */ ([
              ['scene_above', 'Picture above the spots', SCENE_CHOICES],
              ['scene_below', 'Picture below the spots', SCENE_CHOICES],
              ['group_style', 'Draw groups as', STYLE_CHOICES],
            ]).map(([key, label, choices]) => (
              <div className="field" key={key}>
                <label htmlFor={`spot-map-${key}`}>{label}</label>
                <select id={`spot-map-${key}`} value={current[key] || ''} disabled={busy} onChange={(e) => run(() => api(`${BASE}/maps/${current.id}`, { method: 'PATCH', body: { [key]: e.target.value } }), 'Saved')}>
                  {choices.map(([value, text]) => <option key={value} value={value}>{text}</option>)}
                </select>
              </div>
            ))}
            <label>
              <input type="checkbox" checked={current.is_active} disabled={busy} onChange={(e) => run(() => api(`${BASE}/maps/${current.id}`, { method: 'PATCH', body: { is_active: e.target.checked } }), 'Saved')} /> Shown to the public
            </label>
            <button type="button" className="btn sm danger" disabled={busy} onClick={() => remove(`maps/${current.id}`, `Delete the map "${current.name}" and all its spots?`)}>Delete map</button>
          </div>
        )}
      </div>

      {current && (
        <>
          <div className="card">
            <h2>Add a group of spots</h2>
            <form className="row" onSubmit={addGroup}>
              <div className="field">
                <label htmlFor="spot-group-label">Name (rack, section, area)</label>
                <input id="spot-group-label" maxLength={128} value={group.label} onChange={(e) => setGroup({ ...group, label: e.target.value })} />
              </div>
              {number('rows', 'Rows', 1, 100)}
              {number('cols', 'Spots per row', 1, 100)}
              {number('first_number', 'First number', 0, 1000000)}
              <div className="field">
                <label htmlFor="spot-group-prefix">Number prefix</label>
                <input id="spot-group-prefix" maxLength={12} value={group.prefix} onChange={(e) => setGroup({ ...group, prefix: e.target.value })} />
              </div>
              {number('pos_row', 'Diagram row', 1, 50)}
              {number('pos_col', 'Diagram column', 1, 12)}
              <button type="submit" className="btn primary" disabled={busy}>Add spots</button>
            </form>
          </div>
          <div className="card">
            <h2>{current.name}</h2>
            <p className="muted">Select a spot to block it from sale, or to open it again.</p>
            <SpotDiagram
              groups={current.groups}
              look={current}
              describe={(s) => ({ text: s.is_blocked ? 'blocked' : 'open', kind: s.is_blocked ? 'unavailable' : 'open', disabled: busy })}
              onPick={(s) => run(() => api(`${BASE}/spots/${s.id}`, { method: 'PATCH', body: { is_blocked: !s.is_blocked } }))}
              groupActions={(g) => {
                const label = g.label || 'this group';
                return (
                  <div className="spot-group-actions">
                    <button type="button" className="btn sm" disabled={busy} aria-label={`Move ${label} left`} onClick={() => move(g, 0, -1)}>←</button>
                    <button type="button" className="btn sm" disabled={busy} aria-label={`Move ${label} right`} onClick={() => move(g, 0, 1)}>→</button>
                    <button type="button" className="btn sm" disabled={busy} aria-label={`Move ${label} up`} onClick={() => move(g, -1, 0)}>↑</button>
                    <button type="button" className="btn sm" disabled={busy} aria-label={`Move ${label} down`} onClick={() => move(g, 1, 0)}>↓</button>
                    <button type="button" className="btn sm danger" disabled={busy} aria-label={`Delete ${label}`} onClick={() => remove(`groups/${g.id}`, `Delete ${label} and its spots?`)}>Delete</button>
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
