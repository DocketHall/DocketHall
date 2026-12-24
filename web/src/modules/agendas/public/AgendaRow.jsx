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
import RequestAccessibleVersionButton from '../../../core/RequestAccessibleVersionButton.jsx';

function AgendaDocumentLinks({ a, companionKeys, updatingKeys }) {
  return (
    <>
      <a className="btn sm" href={`/api/agendas/public/${a.id}/packet.pdf?summary=1`} target="_blank" rel="noreferrer">Summary<span className="sr-only"> for {a.title} (opens in new tab)</span></a>
      <a className="btn sm primary" href={`/api/agendas/public/${a.id}/packet.pdf`} target="_blank" rel="noreferrer">Full Packet<span className="sr-only"> for {a.title} (opens in new tab)</span></a>
      {companionKeys.has(`agenda_packet:${a.id}`) && (
        <a className="btn sm" href={`/api/pdf/public/companions/agenda_packet/${a.id}`} target="_blank" rel="noreferrer">Web page<span className="sr-only"> packet for {a.title} (opens in new tab)</span></a>
      )}
      <a className="btn sm" href={`/api/agendas/public/${a.id}/packet.pdf?download=1`} target="_blank" rel="noreferrer">Download<span className="sr-only"> packet for {a.title} (opens in new tab)</span></a>
      {a.minutes_status === 'approved' && (
        <a className="btn sm" href={`/api/agendas/public/${a.id}/minutes.pdf`} target="_blank" rel="noreferrer">Minutes<span className="sr-only"> for {a.title} (opens in new tab)</span></a>
      )}
      {companionKeys.has(`agenda_minutes:${a.id}`) && (
        <a className="btn sm" href={`/api/pdf/public/companions/agenda_minutes/${a.id}`} target="_blank" rel="noreferrer">Minutes (web page)<span className="sr-only"> for {a.title} (opens in new tab)</span></a>
      )}
      {(updatingKeys.has(`agenda_packet:${a.id}`) || updatingKeys.has(`agenda_minutes:${a.id}`)) && (
        <span className="muted" style={{ fontSize: '.82rem' }}>Accessible version being updated</span>
      )}
    </>
  );
}

function AgendaRowActions({ a, view }) {
  const { activeMedia, setActiveMedia, setMediaStartSec, selectedAgendaId, setSelectedAgendaId, openAgendaDetail, onItemChange } = view;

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
        documentUrl={`/agendas/${a.id}`}
        sourceType="agenda_packet"
        sourceId={a.id}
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
      <td style={{ whiteSpace: 'nowrap' }}>{formatDateOnly(a.meeting_date, '—')}</td>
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
