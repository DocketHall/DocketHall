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
      style={{
        display: 'grid',
        gridTemplateColumns: 'repeat(auto-fit, minmax(128px, 1fr))',
        gap: '.75rem',
        marginBottom: '1rem',
      }}
    >
      {tiles.map(({ label, value, detail, to, tab }) => (
        <button key={label} type="button" className="card" style={{ marginBottom: 0, cursor: 'pointer', textAlign: 'left', width: '100%' }} onClick={() => (to ? onNavigate(to) : setTab(tab))}>
          <div className="muted" style={{ fontSize: '.8rem' }}>{label}</div>
          <div style={{ fontSize: '1.6rem', fontWeight: 700 }}>{value ?? 0}</div>
          <div className="muted" style={{ fontSize: '.78rem' }}>{detail}</div>
        </button>
      ))}
    </div>
  );
}
