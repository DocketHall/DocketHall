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
import { announce } from '../../../core/announce.js';
import BusyButton from '../../../core/BusyButton.jsx';
import { holdFocus } from '../../../core/holdFocus.js';

/** Reorder controls and the inline-editable text of an agenda item. */
export default function ItemHeading({
  agenda, item, docs, collapsed, onToggleCollapse, onAgendaUpdated, cardRef, dragItemRef,
}) {
  const itemMeta = [
    item.presenter && `Presenter: ${item.presenter}`,
    item.recommended_motion && `Motion: ${item.recommended_motion}`,
    item.fiscal_impact && `Fiscal: ${item.fiscal_impact}`,
  ].filter(Boolean);

  return (
    <div style={{ display: 'flex', alignItems: 'flex-start', gap: '.35rem' }}>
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
        className="btn sm"
        style={{ minWidth: 24, minHeight: 24, padding: '.2rem .45rem', lineHeight: 1.1 }}
        title="Move item up"
        aria-label={`Move item "${item.title}" up`}
        data-focus-key={`item-up-${item.id}`}
        unavailable={item.position <= 1}
        onClick={async (e) => {
          const restore = holdFocus(e.currentTarget);
          const next = Math.max(1, item.position - 1);
          onAgendaUpdated(await api(`/api/agendas/${agenda.id}/items/${item.id}`, {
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
        className="btn sm"
        style={{ minWidth: 24, minHeight: 24, padding: '.2rem .45rem', lineHeight: 1.1 }}
        title="Move item down"
        aria-label={`Move item "${item.title}" down`}
        data-focus-key={`item-down-${item.id}`}
        unavailable={item.position >= (agenda.items || []).length}
        onClick={async (e) => {
          const restore = holdFocus(e.currentTarget);
          const next = item.position + 1;
          onAgendaUpdated(await api(`/api/agendas/${agenda.id}/items/${item.id}`, {
            method: 'PATCH', body: JSON.stringify({ position: next }),
          }));
          announce(`${item.title} moved to position ${next} of ${(agenda.items || []).length}`);
          restore();
        }}
      >
        &darr;
      </BusyButton>
      <button
        type="button"
        className="btn sm"
        style={{ minWidth: 24, minHeight: 24, padding: '.2rem .45rem', lineHeight: 1.1 }}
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
              <InlineEditable
                value={item.section}
                listId="agenda-sections-datalist"
                className="badge neutral"
                title={`Click to edit section of ${item.title}`}
                onSave={async (next) => onAgendaUpdated(await api(`/api/agendas/${agenda.id}/items/${item.id}`, {
                  method: 'PATCH', body: JSON.stringify({ section: next }),
                }))}
              />{' '}
            </>
          )}
          <span style={{ fontWeight: 700 }}>{item.position}. </span>
          <InlineEditable
            value={item.title}
            required
            title={`Click to edit item title ${item.position}`}
            style={{ fontWeight: 700 }}
            onSave={async (next) => onAgendaUpdated(await api(`/api/agendas/${agenda.id}/items/${item.id}`, {
              method: 'PATCH', body: JSON.stringify({ title: next }),
            }))}
          />
          {item.revision_status && (
            <>{' '}<span className="badge draft">{item.revision_status}</span></>
          )}
          {collapsed && (
            <span className="muted" style={{ fontSize: '.82rem', marginLeft: '.45rem' }}>
              ({docs.length} {docs.length === 1 ? 'doc' : 'docs'})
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
              className="muted"
              style={{ marginTop: '.25rem' }}
              title={`Click to edit summary or notes for ${item.title}`}
              onSave={async (next) => onAgendaUpdated(await api(`/api/agendas/${agenda.id}/items/${item.id}`, {
                method: 'PATCH', body: JSON.stringify({ description: next }),
              }))}
            />
            {itemMeta.length > 0 && (
              <div className="muted" style={{ fontSize: '.82rem', marginTop: '.25rem' }}>
                {itemMeta.join(' · ')}
              </div>
            )}
            <div className="muted" style={{ fontSize: '.8rem', marginTop: '.25rem', display: 'flex', alignItems: 'center', gap: '.35rem' }}>
              <span>Video timestamp:</span>
              <InlineEditable
                value={item.video_timestamp || ''}
                title={`Click to edit video timestamp for ${item.title}`}
                placeholder="e.g. 12:30"
                onSave={async (next) => onAgendaUpdated(await api(`/api/agendas/${agenda.id}/items/${item.id}`, {
                  method: 'PATCH', body: JSON.stringify({ video_timestamp: next }),
                }))}
              />
            </div>
            {!item.section && (
              <InlineEditable
                as="div"
                value=""
                listId="agenda-sections-datalist"
                placeholder="+ Add section"
                title={`Add section for ${item.title}`}
                className="muted"
                style={{ fontSize: '.8rem', marginTop: '.25rem' }}
                onSave={async (next) => onAgendaUpdated(await api(`/api/agendas/${agenda.id}/items/${item.id}`, {
                  method: 'PATCH', body: JSON.stringify({ section: next }),
                }))}
              />
            )}
          </>
        )}
      </div>
    </div>
  );
}
