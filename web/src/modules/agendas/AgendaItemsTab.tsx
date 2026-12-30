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

import React, { useMemo, useRef, useState } from 'react';
import { CreateTodoModal, isAgendaFinalized } from './BacklogPage.jsx';
import AddItemCard from './items/AddItemCard.jsx';
import { meetingIsOver } from './postBy.js';
import { useViewFocus } from '../../core/useViewFocus.js';
import SectionGroup from './items/SectionGroup.jsx';
import type { UserPayload } from '../../core/types.js';
import type { Agenda, AgendaItem, AgendaSummary, TodoContext, UpdateAgenda } from './types.js';

interface AgendaItemsTabProps {
  me?: UserPayload | null;
  agenda: Agenda;
  agendasList: AgendaSummary[];
  configuredBodies: string[];
  configuredSections: string[];
  onAgendaUpdated: UpdateAgenda;
  onNavigate: (hash: string) => void;
  onOpenImportDialog: () => void;
  onRefreshAgenda: () => Promise<void>;
}

export default function AgendaItemsTab({
  me = null,
  agenda,
  agendasList,
  configuredBodies,
  configuredSections,
  onAgendaUpdated,
  onNavigate,
  onOpenImportDialog,
  onRefreshAgenda,
}: AgendaItemsTabProps) {
  const [collapsedItems, setCollapsedItems] = useState(() => new Set<number>());
  const [collapsedSections, setCollapsedSections] = useState(() => new Set<string>());
  const [todoModalCtx, setTodoModalCtx] = useState<TodoContext | null>(null);
  const [secOverIdx, setSecOverIdx] = useState<{ idx: number; pos: string } | null>(null); // { idx, pos }
  const [secHeaderDropIdx, setSecHeaderDropIdx] = useState<number | null>(null);

  const [addingLate, setAddingLate] = useState(false);
  const lateHeadingRef = useViewFocus(addingLate && 'late');

  const dragItemRef = useRef<number | null>(null);
  const dragDocRef = useRef<{ itemId: number; docId: number } | null>(null);
  const dragSectionRef = useRef<number | null>(null);

  const otherAgendas = useMemo(
    () => (agendasList || []).filter(a => a.id !== agenda.id && !isAgendaFinalized(a)),
    [agendasList, agenda.id],
  );

  const groups = useMemo(() => {
    const res: { section: string; items: AgendaItem[] }[] = [];
    for (const item of agenda.items || []) {
      const secName = (item.section || '').trim();
      if (secName && res.length && res[res.length - 1].section === secName) {
        res[res.length - 1].items.push(item);
      } else {
        res.push({ section: secName, items: [item] });
      }
    }
    return res;
  }, [agenda.items]);

  return (
    <div id="agenda-edit-pane">
      <datalist id="agenda-sections-datalist">
        {(configuredSections || []).map(s => <option key={s} value={s} />)}
      </datalist>

      {isAgendaFinalized(agenda) ? (
        <>
          <div className="card">
            <p className="flush muted">
              This agenda is published. You can correct wording, which marks the agenda as amended, but items cannot be removed or put in another order.
            </p>
            {!agenda.cancelled_at && !meetingIsOver(agenda) && !addingLate && (
              <button type="button" className="btn gap-above-sm" onClick={() => setAddingLate(true)}>Add a Late Item</button>
            )}
          </div>
          {addingLate && <AddItemCard late headingRef={lateHeadingRef} agenda={agenda} onAgendaUpdated={(next) => { onAgendaUpdated(next); setAddingLate(false); }} />}
        </>
      ) : (
        <AddItemCard agenda={agenda} onAgendaUpdated={onAgendaUpdated} onOpenImportDialog={onOpenImportDialog} />
      )}

      {agenda.items?.length > 0 && (
      <div className="between gap-below">
        <h2 className="flush">Items</h2>
        <div className="actions">
          <button
            type="button"
            className="btn sm"
            onClick={() => {
              const nextItems = new Set(collapsedItems);
              const nextSecs = new Set(collapsedSections);
              for (const it of agenda.items || []) {
                nextItems.add(it.id);
                const s = (it.section || '').trim();
                if (s) nextSecs.add(`${agenda.id}:${s}`);
              }
              setCollapsedItems(nextItems);
              setCollapsedSections(nextSecs);
            }}
          >
            Collapse All
          </button>
          <button
            type="button"
            className="btn sm"
            onClick={() => {
              const nextItems = new Set(collapsedItems);
              const nextSecs = new Set(collapsedSections);
              for (const it of agenda.items || []) {
                nextItems.delete(it.id);
                const s = (it.section || '').trim();
                if (s) nextSecs.delete(`${agenda.id}:${s}`);
              }
              setCollapsedItems(nextItems);
              setCollapsedSections(nextSecs);
            }}
          >
            Expand All
          </button>
        </div>
      </div>
      )}

      {!agenda.items?.length ? (
        <div className="card muted">No agenda items yet. Add the first item above.</div>
      ) : groups.map((group, gIdx) => (
        <SectionGroup
          me={me}
          key={`${group.section || '__ungrouped__'}-${gIdx}`}
          agenda={agenda}
          group={group}
          groups={groups}
          gIdx={gIdx}
          otherAgendas={otherAgendas}
          onAgendaUpdated={onAgendaUpdated}
          onNavigate={onNavigate}
          onOpenTodoModal={setTodoModalCtx}
          collapsedItems={collapsedItems}
          setCollapsedItems={setCollapsedItems}
          collapsedSections={collapsedSections}
          setCollapsedSections={setCollapsedSections}
          secOverIdx={secOverIdx}
          setSecOverIdx={setSecOverIdx}
          secHeaderDropIdx={secHeaderDropIdx}
          setSecHeaderDropIdx={setSecHeaderDropIdx}
          dragItemRef={dragItemRef}
          dragDocRef={dragDocRef}
          dragSectionRef={dragSectionRef}
        />
      ))}

      {todoModalCtx && (
        <CreateTodoModal
          context={todoModalCtx}
          bodies={configuredBodies}
          onClose={() => setTodoModalCtx(null)}
          onCreated={onRefreshAgenda}
        />
      )}
    </div>
  );
}
