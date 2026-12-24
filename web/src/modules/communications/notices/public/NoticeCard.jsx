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

const CATEGORY_LABELS = {
  news: 'City News',
  public_notice: 'Public Notice',
  bid: 'Bid / RFP',
  job: 'Job Opening',
};

function NoticeSummary({ n }) {
  return (
    <>
      <div className="between u-gap-50 u-wrap-wrap u-mb-35">
        <div className="u-display-flex u-items-center u-gap-45 u-wrap-wrap">
          <span className="badge neutral">{CATEGORY_LABELS[n.category] || n.category}</span>
          {n.is_pinned && <span className="badge u-bg-amber-100 u-text-amber-800">Pinned</span>}
          {n.department && <span className="muted u-fs-82">{n.department}</span>}
        </div>
        <span className="muted u-fs-82">
          Posted {formatLocalDate(n.publish_at)}
          {n.deadline_at ? ` · Deadline: ${formatDateOnly(n.deadline_at)}` : ''}
        </span>
      </div>
      <h2 className="u-m-0-0-p3rem u-fs-105">{n.title}</h2>
      {n.summary && <p className="u-m-0-0-p45rem u-text-steel u-fs-92">{n.summary}</p>}
      {n.attachment_url && n.attachment_alt && (
        <p className="muted u-m-0-0-p45rem u-fs-85">Attached picture: {n.attachment_alt}</p>
      )}
    </>
  );
}

function NoticeLinks({ n, hasCompanion, isUpdating, isArchived }) {
  return (
    <>
      {n.attachment_url && (
        <a
          href={safeHttpUrl(n.attachment_url) || '#'}
          target="_blank"
          rel="noreferrer"
          className="btn sm u-ml-40"
        >
          View Attachment {fileNote(n.attachment_filename || n.attachment_url, n.attachment_size_bytes)}
          <span aria-hidden="true"> ↗</span>
        <span className="sr-only"> for {n.title} (opens in new tab)</span></a>
      )}
      {isArchived && (
        <span className="badge neutral u-ml-40">Archived<span className="sr-only"> document: {n.title}</span></span>
      )}
      {hasCompanion && (
        <a
          href={`/api/pdf/public/companions/notice/${n.id}`}
          target="_blank"
          rel="noreferrer"
          className="btn sm u-ml-40"
        >
          Web page
        <span className="sr-only"> for {n.title} (opens in new tab)</span></a>
      )}
      {isUpdating && (
        <span className="muted u-ml-40 u-fs-82">Accessible version being updated</span>
      )}
    </>
  );
}

export default function NoticeCard({ n, isOpen, onToggle, companionIds, updatingIds, isArchived, response, me }) {
  const { respondId, toggleResponse } = response;

  return (
    <div
      style={{
        border: '1px solid var(--cd-slate-200)',
        borderRadius: 8,
        padding: '.85rem 1rem',
        background: n.is_pinned ? 'var(--cd-amber-50)' : 'var(--cd-white)',
      }}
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
          <NoticeLinks n={n} hasCompanion={companionIds.has(n.id)} isUpdating={updatingIds.has(n.id)} isArchived={isArchived} />
          {(n.category === 'job' || n.category === 'bid') && (
            <button
              type="button"
              className="btn sm primary u-ml-40"
              aria-expanded={respondId === n.id}
              aria-label={`${n.category === 'job' ? 'Apply Online' : 'Register as Plan-Holder'}: ${n.title}`}
              onClick={() => toggleResponse(n.id)}
            >
              {n.category === 'job' ? 'Apply Online' : 'Register as Plan-Holder'}
            </button>
          )}
          {respondId === n.id && <NoticeResponseForm n={n} response={response} />}
          {(n.attachment_url || companionIds.has(n.id) || updatingIds.has(n.id)) && (
            <span className="u-ml-40">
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
            <div className="u-mt-65 u-pt-60 u-border-top-1px-solid-slate-200 u-fs-90 u-leading-1p55">
              {n.body && <pre className="u-m-0-0-p5rem u-white-space-pre-wrap u-font-family-inherit">{n.body}</pre>}
              {n.contact_info && <div><strong>Contact / How to Submit:</strong> {n.contact_info}</div>}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
