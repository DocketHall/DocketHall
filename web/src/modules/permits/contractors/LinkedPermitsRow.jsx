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
      <td colSpan={5} className="u-bg-slate-50 u-p-p6rem-p85rem">
        <strong className="u-fs-84 u-block u-mb-35">
          Linked Permits for {c.business_name}
        </strong>
        {!permitsByCid[c.id] ? (
          <span className="muted u-fs-82" role="status">Loading permits…</span>
        ) : permitsByCid[c.id].length === 0 ? (
          <span className="muted u-fs-82">No permits linked to this contractor registration yet.</span>
        ) : (
          <div className="u-display-flex u-wrap-wrap u-gap-45">
            {permitsByCid[c.id].map(p => (
              <a
                key={p.id}
                href={`/app/permits-review/${p.id}`}
                className="btn sm u-fs-80"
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
