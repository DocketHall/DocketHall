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

const LISTED = new Intl.ListFormat('en', { type: 'conjunction' });

/** Buttons to the pages where people follow what they have applied for or reported. */
export default function ServicesCard({ parts, data, onNavigate }) {
  return (
    <div className="card" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '.75rem' }}>
      <div>
        <h2 style={{ margin: 0, fontSize: '1.05rem' }}>Applications &amp; Requests</h2>
        <p className="muted" style={{ margin: '.2rem 0 0', fontSize: '.88rem' }}>
          Manage {LISTED.format(parts.map((part) => part.manages))} on their own pages.
        </p>
      </div>
      <div style={{ display: 'flex', gap: '.5rem', flexWrap: 'wrap' }}>
        {parts.flatMap((part) => part.links(data)).map((link) => (
          <button key={link.to} type="button" className="btn sm" onClick={() => onNavigate(link.to)}>{link.label}</button>
        ))}
      </div>
    </div>
  );
}
