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
import { api } from '../../../core/api.js';
import { announce } from '../../../core/announce.js';
import LoadError from '../../../core/LoadError.jsx';
import { listOf, refresh, together } from '../../../core/loaded.js';
import { useApi } from '../../../core/useApi.js';
import type { AgendaPreferencesOut, BoardEditorOut } from '../../../core/apiTypes/index.js';

const SAID = { fallback: 'The people could not be loaded.' };

/** Whose agendas each person manages who may not manage them all, such as the secretary of a committee. */
export default function BoardEditorsCard() {
  const people = useApi<BoardEditorOut[]>('/api/agendas/board-editors', SAID);
  const prefs = useApi<AgendaPreferencesOut>('/api/agendas/preferences', SAID);
  const { error, reload } = together(people, prefs);
  const [saving, setSaving] = useState(false);

  async function choose(person: BoardEditorOut, board: string, on: boolean) {
    setSaving(true);
    try {
      const boards = on ? [...person.boards, board] : person.boards.filter((b) => b !== board);
      await api<BoardEditorOut>(`/api/agendas/board-editors/${person.id}`, { method: 'PUT', body: JSON.stringify({ boards }) });
      await refresh('/api/agendas/board-editors');
      announce(`${person.name} ${on ? 'now manages' : 'no longer manages'} the agendas of ${board}`);
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="card">
      <h2>Who Manages a Board&rsquo;s Agendas</h2>
      <p className="muted flush-top">
        For people who have the permission to manage the agendas of their own boards, such as the secretary of a committee. An administrator gives it
        under <strong>Manage Users</strong>. They build, publish and write minutes for the boards checked here, and no others.
      </p>
      {error ? <LoadError message={error} onRetry={reload} /> : !people.data || !prefs.data ? (
        <div role="status" className="muted">Loading…</div>
      ) : !people.data.length ? (
        <div className="muted">Nobody has this permission.</div>
      ) : people.data.map((person) => (
        <fieldset key={person.id} className="plain-fieldset gap-below" disabled={saving}>
          <legend>{person.name}{person.name !== person.username && <span className="muted"> ({person.username})</span>}</legend>
          {/* A board that was removed stays here until somebody unchecks it. */}
          {[...new Set([...listOf(prefs.data?.bodies), ...person.boards])].map((board) => (
            <label key={board} className="check-option">
              <input type="checkbox" checked={person.boards.includes(board)} onChange={(e) => choose(person, board, e.target.checked)} />
              {board}
            </label>
          ))}
        </fieldset>
      ))}
    </div>
  );
}
