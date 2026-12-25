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
import { formatDateOnly } from '../../core/api.js';
import type { Agenda } from './types.js';

interface AgendaContentsTabProps {
  agenda: Agenda;
}

export default function AgendaContentsTab({ agenda }: AgendaContentsTabProps) {
  const items = agenda?.items || [];

  return (
    <div id="agenda-contents-pane">
      <div className="card">
        <div className="gap-below">
          {agenda.body && (
            <div className="kicker text-link">
              {agenda.body}
            </div>
          )}
          <div className="card-title strong">{agenda.title}</div>
          {agenda.meeting_date && <div className="muted">Meeting Date: {formatDateOnly(agenda.meeting_date)}</div>}
        </div>
        <h2>Table of Contents</h2>
        <ol className="indented-list">
          {items.map(item => (
            <li key={item.id}>
              <strong>{item.title}</strong>
              {item.documents?.length > 0 && (
                <ul className="indented-list">
                  {item.documents.map(d => (
                    <li key={d.id}>{item.position}.{d.position} {d.title} [{d.doc_type}]</li>
                  ))}
                </ul>
              )}
            </li>
          ))}
        </ol>
      </div>

      <div className="card">
        <h2>Items &amp; Supporting Documents</h2>
        {!items.length ? (
          <p className="muted">No items in this agenda yet.</p>
        ) : items.map(item => (
          <div key={item.id} className="ruled gap-below">
            <h3 className="flush-top gap-below-sm">{item.position}. {item.title}</h3>
            {item.description && <p className="muted flush-top gap-below-sm">{item.description}</p>}
            {item.documents?.length > 0 ? (
              <ul className="doc-list">
                {item.documents.map(d => (
                  <li key={d.id}>
                    <span>{item.position}.{d.position} {d.title} ({d.doc_type})</span>
                    <div className="actions">
                      <a className="btn sm" aria-label={`View PDF: ${d.title} (opens in new tab)`} href={`/api/agendas/${agenda.id}/documents/${d.id}/pdf`} target="_blank" rel="noreferrer">View PDF<span className="sr-only"> (opens in new tab)</span></a>
                      {d.doc_type !== 'PDF' && (
                        <a className="btn sm" aria-label={`Original (${d.doc_type}): ${d.title} (opens in new tab)`} href={`/api/agendas/${agenda.id}/documents/${d.id}/download`} target="_blank" rel="noreferrer">
                          Original ({d.doc_type})
                        <span className="sr-only"> (opens in new tab)</span></a>
                      )}
                    </div>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="muted">No supporting documents.</p>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}
