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
import type { Contractor } from '../detailTypes.js';
import type { ContractorPermit } from './useContractors.js';

export default function LinkedPermitsRow({ c, permitsByCid }: { c: Contractor; permitsByCid: Record<number, ContractorPermit[]> }) {
  return (
    <tr>
      <td colSpan={5} className="surface box-pad-sm">
        <strong className="subheading">
          Linked Permits for {c.business_name}
        </strong>
        {!permitsByCid[c.id] ? (
          <span className="muted small-text" role="status">Loading permits…</span>
        ) : permitsByCid[c.id].length === 0 ? (
          <span className="muted small-text">No permits linked to this contractor registration yet.</span>
        ) : (
          <div className="cluster">
            {permitsByCid[c.id].map(p => (
              <a
                key={p.id}
                href={`/app/permits-review/${p.id}`}
                className="btn sm"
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
