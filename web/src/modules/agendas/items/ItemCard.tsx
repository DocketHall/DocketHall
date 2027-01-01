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

import React, { useRef, useState } from 'react';
import { api } from '../../../core/api.js';
import { isAgendaFinalized } from '../backlog/agendaRules.js';
import DocumentRow from './DocumentRow.jsx';
import ItemActions from './ItemActions.jsx';
import ItemAttachments from './ItemAttachments.jsx';
import ItemHeading from './ItemHeading.jsx';
import useItemUpload from './useItemUpload.js';
import type { RefObject } from 'react';
import type { UserPayload } from '../../../core/types.js';
import type { Agenda, AgendaItem, AgendaSummary, TodoContext, UpdateAgenda } from '../types.js';
import { useFileCheck } from '../../../core/uploadKinds.js';
import type { AgendaDetailOut } from '../../../core/apiTypes/index.js';

interface ItemCardProps {
  me?: UserPayload | null;
  agenda: Agenda;
  item: AgendaItem;
  otherAgendas: AgendaSummary[];
  collapsed: boolean;
  onToggleCollapse: () => void;
  onAgendaUpdated: UpdateAgenda;
  onNavigate: (hash: string) => void;
  onOpenTodoModal: (context: TodoContext) => void;
  dragItemRef: RefObject<number | null>;
  dragDocRef: RefObject<{ itemId: number; docId: number } | null>;
  dragSectionRef: RefObject<number | null>;
}

export default function ItemCard({
  me = null,
  agenda,
  item,
  otherAgendas,
  collapsed,
  onToggleCollapse,
  onAgendaUpdated,
  onNavigate,
  onOpenTodoModal,
  dragItemRef,
  dragDocRef,
  dragSectionRef,
}: ItemCardProps) {
  const [dragPos, setDragPos] = useState<string | null>(null); // 'top' | 'bottom' | null
  const [fileDragOver, setFileDragOver] = useState(false);
  const [docOverId, setDocOverId] = useState<{ id: number; pos: string } | null>(null); // { id, pos }
  const cardRef = useRef<HTMLDivElement>(null);
  const fitFiles = useFileCheck('agenda_file');
  const upload = useItemUpload({ agenda, item, onAgendaUpdated });
  const [dropError, setDropError] = useState<unknown>(null);

  const docs = item.documents || [];
  // Nothing can be moved or added here, so there is nothing to drop either.
  const fixed = isAgendaFinalized(agenda) && !item.added_late;

  return (
    <div
      ref={cardRef}
      id={`agenda-item-${item.id}`}
      className={`item-card${dragPos === 'top' ? ' drag-over-top' : ''}${dragPos === 'bottom' ? ' drag-over-bottom' : ''}${fileDragOver ? ' file-drag-over' : ''}`}
      onDragStart={fixed ? undefined : (e) => {
        if (dragDocRef.current !== null || dragSectionRef.current !== null) return;
        dragItemRef.current = item.id;
        e.dataTransfer.effectAllowed = 'move';
        e.dataTransfer.setData('text/plain', String(item.id));
        cardRef.current?.classList.add('dragging');
      }}
      onDragEnd={fixed ? undefined : () => {
        if (cardRef.current) cardRef.current.draggable = false;
        cardRef.current?.classList.remove('dragging');
        dragItemRef.current = null;
        setDragPos(null);
      }}
      onDragOver={fixed ? undefined : (e) => {
        if (e.dataTransfer?.types && Array.from(e.dataTransfer.types).includes('Files')) {
          if (dragItemRef.current === null && dragDocRef.current === null) {
            e.preventDefault();
            e.dataTransfer.dropEffect = 'copy';
            setFileDragOver(true);
            return;
          }
        }
        if (dragDocRef.current && dragDocRef.current.itemId !== item.id) {
          e.preventDefault();
          e.dataTransfer.dropEffect = 'move';
          return;
        }
        if (dragItemRef.current === null || dragItemRef.current === item.id) return;
        e.preventDefault();
        e.dataTransfer.dropEffect = 'move';
        const rect = cardRef.current!.getBoundingClientRect(); // the card is what was dragged over
        setDragPos(e.clientY - rect.top < rect.height / 2 ? 'top' : 'bottom');
      }}
      onDragLeave={fixed ? undefined : (e) => {
        if (!cardRef.current?.contains(e.relatedTarget as Node | null)) {
          setDragPos(null);
          setFileDragOver(false);
        }
      }}
      onDrop={fixed ? undefined : async (e) => {
        if (e.dataTransfer?.files?.length && dragItemRef.current === null && dragDocRef.current === null) {
          e.preventDefault();
          e.stopPropagation();
          setFileDragOver(false);
          const files = fitFiles(e.dataTransfer.files);
          if (upload.uploading) return;
          setDropError(null);
          await upload.upload(files).catch(setDropError);
          return;
        }
        if (dragSectionRef.current !== null) return;
        if (dragDocRef.current && dragDocRef.current.itemId !== item.id) {
          e.preventDefault();
          e.stopPropagation();
          const { itemId: srcItemId, docId } = dragDocRef.current;
          dragDocRef.current = null;
          onAgendaUpdated(await api<AgendaDetailOut>(`/api/agendas/${agenda.id}/items/${srcItemId}/documents/${docId}`, {
            method: 'PATCH',
            body: JSON.stringify({ target_item_id: item.id, position: docs.length + 1 }),
          }));
          return;
        }
        if (dragItemRef.current === null || dragItemRef.current === item.id) return;
        e.preventDefault();
        e.stopPropagation();
        const draggedId = dragItemRef.current;
        const fromIdx = agenda.items.findIndex(x => x.id === draggedId);
        const targetIdx = agenda.items.findIndex(x => x.id === item.id);
        const before = dragPos === 'top';
        setDragPos(null);
        dragItemRef.current = null;
        if (fromIdx < 0 || targetIdx < 0) return;
        let newPos = before ? targetIdx + 1 : targetIdx + 2;
        if (fromIdx < targetIdx) newPos -= 1;
        onAgendaUpdated(await api<AgendaDetailOut>(`/api/agendas/${agenda.id}/items/${draggedId}`, {
          method: 'PATCH',
          body: JSON.stringify({ position: newPos, section: item.section || '' }),
        }));
      }}
    >
      <div className="head-row wraps" style={collapsed ? { marginBottom: 0 } : undefined}>
        <ItemHeading
          agenda={agenda}
          item={item}
          docs={docs}
          collapsed={collapsed}
          onToggleCollapse={onToggleCollapse}
          onAgendaUpdated={onAgendaUpdated}
          cardRef={cardRef}
          dragItemRef={dragItemRef}
        />

        {!collapsed && (
          <ItemActions
            agenda={agenda}
            item={item}
            otherAgendas={otherAgendas}
            onAgendaUpdated={onAgendaUpdated}
            onNavigate={onNavigate}
            onOpenTodoModal={onOpenTodoModal}
          />
        )}
      </div>

      {!collapsed && (
        <>
          <ul className="doc-list">
            {docs.map(d => (
              <DocumentRow
                me={me}
                key={d.id}
                agenda={agenda}
                item={item}
                d={d}
                docs={docs}
                docOverId={docOverId}
                setDocOverId={setDocOverId}
                dragDocRef={dragDocRef}
                onAgendaUpdated={onAgendaUpdated}
              />
            ))}
          </ul>

          <ItemAttachments agenda={agenda} item={item} upload={upload} dropError={dropError} onAgendaUpdated={onAgendaUpdated} />
        </>
      )}
    </div>
  );
}
