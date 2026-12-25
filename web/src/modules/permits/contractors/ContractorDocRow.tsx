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

import { confirmAction } from '../../../core/ConfirmDialog.jsx';
import { api } from '../../../core/api.js';
import FileCheckNote from '../../../core/FileCheckNote.jsx';
import type { Contractor, ContractorDocument, ShowToast } from '../detailTypes.js';

export default function ContractorDocRow({ c, d, load, showToast }: {
  c: Contractor; d: ContractorDocument; load: () => Promise<unknown>; showToast: ShowToast;
}) {
  return (
    <div
      key={d.id}
      style={{
        display: 'flex',
        alignItems: 'center',
        gap: '.3rem',
        flexWrap: 'wrap',
        opacity: d.is_superseded ? 0.6 : 1,
      }}
    >
      <span className="badge text">{d.doc_category || 'Certificate of Insurance'}</span>
      <span className="badge neutral">v{d.revision_round || 1}</span>
      {d.is_superseded && <span className="badge disabled">Superseded</span>}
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
          await load();
        }}
      >
        {d.is_superseded ? 'Restore' : 'Supersede'}
      </button>
      <button
        type="button"
        className="btn sm danger"
        aria-label={`Remove document ${d.title || d.filename || ''}`}
        onClick={async () => {
          if (!(await confirmAction({ message: `Remove "${d.filename || d.title || 'this document'}" from ${c.business_name}? The file is deleted permanently.`, confirmLabel: 'Remove', danger: true }))) return;
          await api(`/api/permits/contractors/${c.id}/documents/${d.id}`, { method: 'DELETE' });
          showToast('Document removed', 'ok');
          await load();
        }}
      >
        ×
      </button>
    </div>
  );
}
