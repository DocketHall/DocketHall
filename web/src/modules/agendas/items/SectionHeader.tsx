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

import React, { useState } from 'react';
import ActionMenu from '../../../core/ActionMenu.jsx';
import { api } from '../../../core/api.js';
import { announce } from '../../../core/announce.js';
import BusyButton from '../../../core/BusyButton.jsx';
import { holdFocus } from '../../../core/holdFocus.js';
import { isAgendaFinalized } from '../backlog/agendaRules.js';
import TransferSelect from './TransferSelect.jsx';
import type { Dispatch, RefObject, SetStateAction } from 'react';
import type { Agenda, AgendaItem, AgendaSummary, UpdateAgenda } from '../types.js';
import { counted } from '../../../core/words.js';
import type { AgendaDetailOut } from '../../../core/apiTypes/index.js';

interface SectionHeaderProps {
  agenda: Agenda;
  group: { section: string; items: AgendaItem[] };
  groups: { section: string; items: AgendaItem[] }[];
  gIdx: number;
  grpId: string;
  secKey: string;
  isSecCollapsed: boolean;
  otherAgendas: AgendaSummary[];
  secHeaderDropIdx: number | null;
  setSecHeaderDropIdx: (idx: number | null) => void;
  setCollapsedSections: Dispatch<SetStateAction<Set<string>>>;
  dragItemRef: RefObject<number | null>;
  dragSectionRef: RefObject<number | null>;
  onAgendaUpdated: UpdateAgenda;
  onNavigate: (hash: string) => void;
}

