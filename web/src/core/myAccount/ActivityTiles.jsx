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

/** The count tiles, each opening the list it counts. */
export default function ActivityTiles({ parts, data, onNavigate, setTab }) {
  const counts = data.counts || {};
  const forms = counts.form_submissions ?? 0;
  const alerts = counts.subscriptions ?? 0;
  const tiles = [
    ...parts.flatMap((part) => part.tiles?.(data) || []),
    { label: 'Bills & Citations', value: counts.bills, detail: 'By account email', tab: 'bills' },
    { label: 'Forms & Alerts', value: forms + alerts, detail: `${forms} forms · ${alerts} alerts`, tab: 'forms' },
  ];
  return (
    <div
      className="u-display-grid u-cols-repeat-auto-fit-minmax-128px-1fr u-gap-75 u-mb-100"
    >
      {tiles.map(({ label, value, detail, to, tab }) => (
        <button key={label} type="button" className="card u-mb-0 u-cursor-pointer u-text-align-left u-w-full" onClick={() => (to ? onNavigate(to) : setTab(tab))}>
          <div className="muted u-fs-80">{label}</div>
          <div className="u-fs-160 u-fw-700">{value ?? 0}</div>
          <div className="muted u-fs-78">{detail}</div>
        </button>
      ))}
    </div>
  );
}
