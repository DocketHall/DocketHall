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
import { formatDateOnly, formatLocalDate } from '../../../../core/api.js';
import { fileNote } from '../../../../core/fileNote.js';
import RequestAccessibleVersionButton from '../../../../core/RequestAccessibleVersionButton.jsx';
import { safeHttpUrl } from '../../../../core/safeUrl.js';
import NoticeResponseForm from './NoticeResponseForm.jsx';
import type { UserPayload } from '../../../../core/types.js';
import type { Notice } from '../../types.js';
import type { NoticeResponseState } from './useNoticeResponse.js';

const CATEGORY_LABELS: Record<string, string> = {
  news: 'City News',
  public_notice: 'Public Notice',
  bid: 'Bid / RFP',
  job: 'Job Opening',
};

function NoticeSummary({ n }: { n: Notice }) {
  return (
    <>
      <div className="between gap-below-sm">
        <div className="cluster-center">
          <span className="badge neutral">{CATEGORY_LABELS[n.category] || n.category}</span>
          {n.is_pinned && <span className="badge tone-warn">Pinned</span>}
          {n.department && <span className="muted small-text">{n.department}</span>}
        </div>
        <span className="muted small-text">
          Posted {formatLocalDate(n.publish_at)}
          {n.deadline_at ? ` · Deadline: ${formatDateOnly(n.deadline_at)}` : ''}
        </span>
      </div>
      <h2 className="panel-title">{n.title}</h2>
      {n.summary && <p className="muted-small gap-below-sm flush-top">{n.summary}</p>}
      {n.attachment_url && n.attachment_alt && (
        <p className="muted muted-small gap-below-sm flush-top">Attached picture: {n.attachment_alt}</p>
      )}
    </>
  );
}

function NoticeLinks({ n, hasCompanion, webOnly, isUpdating, archiveEntry }: {
  n: Notice;
  hasCompanion: boolean;
  /** The web page has replaced the PDF. */
  webOnly?: boolean;
  isUpdating: boolean;
  archiveEntry?: string;
}) {
  return (
    <>
      {n.attachment_url && !archiveEntry && !webOnly && (
        <a
          href={safeHttpUrl(n.attachment_url) || '#'}
          target="_blank"
          rel="noreferrer"
          className="btn sm gap-left"
        >
          View Attachment {fileNote(n.attachment_filename || n.attachment_url, n.attachment_size_bytes)}
          <span aria-hidden="true"> ↗</span>
        <span className="sr-only"> for {n.title} (opens in new tab)</span></a>
      )}
      {archiveEntry && (
        <a href={archiveEntry} target="_blank" rel="noreferrer" className="btn sm gap-left">
          Attachment in the document archive
        <span className="sr-only"> for {n.title} (opens in new tab)</span></a>
      )}
      {hasCompanion && (
        <a
          href={`/api/pdf/public/companions/notice/${n.id}`}
          target="_blank"
          rel="noreferrer"
          className="btn sm gap-left"
        >
          Web page
        <span className="sr-only"> for {n.title} (opens in new tab)</span></a>
      )}
      {isUpdating && (
        <span className="muted gap-left small-text">Accessible version being updated</span>
      )}
    </>
  );
}

interface NoticeCardProps {
  n: Notice;
  isOpen: boolean;
  onToggle: (id: number | null) => void;
  companionIds: Set<number>;
  webOnly?: boolean;
  updatingIds: Set<number>;
  archiveEntry?: string;
  response: NoticeResponseState;
  me?: UserPayload | null;
}

/** The button and form for answering a job or bid, until its deadline. */
function NoticeRespond({ n, response }: Pick<NoticeCardProps, 'n' | 'response'>) {
  const { respondId, toggleResponse } = response;
  const label = n.category === 'job' ? 'Apply Online' : 'Register as Plan-Holder';

  if (n.category !== 'job' && n.category !== 'bid') return null;
  if (n.deadline_passed) return <span className="gap-left muted small-text">The deadline has passed.</span>;
  return (
    <>
      <button
        type="button"
        className="btn sm primary gap-left"
        aria-expanded={respondId === n.id}
        aria-label={`${label}: ${n.title}`}
        onClick={() => toggleResponse(n.id)}
      >
        {label}
      </button>
      {respondId === n.id && <NoticeResponseForm n={n} response={response} />}
    </>
  );
}

export default function NoticeCard({ n, isOpen, onToggle, companionIds, webOnly, updatingIds, archiveEntry, response, me }: NoticeCardProps) {
  return (
    <div
      className={`${n.is_pinned ? 'box-warn' : 'panel'} box-pad`}
    >
      <NoticeSummary n={n} />
      {(n.body || n.contact_info || n.attachment_url || companionIds.has(n.id) || updatingIds.has(n.id)) && (
        <div>
          <button
            type="button"
            className="btn sm"
            aria-expanded={isOpen}
            aria-label={`${isOpen ? 'Hide Details' : 'Read Full Details'}: ${n.title}`}
            onClick={() => onToggle(isOpen ? null : n.id)}
          >
            {isOpen ? 'Hide Details' : 'Read Full Details'}
          </button>
          <NoticeLinks n={n} webOnly={webOnly} hasCompanion={companionIds.has(n.id)} isUpdating={updatingIds.has(n.id)} archiveEntry={archiveEntry} />
          <NoticeRespond n={n} response={response} />
          {(n.attachment_url || companionIds.has(n.id) || updatingIds.has(n.id)) && (
            <span className="gap-left">
              <RequestAccessibleVersionButton
                documentTitle={n.title}
                documentUrl={`/notices/${n.id}`}
                sourceType="notice"
                sourceId={n.id}
                me={me}
              />
            </span>
          )}
          {isOpen && (
            <div className="divided small-text">
              {n.body && <div className="keep-lines gap-below-sm">{n.body}</div>}
              {n.contact_info && <div><strong>Contact / How to Submit:</strong> {n.contact_info}</div>}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
