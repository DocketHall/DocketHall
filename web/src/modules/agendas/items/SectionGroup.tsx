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
import { isAgendaFinalized } from '../backlog/agendaRules.js';
import ItemCard from './ItemCard.jsx';
import SectionHeader from './SectionHeader.jsx';
import type { ComponentProps, Dispatch, SetStateAction } from 'react';
import type { UserPayload } from '../../../core/types.js';
import type { AgendaItem } from '../types.js';
import type { AgendaDetailOut } from '../../../core/apiTypes/index.js';

type CardProps = ComponentProps<typeof ItemCard>;
type HeaderProps = ComponentProps<typeof SectionHeader>;

interface OwnProps extends
  Pick<CardProps, 'agenda' | 'otherAgendas' | 'onAgendaUpdated' | 'onNavigate' | 'onOpenTodoModal' | 'dragItemRef' | 'dragDocRef' | 'dragSectionRef'>,
  Pick<HeaderProps, 'secHeaderDropIdx' | 'setSecHeaderDropIdx' | 'setCollapsedSections'> {
  me?: UserPayload | null;
  groups: { section: string; items: AgendaItem[] }[];
  group: { section: string; items: AgendaItem[] };
  gIdx: number;
  collapsedItems: Set<number>;
  setCollapsedItems: Dispatch<SetStateAction<Set<number>>>;
  collapsedSections: Set<string>;
  secOverIdx: { idx: number; pos: string } | null;
  setSecOverIdx: (over: { idx: number; pos: string } | null) => void;
}

export default function SectionGroup({
  me = null, agenda, group, groups, gIdx, otherAgendas, onAgendaUpdated, onNavigate, onOpenTodoModal,
  collapsedItems, setCollapsedItems, collapsedSections, setCollapsedSections,
  secOverIdx, setSecOverIdx, secHeaderDropIdx, setSecHeaderDropIdx,
  dragItemRef, dragDocRef, dragSectionRef,
}: OwnProps) {
  const secKey = group.section ? `${agenda.id}:${group.section}` : '';
  const isSecCollapsed = !!(secKey && collapsedSections.has(secKey));
  const grpId = `sec-group-${gIdx}`;
  const final = isAgendaFinalized(agenda);
  return (
    <div
      id={grpId}
      className={`section-group${secOverIdx?.idx === gIdx ? (secOverIdx.pos === 'top' ? ' drag-over-top' : ' drag-over-bottom') : ''}`}
      onDragStart={final ? undefined : (e) => {
        if (dragItemRef.current !== null || dragDocRef.current !== null) return;
        dragSectionRef.current = gIdx;
        e.dataTransfer.effectAllowed = 'move';
        e.dataTransfer.setData('text/plain', `section:${gIdx}`);
        document.getElementById(grpId)?.classList.add('dragging');
      }}
      onDragEnd={final ? undefined : () => {
        const el = document.getElementById(grpId);
        if (el) { el.draggable = false; el.classList.remove('dragging'); }
        dragSectionRef.current = null;
        setSecOverIdx(null);
      }}
      onDragOver={final ? undefined : (e) => {
        if (dragSectionRef.current === null || dragSectionRef.current === gIdx) return;
        e.preventDefault();
        e.dataTransfer.dropEffect = 'move';
        const rect = e.currentTarget.getBoundingClientRect();
        setSecOverIdx({ idx: gIdx, pos: e.clientY - rect.top < rect.height / 2 ? 'top' : 'bottom' });
      }}
      onDragLeave={final ? undefined : (e) => {
        if (!e.currentTarget.contains(e.relatedTarget as Node) && secOverIdx?.idx === gIdx) setSecOverIdx(null);
      }}
      onDrop={final ? undefined : async (e) => {
        if (dragSectionRef.current === null || dragSectionRef.current === gIdx) return;
        e.preventDefault();
        e.stopPropagation();
        const fromIdx = dragSectionRef.current;
        const before = secOverIdx?.pos === 'top';
        dragSectionRef.current = null;
        setSecOverIdx(null);
        const reordered = [...groups];
        const [moved] = reordered.splice(fromIdx, 1);
        let insertAt = before ? gIdx : gIdx + 1;
        if (fromIdx < gIdx) insertAt -= 1;
        reordered.splice(insertAt, 0, moved);
        const orderedIds = reordered.flatMap(g => g.items.map(it => it.id));
        onAgendaUpdated(await api<AgendaDetailOut>(`/api/agendas/${agenda.id}/items/reorder`, {
          method: 'POST', body: JSON.stringify({ item_ids: orderedIds }),
        }));
      }}
    >
      {group.section && (
        <SectionHeader
          agenda={agenda}
          group={group}
          groups={groups}
          gIdx={gIdx}
          grpId={grpId}
          secKey={secKey}
          isSecCollapsed={isSecCollapsed}
          otherAgendas={otherAgendas}
          secHeaderDropIdx={secHeaderDropIdx}
          setSecHeaderDropIdx={setSecHeaderDropIdx}
          setCollapsedSections={setCollapsedSections}
          dragItemRef={dragItemRef}
          dragSectionRef={dragSectionRef}
          onAgendaUpdated={onAgendaUpdated}
          onNavigate={onNavigate}
        />
      )}

      {!isSecCollapsed && group.items.map(item => (
        <ItemCard
          me={me}
          key={item.id}
          agenda={agenda}
          item={item}
          otherAgendas={otherAgendas}
          collapsed={collapsedItems.has(item.id)}
          onToggleCollapse={() => {
            setCollapsedItems(prev => {
              const next = new Set(prev);
              if (next.has(item.id)) next.delete(item.id);
              else next.add(item.id);
              return next;
            });
          }}
          onAgendaUpdated={onAgendaUpdated}
          onNavigate={onNavigate}
          onOpenTodoModal={onOpenTodoModal}
          dragItemRef={dragItemRef}
          dragDocRef={dragDocRef}
          dragSectionRef={dragSectionRef}
        />
      ))}
    </div>
  );
}
