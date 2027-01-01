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

import type { Contractor } from '../detailTypes.js';
import type { ContractorPermitOut } from '../../../core/apiTypes/index.js';
import { inWords } from '../../../core/words.js';

export default function LinkedPermitsRow({ c, permits }: { c: Contractor; permits: ContractorPermitOut[] | undefined }) {
  return (
    <tr>
      <td colSpan={5} className="surface box-pad-sm">
        <strong className="subheading">
          Linked Permits for {c.business_name}
        </strong>
        {!permits ? (
          <span className="muted small-text" role="status">Loading permits…</span>
        ) : permits.length === 0 ? (
          <span className="muted small-text">No permits linked to this contractor registration yet.</span>
        ) : (
          <div className="cluster">
            {permits.map(p => (
              <a
                key={p.id}
                href={`/app/permits-review/${p.id}`}
                className="btn sm"
              >
                {p.permit_number} · {p.property_address || p.permit_type_name} ({inWords('permit_status', p.status)})
              </a>
            ))}
          </div>
        )}
      </td>
    </tr>
  );
}
