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

import type { Inspection, InspectionChanges } from '../detailTypes.js';

const WINDOWS = ['AM (8am–12pm)', 'PM (12pm–4pm)'];

/** The day and window of a visit still to be made, which staff may change. */
export default function VisitDay({ ins, patchInspection }: {
  ins: Inspection; patchInspection: (ins: Inspection, body: InspectionChanges) => Promise<void>;
}) {
  const window = ins.requested_window || '';
  return (
    <>
      <input type="date" className="inline-select" aria-label={`Date of ${ins.inspection_type}`} aria-describedby="inspection-autosave-hint"
        key={ins.scheduled_date}
        defaultValue={ins.scheduled_date || ''}
        onBlur={(e) => {
          if (e.target.value !== (ins.scheduled_date || '')) patchInspection(ins, { scheduled_date: e.target.value });
        }}
      />
      <select className="btn sm inline-select gap-above-sm" aria-label={`Window of ${ins.inspection_type}`} aria-describedby="inspection-autosave-hint"
        value={window}
        onChange={(e) => patchInspection(ins, { requested_window: e.target.value })}
      >
        <option value="">Anytime</option>
        {WINDOWS.map((w) => <option key={w} value={w}>{w}</option>)}
        {window && !WINDOWS.includes(window) && <option value={window}>{window}</option>}
      </select>
    </>
  );
}
