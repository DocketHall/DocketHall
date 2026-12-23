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
import { announce } from '../../../core/announce.js';
import BusyButton from '../../../core/BusyButton.jsx';
import { holdFocus } from '../../../core/holdFocus.js';
import TransferSelect from './TransferSelect.jsx';

/** A named section's bar: drop target for items, reorder controls, and move or copy. */
export default function SectionHeader({
  agenda, group, groups, gIdx, grpId, secKey, isSecCollapsed, otherAgendas,
  secHeaderDropIdx, setSecHeaderDropIdx, setCollapsedSections,
  dragItemRef, dragSectionRef, onAgendaUpdated, onNavigate,
}) {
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
      onDragOver={(e) => {
        if (dragItemRef.current === null) return;
        e.preventDefault();
        e.dataTransfer.dropEffect = 'move';
        setSecHeaderDropIdx(gIdx);
      }}
      onDragLeave={() => { if (secHeaderDropIdx === gIdx) setSecHeaderDropIdx(null); }}
      onDrop={async (e) => {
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
        onAgendaUpdated(await api(`/api/agendas/${agenda.id}/items/${draggedId}`, {
          method: 'PATCH',
          body: JSON.stringify({ position: newPos, section: group.section }),
        }));
      }}
    >
      <div style={{ display: 'flex', alignItems: 'center', gap: '.45rem' }}>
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
          className="btn sm"
          style={{ minWidth: 24, minHeight: 24, padding: '.2rem .45rem', lineHeight: 1.1 }}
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
            onAgendaUpdated(await api(`/api/agendas/${agenda.id}/items/reorder`, {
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
          className="btn sm"
          style={{ minWidth: 24, minHeight: 24, padding: '.2rem .45rem', lineHeight: 1.1 }}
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
            onAgendaUpdated(await api(`/api/agendas/${agenda.id}/items/reorder`, {
              method: 'POST', body: JSON.stringify({ item_ids: orderedIds }),
            }));
            announce(`Section ${group.section} moved to position ${gIdx + 1 + 1} of ${groups.length}`);
            restore();
          }}
        >
          &darr;
        </BusyButton>
        <button
          type="button"
          className="btn sm"
          style={{ minWidth: 24, minHeight: 24, padding: '.2rem .45rem', lineHeight: 1.1 }}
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
        <span style={{ fontWeight: 700, fontSize: '.92rem', textTransform: 'uppercase', letterSpacing: '.04em', color: 'var(--cd-blue-900)' }}>
          {group.section}
        </span>
        <span className="muted" style={{ fontSize: '.82rem' }}>
          ({group.items.length} {group.items.length === 1 ? 'item' : 'items'})
        </span>
      </div>

      <TransferSelect
        otherAgendas={otherAgendas}
        className="section-move-select"
        placeholder="Move/Copy Section…"
        ariaLabel={`Move or copy section to another agenda: ${group.section}`}
        subjectLabel={`section "${group.section}" (${groups.reduce((n, g) => (g.section === group.section ? n + g.items.length : n), 0)} item(s))`}
        onNavigate={onNavigate}
        onTransfer={async (targetId, copy) => {
          onAgendaUpdated(await api(`/api/agendas/${agenda.id}/sections/move`, {
            method: 'POST',
            body: JSON.stringify({ section: group.section, target_agenda_id: targetId, copy }),
          }));
        }}
      />
    </div>
  );
}
