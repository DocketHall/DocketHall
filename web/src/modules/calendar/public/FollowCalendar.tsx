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

import { useState } from 'react';
import CreatePanel from '../../../core/CreatePanel.jsx';
import Field from '../../../core/Field.jsx';

/** The address that a calendar app loads again and again, for everything or for the meetings of one board. */
export default function FollowCalendar({ boards }: { boards: string[] }) {
  const [board, setBoard] = useState('');
  const path = `/api/calendar/public/feed.ics${board ? `?${new URLSearchParams({ board })}` : ''}`;
  return (
    <CreatePanel label="Subscribe to This Calendar">
      <div className="stack">
        <p className="muted flush">New meetings and changes then appear in your own calendar app. Most apps look for them a few times a day.</p>
        {boards.length > 0 && (
          <Field label="What to Follow">
            <select value={board} onChange={(e) => setBoard(e.target.value)}>
              <option value="">All meetings and events</option>
              {boards.map((name) => <option key={name} value={name}>Meetings of {name}</option>)}
            </select>
          </Field>
        )}
        <Field label="Calendar Address" hint="If the button opens nothing, copy this address and add it in your app, as a calendar from the internet.">
          <input readOnly value={`${window.location.origin}${path}`} onFocus={(e) => e.target.select()} />
        </Field>
        <div className="actions"><a className="btn primary" href={`webcal://${window.location.host}${path}`}>Open in My Calendar App</a></div>
      </div>
    </CreatePanel>
  );
}
