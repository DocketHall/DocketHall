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

import { formatStatusLabel } from '../../../core/StatusBadge.jsx';

export default function LinkedPermitsRow({ c, permitsByCid }) {
  return (
    <tr>
      <td colSpan={5} style={{ background: 'var(--cd-slate-50)', padding: '.6rem .85rem' }}>
        <strong style={{ fontSize: '.84rem', display: 'block', marginBottom: '.35rem' }}>
          Linked Permits for {c.business_name}
        </strong>
        {!permitsByCid[c.id] ? (
          <span className="muted" role="status" style={{ fontSize: '.82rem' }}>Loading permits…</span>
        ) : permitsByCid[c.id].length === 0 ? (
          <span className="muted" style={{ fontSize: '.82rem' }}>No permits linked to this contractor registration yet.</span>
        ) : (
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: '.45rem' }}>
            {permitsByCid[c.id].map(p => (
              <a
                key={p.id}
                href={`/app/permits-review/${p.id}`}
                className="btn sm"
                style={{ fontSize: '.8rem' }}
              >
                {p.permit_number} · {p.property_address || p.permit_type_name} ({formatStatusLabel(p.status)})
              </a>
            ))}
          </div>
        )}
      </td>
    </tr>
  );
}
