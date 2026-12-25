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

const ZONES = [
  ['America/New_York', 'Eastern'],
  ['America/Chicago', 'Central'],
  ['America/Denver', 'Mountain'],
  ['America/Phoenix', 'Arizona (no daylight saving)'],
  ['America/Los_Angeles', 'Pacific'],
  ['America/Anchorage', 'Alaska'],
  ['Pacific/Honolulu', 'Hawaii'],
  ['America/Puerto_Rico', 'Atlantic (Puerto Rico, U.S. Virgin Islands)'],
  ['Pacific/Guam', 'Guam and Northern Mariana Islands'],
  ['Pacific/Pago_Pago', 'American Samoa'],
];

/** City time zone picker. An empty value keeps the server default, shown as `effective`. */
interface TimezoneSelectProps {
  id?: string;
  value: string;
  effective?: string;
  onChange: (zone: string) => void;
  disabled?: boolean;
}

export default function TimezoneSelect({ id, value, effective = '', onChange, disabled = false }: TimezoneSelectProps) {
  const known = ZONES.some(([zone]) => zone === value);
  return (
    <select id={id} value={value} disabled={disabled} onChange={(e) => onChange(e.target.value)}>
      <option value="">Server default{!value && effective ? ` (${effective})` : ''}</option>
      {ZONES.map(([zone, label]) => <option key={zone} value={zone}>{label} — {zone}</option>)}
      {value && !known && <option value={value}>{value}</option>}
    </select>
  );
}
