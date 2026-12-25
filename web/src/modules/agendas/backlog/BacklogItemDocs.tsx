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
import { confirmAction } from '../../../core/ConfirmDialog.jsx';
import { api, formatSize } from '../../../core/api.js';
import { announce } from '../../../core/announce.js';
import { holdFocus } from '../../../core/holdFocus.js';
import type { AgendaDoc, BacklogItem } from '../types.js';

interface BacklogItemDocsProps {
  it: BacklogItem;
  docs: AgendaDoc[];
  loadAll: () => Promise<void>;
  onAgendasChanged?: () => void;
}

export default function BacklogItemDocs({ it, docs, loadAll, onAgendasChanged }: BacklogItemDocsProps) {
  return (
    <ul className="doc-list">
      {docs.map(d => (
        <li key={d.id}>
          <span>
            <span className={`badge ${String(d.doc_type || '').toLowerCase()}`}>{d.doc_type}</span>{' '}
            {d.title} <span className="muted">({formatSize(d.size_bytes)})</span>
          </span>
          <div className="actions">
            <a className="btn sm" aria-label={`Download ${d.title} (opens in new tab)`} href={`/api/agendas/backlog/documents/${d.id}/download`} target="_blank" rel="noreferrer">Download<span className="sr-only"> (opens in new tab)</span></a>
            <button
              type="button"
              className="btn sm danger"
              aria-label={`Remove document ${d.title}`}
              data-focus-group={`backlog-doc-${it.id}`}
              onClick={async (e) => {
                const restore = holdFocus(e.currentTarget);
                if (!(await confirmAction({ message: `Remove document "${d.title}"? The file cannot be recovered.`, confirmLabel: 'Remove', danger: true }))) return;
                await api(`/api/agendas/backlog/${it.id}/documents/${d.id}`, { method: 'DELETE' });
                await loadAll();
                onAgendasChanged?.();
                announce(`Removed document ${d.title}`);
                restore();
              }}
            >
              Remove
            </button>
          </div>
        </li>
      ))}
    </ul>
  );
}
