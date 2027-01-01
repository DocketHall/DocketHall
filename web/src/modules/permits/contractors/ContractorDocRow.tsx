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

import { api } from '../../../core/api.js';
import { refresh } from '../../../core/loaded.js';
import { useToast } from '../../../core/toast.jsx';
import Tag from '../../../core/Tag.jsx';
import FileCheckNote from '../../../core/FileCheckNote.jsx';
import type { Contractor, ContractorDocument } from '../detailTypes.js';

export default function ContractorDocRow({ c, d }: { c: Contractor; d: ContractorDocument }) {
  const showToast = useToast();
  return (
    <div
      style={{
        display: 'flex',
        alignItems: 'center',
        gap: '.3rem',
        flexWrap: 'wrap',
        opacity: d.is_superseded ? 0.6 : 1,
      }}
    >
      <Tag tone="info">{d.doc_category || 'Certificate of Insurance'}</Tag>
      <Tag>v{d.revision_round || 1}</Tag>
      {d.is_superseded && <Tag tone="danger">Superseded</Tag>}
      <a
        href={`/api/permits/contractors/${c.id}/documents/${d.id}/download`}
        target="_blank"
        rel="noreferrer"
        style={{ textDecoration: d.is_superseded ? 'line-through' : 'underline', fontSize: '.78rem' }}
      >
        {d.filename || d.title || 'Document'}
      <span className="sr-only"> (opens in new tab)</span></a>
      <FileCheckNote url={`/api/permits/contractors/${c.id}/documents/${d.id}/accessibility`} name={d.filename} />
      <button
        type="button"
        className="btn sm"
        aria-label={`${d.is_superseded ? 'Restore' : 'Supersede'} ${d.filename || d.title || 'document'}`}
        onClick={async () => {
          await api(`/api/permits/contractors/${c.id}/documents/${d.id}/supersede`, { method: 'PATCH' });
          await refresh('/api/permits/contractors');
        }}
      >
        {d.is_superseded ? 'Restore' : 'Supersede'}
      </button>
      <button
        type="button"
        className="btn sm danger"
        aria-label={`Remove document ${d.title || d.filename || ''}`}
        onClick={async () => {
          await api(`/api/permits/contractors/${c.id}/documents/${d.id}`, { method: 'DELETE' });
          showToast('Document removed', 'ok');
          await refresh('/api/permits/contractors');
        }}
      >
        ×
      </button>
    </div>
  );
}