/** A named section's bar: drop target for items, reorder controls, and move or copy. */
export default function SectionHeader({
  agenda, group, groups, gIdx, grpId, secKey, isSecCollapsed, otherAgendas,
  secHeaderDropIdx, setSecHeaderDropIdx, setCollapsedSections,
  dragItemRef, dragSectionRef, onAgendaUpdated, onNavigate,
}: SectionHeaderProps) {
  const final = isAgendaFinalized(agenda);
  const [moving, setMoving] = useState(false);
  return (
    <div
      className="between"
      style={{
        margin: '1.1rem 0 .5rem',
        padding: '.35rem .5rem',
        background: secHeaderDropIdx === gIdx ? 'var(--cd-blue-100)' : 'var(--cd-indigo-50)',
        borderLeft: '4px solid var(--cd-blue-700)',
        borderRadius: '4px',
      }}
      onDragOver={final ? undefined : (e) => {
        if (dragItemRef.current === null) return;
        e.preventDefault();
        e.dataTransfer.dropEffect = 'move';
        setSecHeaderDropIdx(gIdx);
      }}
      onDragLeave={final ? undefined : () => { if (secHeaderDropIdx === gIdx) setSecHeaderDropIdx(null); }}
      onDrop={final ? undefined : async (e) => {
        if (dragItemRef.current === null) return;
        e.preventDefault();
        e.stopPropagation();
        setSecHeaderDropIdx(null);
        const draggedId = dragItemRef.current;
        const fromIdx = agenda.items.findIndex(x => x.id === draggedId);
        const firstId = group.items[0].id;
        const targetIdx = agenda.items.findIndex(x => x.id === firstId);
        let newPos = targetIdx + 1;
        if (fromIdx < targetIdx) newPos -= 1;
        dragItemRef.current = null;
        onAgendaUpdated(await api<AgendaDetailOut>(`/api/agendas/${agenda.id}/items/${draggedId}`, {
          method: 'PATCH',
          body: JSON.stringify({ position: newPos, section: group.section }),
        }));
      }}
    >
      <div className="icon-row">
        {!final && (
          <>
        <span
          className="drag-handle"
          aria-hidden="true"
          title="Drag to reorder section"
          onMouseDown={() => { const el = document.getElementById(grpId); if (el) el.draggable = true; }}
          onMouseUp={() => { const el = document.getElementById(grpId); if (el) el.draggable = false; }}
          onMouseLeave={() => {
            const el = document.getElementById(grpId);
            if (el && dragSectionRef.current !== gIdx) el.draggable = false;
          }}
        >
          &#8942;&#8942;
        </span>
        <BusyButton
          type="button"
          className="btn sm agd-tiny-btn"
          title="Move section up"
          aria-label={`Move section "${group.section}" up`}
          data-focus-key={`section-up-${group.section}`}
          unavailable={gIdx <= 0}
          onClick={async (e) => {
            const restore = holdFocus(e.currentTarget);
            const reordered = [...groups];
            const [moved] = reordered.splice(gIdx, 1);
            reordered.splice(gIdx - 1, 0, moved);
            const orderedIds = reordered.flatMap(g => g.items.map(it => it.id));
            onAgendaUpdated(await api<AgendaDetailOut>(`/api/agendas/${agenda.id}/items/reorder`, {
              method: 'POST', body: JSON.stringify({ item_ids: orderedIds }),
            }));
            announce(`Section ${group.section} moved to position ${gIdx + 1 - 1} of ${groups.length}`);
            restore();
          }}
        >
          &uarr;
        </BusyButton>
        <BusyButton
          type="button"
          className="btn sm agd-tiny-btn"
          title="Move section down"
          aria-label={`Move section "${group.section}" down`}
          data-focus-key={`section-down-${group.section}`}
          unavailable={gIdx >= groups.length - 1}
          onClick={async (e) => {
            const restore = holdFocus(e.currentTarget);
            const reordered = [...groups];
            const [moved] = reordered.splice(gIdx, 1);
            reordered.splice(gIdx + 1, 0, moved);
            const orderedIds = reordered.flatMap(g => g.items.map(it => it.id));
            onAgendaUpdated(await api<AgendaDetailOut>(`/api/agendas/${agenda.id}/items/reorder`, {
              method: 'POST', body: JSON.stringify({ item_ids: orderedIds }),
            }));
            announce(`Section ${group.section} moved to position ${gIdx + 1 + 1} of ${groups.length}`);
            restore();
          }}
        >
          &darr;
        </BusyButton>
          </>
        )}
        <button
          type="button"
          className="btn sm agd-tiny-btn"
          title={isSecCollapsed ? 'Expand section' : 'Collapse section'}
          aria-label={isSecCollapsed ? `Expand section "${group.section}"` : `Collapse section "${group.section}"`}
          aria-expanded={!isSecCollapsed}
          onClick={() => {
            setCollapsedSections(prev => {
              const next = new Set(prev);
              if (next.has(secKey)) next.delete(secKey);
              else next.add(secKey);
              return next;
            });
          }}
        >
          <span aria-hidden="true">{isSecCollapsed ? '▸' : '▾'}</span>
        </button>
        <div className="kicker text-link">
          <h2 className="plain-heading">{group.section}</h2>
        </div>
        <span className="muted small-text">
          ({counted(group.items.length, 'item')})
        </span>
      </div>

      <div className="actions">
      {moving && (
      <TransferSelect
        otherAgendas={otherAgendas}
        className="section-move-select"
        placeholder="Move/Copy Section…"
        ariaLabel={`Move or copy section to another agenda: ${group.section}`}
        subjectLabel={`section "${group.section}" (${counted(groups.reduce((n, g) => (g.section === group.section ? n + g.items.length : n), 0), 'item')})`}
        onNavigate={onNavigate}
        copyOnly={final}
        onTransfer={async (targetId, copy) => {
          onAgendaUpdated(await api<AgendaDetailOut>(`/api/agendas/${agenda.id}/sections/move`, {
            method: 'POST',
            body: JSON.stringify({ section: group.section, target_agenda_id: targetId, copy }),
          }));
          setMoving(false);
        }}
      />
      )}
      <ActionMenu
        label={`More actions for section ${group.section}`}
        items={[{
          label: final ? 'Copy Section to Another Agenda…' : 'Move or Copy Section…',
          ariaLabel: `${final ? 'Copy Section to Another Agenda' : 'Move or Copy Section'}: ${group.section}`,
          hidden: !otherAgendas.length || moving,
          onClick: () => setMoving(true),
        }]}
      />
      </div>
    </div>
  );
}
