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
import Tag from '../../core/Tag.jsx';
import { formatDateOnly } from '../../core/api.js';
import ExpiryBadge from './RecordExpiryBadge.jsx';
import type { RepositoryRecord } from './types.js';

export default function RecordRow({ rec, selected, openDetail }: {
  rec: RepositoryRecord;
  selected: RepositoryRecord | null;
  openDetail: (rec: RepositoryRecord) => void;
}) {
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
      <td className="nowrap">
        {rec.doc_number || '—'}
      </td>
      <td>
        <button type="button" className="link-btn" aria-current={isSel || undefined} onClick={(e) => { e.stopPropagation(); openDetail(rec); }}>
          {rec.title}
        </button>
        <ExpiryBadge flag={rec.expiry_flag} />
        {rec.is_public && (
          <Tag className="gap-left">
            {rec.hidden_as_expired ? 'Hidden: expired' : 'Public'}
          </Tag>
        )}
      </td>
      {!selected && <td>{rec.category}</td>}
      {!selected && <td>{rec.counterparty || '—'}</td>}
      <td className="nowrap">
        {formatDateOnly(rec.expiration_date, '—')}
      </td>
      <td><StatusBadge kind="record_status" status={rec.status} /></td>
      {!selected && <td>{(rec.files || []).length}</td>}
    </tr>
  );
}
