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

import StatusBadge from '../../core/StatusBadge.jsx';
import { formatDateOnly } from '../../core/api.js';
import ExpiryBadge from './RecordExpiryBadge.jsx';

export default function RecordRow({ rec, selected, openDetail }) {
  const isSel = selected?.id === rec.id;
  return (
    <tr
      onClick={() => openDetail(rec)}
      style={{
        cursor: 'pointer',
        borderBottom: '1px solid var(--cd-gray-100)',
        background: isSel ? 'var(--cd-blue-50)' : 'transparent',
      }}
    >
      <td className="u-p-p5rem-p5rem u-white-space-nowrap">
        {rec.doc_number || '—'}
      </td>
      <td className="u-p-p5rem-p5rem">
        <button type="button" className="link-btn" aria-current={isSel || undefined} onClick={(e) => { e.stopPropagation(); openDetail(rec); }}>
          {rec.title}
        </button>
        <ExpiryBadge flag={rec.expiry_flag} />
        {rec.is_public && (
          <span className="badge u-ml-50">
            Public
          </span>
        )}
      </td>
      {!selected && <td className="u-p-p5rem-p5rem">{rec.category}</td>}
      {!selected && <td className="u-p-p5rem-p5rem">{rec.counterparty || '—'}</td>}
      <td className="u-p-p5rem-p5rem u-white-space-nowrap">
        {formatDateOnly(rec.expiration_date, '—')}
      </td>
      <td className="u-p-p5rem-p5rem"><StatusBadge status={rec.status} /></td>
      {!selected && <td className="u-p-p5rem-p5rem">{(rec.files || []).length}</td>}
    </tr>
  );
}
