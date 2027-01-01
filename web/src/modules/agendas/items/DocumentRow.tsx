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
import Tag from '../../../core/Tag.jsx';
import { api, formatSize } from '../../../core/api.js';
import { InlineEditable } from '../../../core/InlineEditable.jsx';
import PdfComplianceButton from '../../../core/PdfComplianceButton.jsx';
import { announce } from '../../../core/announce.js';
import BusyButton from '../../../core/BusyButton.jsx';
import { holdFocus } from '../../../core/holdFocus.js';
import SelectThenApply from '../../../core/SelectThenApply.jsx';
import { ImageDescription, IMAGE_DOC_RE } from './ImageDescription.jsx';
import type { RefObject } from 'react';
import type { UserPayload } from '../../../core/types.js';
import type { Agenda, AgendaDoc, AgendaItem, UpdateAgenda } from '../types.js';
import type { AgendaDetailOut } from '../../../core/apiTypes/index.js';

interface DocumentRowProps {
  me?: UserPayload | null;
  agenda: Agenda;
  item: AgendaItem;
  d: AgendaDoc;
  docs: AgendaDoc[];
  docOverId: { id: number; pos: string } | null;
  setDocOverId: (over: { id: number; pos: string } | null) => void;
  dragDocRef: RefObject<{ itemId: number; docId: number } | null>;
  onAgendaUpdated: UpdateAgenda;
}

