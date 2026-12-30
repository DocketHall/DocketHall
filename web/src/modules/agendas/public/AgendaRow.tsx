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
import { formatDate, formatDateOnly, formatTime } from '../../../core/api.js';
import { fileNote } from '../../../core/fileNote.js';
import RequestAccessibleVersionButton from '../../../core/RequestAccessibleVersionButton.jsx';
import { meetingDocuments } from './meetingDocuments.js';
import type { ReactNode } from 'react';
import type { UserPayload } from '../../../core/types.js';
import type { AgendaSummary } from '../types.js';

interface DocumentLinkProps {
  href: string;
  meeting: string;
  note?: string;
  className?: string;
  children: ReactNode;
}

/** What the rows of the list share: the accessible versions, the open recording and the open meeting. */
export interface AgendaView {
  companionKeys: Set<string>;
  updatingKeys: Set<string>;
  archivedEntries?: Map<string, string>;
  activeMedia: { id: number } | null;
  setActiveMedia: (media: AgendaSummary | null) => void;
  setMediaStartSec: (seconds: number) => void;
  selectedAgendaId: number | null;
  setSelectedAgendaId: (id: number | null) => void;
  openAgendaDetail: (id: number) => void;
  onItemChange?: (slug: string) => void;
  me?: UserPayload | null;
}

/** A document that opens in a new tab, which the link shows as well as says. `note` is its type and size. */
function DocumentLink({ href, meeting, note = '', className = 'btn sm', children }: DocumentLinkProps) {
  return (
    <a className={className} href={href} target="_blank" rel="noreferrer">
      {children}<span className="sr-only"> for {meeting}</span>{note && ` ${note}`}
      <span aria-hidden="true"> ↗</span><span className="sr-only"> (opens in new tab)</span>
    </a>
  );
}

interface AgendaDocumentLinksProps {
  a: AgendaSummary;
  companionKeys: Set<string>;
  updatingKeys: Set<string>;
  archivedEntries?: Map<string, string>;
}

function AgendaDocumentLinks({ a, companionKeys, updatingKeys, archivedEntries }: AgendaDocumentLinksProps) {
  const sizes = a.pdf_sizes || {};
  const packet = `/api/agendas/public/${a.id}/packet.pdf`;
  // An archived file is found only in the document archive, so the link leads to its entry there.
  const oldPacket = archivedEntries?.get(`agenda_packet:${a.id}`);
  const oldMinutes = archivedEntries?.get(`agenda_minutes:${a.id}`);
  return (
    <>
      {!a.has_uploaded_packet && (
        <DocumentLink href={`${packet}?summary=1`} meeting={a.title} note={fileNote('.pdf', sizes.summary)}>Summary</DocumentLink>
      )}
      {oldPacket
        ? <DocumentLink href={oldPacket} meeting={a.title}>Full Packet in the document archive</DocumentLink>
        : <DocumentLink className="btn sm primary" href={packet} meeting={a.title} note={fileNote('.pdf', sizes.packet)}>Full Packet</DocumentLink>}
      {companionKeys.has(`agenda_packet:${a.id}`) && (
        <DocumentLink href={`/api/pdf/public/companions/agenda_packet/${a.id}`} meeting={a.title}>Packet as Web Page</DocumentLink>
      )}
      {/* The server sends this as a file to save, so no tab is needed. */}
      {!oldPacket && <a className="btn sm" href={`${packet}?download=1`}>Download Packet<span className="sr-only"> for {a.title}</span> {fileNote('.pdf', sizes.packet)}</a>}
      {a.minutes_status === 'approved' && (oldMinutes
        ? <DocumentLink href={oldMinutes} meeting={a.title}>Minutes in the document archive</DocumentLink>
        : <DocumentLink href={`/api/agendas/public/${a.id}/minutes.pdf`} meeting={a.title} note={fileNote('.pdf', sizes.minutes)}>Minutes</DocumentLink>
      )}
      {companionKeys.has(`agenda_minutes:${a.id}`) && (
        <DocumentLink href={`/api/pdf/public/companions/agenda_minutes/${a.id}`} meeting={a.title}>Minutes as Web Page</DocumentLink>
      )}
      {(updatingKeys.has(`agenda_packet:${a.id}`) || updatingKeys.has(`agenda_minutes:${a.id}`)) && (
        <span className="muted small-text">Accessible version being updated</span>
      )}
    </>
  );
}

interface AgendaRowActionsProps {
  a: AgendaSummary;
  view: AgendaView;
}

function AgendaRowActions({ a, view }: AgendaRowActionsProps) {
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
        documentTitle={`${a.title}${a.meeting_date ? ` (${formatDateOnly(a.meeting_date)})` : ''} meeting documents`}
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

interface AgendaRowProps {
  a: AgendaSummary;
  view: AgendaView;
}

export default function AgendaRow({ a, view }: AgendaRowProps) {
  const { companionKeys, updatingKeys, archivedEntries } = view;

  return (
    <tr>
      <td>
        <strong>{a.title}</strong>
        {a.cancelled_at && <> <Tag tone="danger">Cancelled</Tag></>}
        {a.amended_at && (
          <> <Tag tone="warn" title={`Amended ${formatDate(a.amended_at)}`}>Amended</Tag></>
        )}
      </td>
      <td>{a.body || '—'}</td>
      <td className="nowrap">{formatDateOnly(a.meeting_date, '—')}</td>
      <td>{a.meeting_time ? formatTime(a.meeting_time) : '—'}</td>
      <td>{a.item_count}</td>
      <td>
        <div className="actions">
          <AgendaDocumentLinks a={a} companionKeys={companionKeys} updatingKeys={updatingKeys} archivedEntries={archivedEntries} />
          <AgendaRowActions a={a} view={view} />
        </div>
      </td>
    </tr>
  );
}
