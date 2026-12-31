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

import { toTimeInputValue } from '../../core/api.js';

/** Time picker that keeps older free-text times (for example "Noon") until staff replace them. */
export default function EventTimeField({ id, name, label, value, onChange }: { id: string; name: string; label: string; value: string; onChange: (value: string) => void }) {
  const pickerValue = toTimeInputValue(value);
  const legacy = value && !pickerValue;
  return (
    <div className="field min-xs">
      <label htmlFor={id}>{label}</label>
      <input id={id} name={name} type="time" aria-describedby={legacy ? `${id}-saved` : undefined} value={pickerValue} onChange={(e) => onChange(e.target.value)} />
      {legacy && (
        <div id={`${id}-saved`} className="muted small-text">
          Saved as “{value}”.{' '}
          <button type="button" className="btn sm" aria-label={`Clear ${label.toLowerCase()}`} onClick={() => { document.getElementById(id)?.focus(); onChange(''); }}>Clear</button>
        </div>
      )}
    </div>
  );
}