export default function DocumentRow({ me = null, agenda, item, d, docs, docOverId, setDocOverId, dragDocRef, onAgendaUpdated }: DocumentRowProps) {
  const liId = `doc-li-${d.id}`;
  return (
    <li
      id={liId}
      className={docOverId?.id === d.id ? (docOverId.pos === 'top' ? 'drag-over-top' : 'drag-over-bottom') : ''}
      onDragStart={(e) => {
        e.stopPropagation();
        dragDocRef.current = { itemId: item.id, docId: d.id };
        e.dataTransfer.effectAllowed = 'move';
        e.dataTransfer.setData('text/plain', `doc:${d.id}`);
        document.getElementById(liId)?.classList.add('dragging');
      }}
      onDragEnd={() => {
        const el = document.getElementById(liId);
        if (el) { el.draggable = false; el.classList.remove('dragging'); }
        dragDocRef.current = null;
        setDocOverId(null);
      }}
      onDragOver={(e) => {
        if (!dragDocRef.current || dragDocRef.current.docId === d.id) return;
        e.preventDefault();
        e.stopPropagation();
        const rect = e.currentTarget.getBoundingClientRect();
        setDocOverId({ id: d.id, pos: e.clientY - rect.top < rect.height / 2 ? 'top' : 'bottom' });
      }}
      onDragLeave={() => {
        if (docOverId?.id === d.id) setDocOverId(null);
      }}
      onDrop={async (e) => {
        if (!dragDocRef.current || dragDocRef.current.docId === d.id) return;
        e.preventDefault();
        e.stopPropagation();
        const { itemId: srcItemId, docId } = dragDocRef.current;
        const before = docOverId?.pos === 'top';
        setDocOverId(null);
        dragDocRef.current = null;
        const targetIdx = docs.findIndex(x => x.id === d.id);
        if (srcItemId === item.id) {
          const fromIdx = docs.findIndex(x => x.id === docId);
          let newPos = before ? targetIdx + 1 : targetIdx + 2;
          if (fromIdx < targetIdx) newPos -= 1;
          onAgendaUpdated(await api<AgendaDetailOut>(`/api/agendas/${agenda.id}/items/${item.id}/documents/${docId}`, {
            method: 'PATCH', body: JSON.stringify({ position: newPos }),
          }));
        } else {
          const newPos = before ? targetIdx + 1 : targetIdx + 2;
          onAgendaUpdated(await api<AgendaDetailOut>(`/api/agendas/${agenda.id}/items/${srcItemId}/documents/${docId}`, {
            method: 'PATCH', body: JSON.stringify({ target_item_id: item.id, position: newPos }),
          }));
        }
      }}
    >
      <div>
        <span
          className="drag-handle small-text gap-right"
          aria-hidden="true"
          title="Drag to reorder document"
          onMouseDown={() => { const el = document.getElementById(liId); if (el) el.draggable = true; }}
          onMouseUp={() => { const el = document.getElementById(liId); if (el) el.draggable = false; }}
          onMouseLeave={() => {
            const el = document.getElementById(liId);
            if (el && (!dragDocRef.current || dragDocRef.current.docId !== d.id)) el.draggable = false;
          }}
        >
          &#8942;&#8942;
        </span>
        <Tag fileType={d.doc_type}>{d.doc_type}</Tag>{' '}
        <InlineEditable
          value={d.title}
          required
          title={`Click to edit document title ${d.title}`}
          className="strong"
          onSave={async (next, was) => onAgendaUpdated(await api<AgendaDetailOut>(`/api/agendas/${agenda.id}/items/${item.id}/documents/${d.id}`, {
            method: 'PATCH', body: JSON.stringify({ title: next }), opened: { title: was },
          }))}
        />{' '}
        <span className="muted">({d.filename}, {formatSize(d.size_bytes)})</span>
        {d.needs_accessibility_fix && <> <Tag tone="warn">Needs accessibility fix</Tag></>}
        {d.has_web_version && <> <Tag tone="ok">Web version</Tag></>}
      </div>
      <div className="actions">
        <BusyButton
          type="button"
          className="btn sm"
          aria-label={`Move document "${d.title}" up`}
          data-focus-key={`doc-up-${d.id}`}
          unavailable={docs.findIndex(x => x.id === d.id) <= 0}
          onClick={async (e) => {
            const restore = holdFocus(e.currentTarget);
            const idx = docs.findIndex(x => x.id === d.id);
            onAgendaUpdated(await api<AgendaDetailOut>(`/api/agendas/${agenda.id}/items/${item.id}/documents/${d.id}`, {
              method: 'PATCH', body: JSON.stringify({ position: idx }),
            }));
            announce(`Document ${d.title} moved to position ${idx} of ${docs.length}`);
            restore();
          }}
        >
          &uarr;
        </BusyButton>
        <BusyButton
          type="button"
          className="btn sm"
          aria-label={`Move document "${d.title}" down`}
          data-focus-key={`doc-down-${d.id}`}
          unavailable={docs.findIndex(x => x.id === d.id) >= docs.length - 1}
          onClick={async (e) => {
            const restore = holdFocus(e.currentTarget);
            const idx = docs.findIndex(x => x.id === d.id);
            onAgendaUpdated(await api<AgendaDetailOut>(`/api/agendas/${agenda.id}/items/${item.id}/documents/${d.id}`, {
              method: 'PATCH', body: JSON.stringify({ position: idx + 2 }),
            }));
            announce(`Document ${d.title} moved to position ${idx + 2} of ${docs.length}`);
            restore();
          }}
        >
          &darr;
        </BusyButton>
        {(agenda.items || []).length > 1 && (
          <SelectThenApply
            className="btn sm input-sm"
            label={`Move document "${d.title}" to another agenda item`}
            action="Move"
            onApply={async (picked, select) => {
              const target = (agenda.items || []).find((x) => x.id === Number(picked));
              const restore = holdFocus(select);
              onAgendaUpdated(await api<AgendaDetailOut>(`/api/agendas/${agenda.id}/items/${item.id}/documents/${d.id}`, {
                method: 'PATCH',
                body: JSON.stringify({ target_item_id: Number(picked), position: (target?.documents?.length || 0) + 1 }),
              }));
              announce(`Moved document ${d.title} to ${target?.title}`);
              restore();
            }}
          >
            <option value="">Move to item…</option>
            {(agenda.items || []).filter((x) => x.id !== item.id).map((other) => (
              <option key={other.id} value={other.id}>
                {other.position}. {other.title}
              </option>
            ))}
          </SelectThenApply>
        )}
        <a className="btn sm" aria-label={`View PDF: ${d.title} (opens in new tab)`} href={`/api/agendas/${agenda.id}/documents/${d.id}/pdf`} target="_blank" rel="noreferrer">View PDF<span className="sr-only"> (opens in new tab)</span></a>
        <PdfComplianceButton me={me} url={`/api/agendas/${agenda.id}/documents/${d.id}/compliance`} title={d.title || d.filename} label="Check PDF" />
        {d.needs_accessibility_fix && (
          <a className="btn sm" aria-label={`Fix accessibility: ${d.title}`} href="/app/pdf-accessibility">Fix Accessibility</a>
        )}
        {d.doc_type !== 'PDF' && (
          <a className="btn sm" aria-label={`Original: ${d.title} (opens in new tab)`} href={`/api/agendas/${agenda.id}/documents/${d.id}/download`} target="_blank" rel="noreferrer">Original<span className="sr-only"> (opens in new tab)</span></a>
        )}
        <button
          type="button"
          className="btn sm danger"
          aria-label={`Remove document ${d.title}`}
          data-focus-group={`doc-remove-${item.id}`}
          onClick={async (e) => {
            const restore = holdFocus(e.currentTarget);
            onAgendaUpdated(await api<AgendaDetailOut>(`/api/agendas/${agenda.id}/items/${item.id}/documents/${d.id}`, { method: 'DELETE' }));
            announce(`Removed document ${d.title}`);
            restore();
          }}
        >
          Remove
        </button>
      </div>
      {IMAGE_DOC_RE.test(d.filename || '') && (
        <ImageDescription
          doc={d}
          url={`/api/agendas/${agenda.id}/items/${item.id}/documents/${d.id}`}
          onSaved={onAgendaUpdated}
        />
      )}
    </li>
  );
}
