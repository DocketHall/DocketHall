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
import { api } from '../../../core/api.js';
import { InlineEditable } from '../../../core/InlineEditable.jsx';
import { useToast } from '../../../core/toast.jsx';
import BacklogItemActions from './BacklogItemActions.jsx';
import BacklogItemDocs from './BacklogItemDocs.jsx';
import BacklogItemHeading from './BacklogItemHeading.jsx';

export default function BacklogItemCard({
  it, today, agendas, dragOverId, setDragOverId, uploadDoc, loadAll, onAgendasChanged, onNavigate,
}) {
  const showToast = useToast();
  const isDone = it.todo_status === 'done';
  const isDue = !isDone && ((it.target_date && it.target_date <= today) || it.recurrence === 'every_agenda');
  const docs = Array.isArray(it.documents) ? it.documents : [];
  return (
    <div
      className={`item-card${dragOverId === it.id ? ' file-drag-over' : ''}`}
      style={{ opacity: isDone ? 0.72 : 1, marginBottom: 0 }}
      onDragOver={(e) => {
        if (Array.from(e.dataTransfer?.types || []).includes('Files')) {
          e.preventDefault();
          setDragOverId(it.id);
        }
      }}
      onDragLeave={() => { if (dragOverId === it.id) setDragOverId(null); }}
      onDrop={async (e) => {
        if (e.dataTransfer?.files?.length) {
          e.preventDefault();
          setDragOverId(null);
          for (const f of Array.from(e.dataTransfer.files)) {
            try { await uploadDoc(it.id, f); } catch (err) { showToast(`"${f.name}" was not uploaded: ${err.message}`, 'error'); }
          }
        }
      }}
    >
      <div className="between" style={{ alignItems: 'flex-start', marginBottom: '.4rem' }}>
        <BacklogItemHeading it={it} isDone={isDone} isDue={isDue} loadAll={loadAll} onAgendasChanged={onAgendasChanged} />
        <BacklogItemActions
          it={it}
          isDone={isDone}
          agendas={agendas}
          loadAll={loadAll}
          onAgendasChanged={onAgendasChanged}
          onNavigate={onNavigate}
        />
      </div>

      <InlineEditable
        as="div"
        multiline
        value={it.description || ''}
        placeholder="Add description or follow-up notes…"
        title={`Click to edit description of ${it.title}`}
        className="muted"
        style={{ fontSize: '.88rem', marginBottom: '.45rem' }}
        onSave={async (next) => {
          await api(`/api/agendas/backlog/${it.id}`, { method: 'PATCH', body: JSON.stringify({ description: next }) });
          await loadAll();
        }}
      />

      {docs.length > 0 && <BacklogItemDocs it={it} docs={docs} loadAll={loadAll} onAgendasChanged={onAgendasChanged} />}

      <div className="drop-zone">
        Drag &amp; drop files here or{' '}
        <label style={{ color: 'var(--cd-blue-700)', cursor: 'pointer', textDecoration: 'underline' }}>
          browse
          <input
            type="file"
            className="sr-only"
            aria-label={`Browse files for ${it.title}`}
            onChange={async (e) => {
              const f = e.target.files?.[0];
              if (f) {
                try { await uploadDoc(it.id, f); } catch (err) { showToast(`"${f.name}" was not uploaded: ${err.message}`, 'error'); }
              }
              e.target.value = '';
            }}
          />
        </label>
      </div>
    </div>
  );
}
