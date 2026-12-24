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
import { formatDate, formatDateOnly, formatTime12h } from '../../../core/api.js';
import { fileNote } from '../../../core/fileNote.js';
import RequestAccessibleVersionButton from '../../../core/RequestAccessibleVersionButton.jsx';
import { meetingDocuments } from './meetingDocuments.js';

/** A document that opens in a new tab, which the link shows as well as says. `note` is its type and size. */
function DocumentLink({ href, meeting, note = '', className = 'btn sm', children }) {
  return (
    <a className={className} href={href} target="_blank" rel="noreferrer">
      {children}<span className="sr-only"> for {meeting}</span>{note && ` ${note}`}
      <span aria-hidden="true"> ↗</span><span className="sr-only"> (opens in new tab)</span>
    </a>
  );
}

function AgendaDocumentLinks({ a, companionKeys, updatingKeys }) {
  const sizes = a.pdf_sizes || {};
  const packet = `/api/agendas/public/${a.id}/packet.pdf`;
  return (
    <>
      <DocumentLink href={`${packet}?summary=1`} meeting={a.title} note={fileNote('.pdf', sizes.summary)}>Summary</DocumentLink>
      <DocumentLink className="btn sm primary" href={packet} meeting={a.title} note={fileNote('.pdf', sizes.packet)}>Full Packet</DocumentLink>
      {companionKeys.has(`agenda_packet:${a.id}`) && (
        <DocumentLink href={`/api/pdf/public/companions/agenda_packet/${a.id}`} meeting={a.title}>Packet as Web Page</DocumentLink>
      )}
      {/* The server sends this as a file to save, so no tab is needed. */}
      <a className="btn sm" href={`${packet}?download=1`}>Download Packet<span className="sr-only"> for {a.title}</span> {fileNote('.pdf', sizes.packet)}</a>
      {a.minutes_status === 'approved' && (
        <DocumentLink href={`/api/agendas/public/${a.id}/minutes.pdf`} meeting={a.title} note={fileNote('.pdf', sizes.minutes)}>Minutes</DocumentLink>
      )}
      {companionKeys.has(`agenda_minutes:${a.id}`) && (
        <DocumentLink href={`/api/pdf/public/companions/agenda_minutes/${a.id}`} meeting={a.title}>Minutes as Web Page</DocumentLink>
      )}
      {(updatingKeys.has(`agenda_packet:${a.id}`) || updatingKeys.has(`agenda_minutes:${a.id}`)) && (
        <span className="muted u-fs-80">Accessible version being updated</span>
      )}
    </>
  );
}

function AgendaRowActions({ a, view }) {
  const { activeMedia, setActiveMedia, setMediaStartSec, selectedAgendaId, setSelectedAgendaId, openAgendaDetail, onItemChange, me } = view;

  return (
    <>
      {a.media_url && (
        <button
          type="button"
          className="btn sm"
          aria-expanded={activeMedia?.id === a.id}
          aria-label={`${a.media_type === 'audio' ? 'Listen Audio' : 'Watch Video'} for ${a.title}`}
          onClick={() => {
            setMediaStartSec(0);
            setActiveMedia(activeMedia?.id === a.id ? null : a);
          }}
        >
          {a.media_type === 'audio' ? 'Listen Audio' : 'Watch Video'}
        </button>
      )}
      <RequestAccessibleVersionButton
        documentTitle={`${a.title}${a.meeting_date ? ` (${a.meeting_date})` : ''} meeting documents`}
        documents={meetingDocuments(a)}
        me={me}
      />
      <button
        type="button"
        className="btn sm"
        aria-label={`${selectedAgendaId === a.id ? 'Hide Items' : 'Items & Comments'} for ${a.title}`}
        onClick={() => {
          if (selectedAgendaId === a.id) {
            setSelectedAgendaId(null);
            onItemChange?.('');
          } else {
            openAgendaDetail(a.id);
            onItemChange?.(String(a.id));
          }
        }}
      >
        {selectedAgendaId === a.id ? 'Hide Items' : 'Items & Comments'}
      </button>
    </>
  );
}

export default function AgendaRow({ a, view }) {
  const { companionKeys, updatingKeys, archivedKeys } = view;

  return (
    <tr>
      <td>
        <strong>{a.title}</strong>
        {a.amended_at && (
          <> <span className="badge draft" title={`Amended ${formatDate(a.amended_at)}`}>Amended</span></>
        )}
        {(archivedKeys?.has(`agenda_packet:${a.id}`) || archivedKeys?.has(`agenda_minutes:${a.id}`)) && (
          <> <span className="badge neutral">Archived<span className="sr-only"> document</span></span></>
        )}
      </td>
      <td>{a.body || '—'}</td>
      <td className="u-white-space-nowrap">{formatDateOnly(a.meeting_date, '—')}</td>
      <td>{a.meeting_time ? formatTime12h(a.meeting_time) : '—'}</td>
      <td>{a.item_count}</td>
      <td>
        <div className="actions">
          <AgendaDocumentLinks a={a} companionKeys={companionKeys} updatingKeys={updatingKeys} />
          <AgendaRowActions a={a} view={view} />
        </div>
      </td>
    </tr>
  );
}
