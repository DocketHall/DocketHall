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
import { api } from '../../../core/api.js';
import { InlineEditable } from '../../../core/InlineEditable.jsx';
import { isAgendaFinalized } from '../backlog/agendaRules.js';
import MoreDetails from '../MoreDetails.jsx';
import { announce } from '../../../core/announce.js';
import BusyButton from '../../../core/BusyButton.jsx';
import { holdFocus } from '../../../core/holdFocus.js';
import type { RefObject } from 'react';
import type { Agenda, AgendaDoc, AgendaItem, UpdateAgenda } from '../types.js';
import { counted } from '../../../core/words.js';
import type { AgendaDetailOut } from '../../../core/apiTypes/index.js';

interface ItemHeadingProps {
  agenda: Agenda;
  item: AgendaItem;
  docs: AgendaDoc[];
  collapsed: boolean;
  onToggleCollapse: () => void;
  onAgendaUpdated: UpdateAgenda;
  cardRef: RefObject<HTMLDivElement | null>;
  dragItemRef: RefObject<number | null>;
}

const DETAILS = [
  { field: 'presenter', label: 'Presenter' },
  { field: 'recommended_motion', label: 'Recommended motion' },
  { field: 'fiscal_impact', label: 'Fiscal impact' },
] as const;

const inList = (words: string[]) => (words.length > 1 ? `${words.slice(0, -1).join(', ')} or ${words.at(-1)}` : words[0]);

/** Reorder controls and the inline-editable text of an agenda item. */
export default function ItemHeading({
  agenda, item, docs, collapsed, onToggleCollapse, onAgendaUpdated, cardRef, dragItemRef,
}: ItemHeadingProps) {
  const final = isAgendaFinalized(agenda);
  const save = (field: string) => async (next: string, was: string) => onAgendaUpdated(await api<AgendaDetailOut>(`/api/agendas/${agenda.id}/items/${item.id}`, {
    method: 'PATCH', body: JSON.stringify({ [field]: next }), opened: { [field]: was },
  }));

  const Heading = item.section ? 'h3' : 'h2'; // a section has a heading of its own
  const missing = DETAILS.filter(({ field }) => !item[field]);
  const showsTimestamp = Boolean(item.video_timestamp || agenda.media_url);
  const detail = ({ field, label }: typeof DETAILS[number]) => (
    <div key={field} className="muted help-text icon-row">
      <span>{label}:</span>
      <InlineEditable
        value={item[field]}
        title={`Click to edit ${label.toLowerCase()} for ${item.title}`}
        placeholder="Not given"
        onSave={save(field)}
      />
    </div>
  );

  return (
    <div className="align-top inline-group shrinkable">
      {!final && (
        <>
      <span
        className="drag-handle"
        aria-hidden="true"
        title="Drag to reorder item"
        onMouseDown={() => { if (cardRef.current) cardRef.current.draggable = true; }}
        onMouseUp={() => { if (cardRef.current) cardRef.current.draggable = false; }}
        onMouseLeave={() => { if (cardRef.current && dragItemRef.current !== item.id) cardRef.current.draggable = false; }}
      >
        &#8942;&#8942;
      </span>
      <BusyButton
        type="button"
        className="btn sm agd-tiny-btn"
        title="Move item up"
        aria-label={`Move item "${item.title}" up`}
        data-focus-key={`item-up-${item.id}`}
        unavailable={item.position <= 1}
        onClick={async (e) => {
          const restore = holdFocus(e.currentTarget);
          const next = Math.max(1, item.position - 1);
          onAgendaUpdated(await api<AgendaDetailOut>(`/api/agendas/${agenda.id}/items/${item.id}`, {
            method: 'PATCH', body: JSON.stringify({ position: next }),
          }));
          announce(`${item.title} moved to position ${next} of ${(agenda.items || []).length}`);
          restore();
        }}
      >
        &uarr;
      </BusyButton>
      <BusyButton
        type="button"
        className="btn sm agd-tiny-btn"
        title="Move item down"
        aria-label={`Move item "${item.title}" down`}
        data-focus-key={`item-down-${item.id}`}
        unavailable={item.position >= (agenda.items || []).length}
        onClick={async (e) => {
          const restore = holdFocus(e.currentTarget);
          const next = item.position + 1;
          onAgendaUpdated(await api<AgendaDetailOut>(`/api/agendas/${agenda.id}/items/${item.id}`, {
            method: 'PATCH', body: JSON.stringify({ position: next }),
          }));
          announce(`${item.title} moved to position ${next} of ${(agenda.items || []).length}`);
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
        title={collapsed ? 'Expand item' : 'Collapse item'}
        aria-label={collapsed ? `Expand item "${item.title}"` : `Collapse item "${item.title}"`}
        aria-expanded={!collapsed}
        onClick={onToggleCollapse}
      >
        <span aria-hidden="true">{collapsed ? '▸' : '▾'}</span>
      </button>
      <div>
        <div>
          {item.section && (
            <>
              {final ? <Tag>{item.section}</Tag> : (
              <Tag>
                <InlineEditable
                  value={item.section}
                  listId="agenda-sections-datalist"
                  title={`Click to edit section of ${item.title}`}
                  onSave={save('section')}
                />
              </Tag>
              )}{' '}
            </>
          )}
          <Heading className="plain-heading inline" aria-label={`${item.position}. ${item.title}`}>
            {item.position}.{' '}
            <InlineEditable
              value={item.title}
              required
              title={`Click to edit item title ${item.position}`}
              onSave={save('title')}
            />
          </Heading>
          {item.revision_status && (
            <>{' '}<Tag tone="warn">{item.revision_status}</Tag></>
          )}
          {collapsed && (
            <span className="muted gap-left small-text">
              ({counted(docs.length, 'doc')})
            </span>
          )}
        </div>

        {!collapsed && (
          <>
            <InlineEditable
              as="div"
              multiline
              value={item.description || ''}
              placeholder="Add summary or notes…"
              className="muted subtitle"
              title={`Click to edit summary or notes for ${item.title}`}
              onSave={save('description')}
            />
            {DETAILS.filter(({ field }) => item[field]).map(detail)}
            {showsTimestamp && (
            <div className="muted small-text gap-above-sm icon-row">
              <span>Video timestamp:</span>
              <InlineEditable
                value={item.video_timestamp || ''}
                title={`Click to edit video timestamp for ${item.title}`}
                placeholder="e.g. 12:30"
                onSave={save('video_timestamp')}
              />
            </div>
            )}
            {missing.length > 0 && (
              <MoreDetails label={<>Add {inList(missing.map((d) => d.label.toLowerCase()))}<span className="sr-only"> for {item.title}</span></>}>
                {missing.map(detail)}
              </MoreDetails>
            )}
            {!item.section && !final && (
              <InlineEditable
                as="div"
                value=""
                listId="agenda-sections-datalist"
                placeholder="+ Add section"
                title={`Add section for ${item.title}`}
                className="muted help-text"
                onSave={save('section')}
              />
            )}
          </>
        )}
      </div>
    </div>
  );
}
