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
      <div className="between" style={{ gap: '.5rem', flexWrap: 'wrap', marginBottom: '.35rem' }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: '.45rem', flexWrap: 'wrap' }}>
          <span className="badge neutral">{CATEGORY_LABELS[n.category] || n.category}</span>
          {n.is_pinned && <span className="badge" style={{ background: 'var(--cd-amber-100)', color: 'var(--cd-amber-800)' }}>Pinned</span>}
          {n.department && <span className="muted" style={{ fontSize: '.82rem' }}>{n.department}</span>}
        </div>
        <span className="muted" style={{ fontSize: '.82rem' }}>
          Posted {formatLocalDate(n.publish_at)}
          {n.deadline_at ? ` · Deadline: ${formatDateOnly(n.deadline_at)}` : ''}
        </span>
      </div>
      <h2 style={{ margin: '0 0 .3rem', fontSize: '1.05rem' }}>{n.title}</h2>
      {n.summary && <p style={{ margin: '0 0 .45rem', color: 'var(--cd-steel)', fontSize: '.92rem' }}>{n.summary}</p>}
      {n.attachment_url && n.attachment_alt && (
        <p className="muted" style={{ margin: '0 0 .45rem', fontSize: '.85rem' }}>Attached picture: {n.attachment_alt}</p>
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
          className="btn sm"
          style={{ marginLeft: '.4rem' }}
        >
          View Attachment / PDF
        <span className="sr-only"> for {n.title} (opens in new tab)</span></a>
      )}
      {isArchived && (
        <span className="badge neutral" style={{ marginLeft: '.4rem' }}>Archived<span className="sr-only"> document: {n.title}</span></span>
      )}
      {hasCompanion && (
        <a
          href={`/api/pdf/public/companions/notice/${n.id}`}
          target="_blank"
          rel="noreferrer"
          className="btn sm"
          style={{ marginLeft: '.4rem' }}
        >
          Web page
        <span className="sr-only"> for {n.title} (opens in new tab)</span></a>
      )}
      {isUpdating && (
        <span className="muted" style={{ marginLeft: '.4rem', fontSize: '.82rem' }}>Accessible version being updated</span>
      )}
    </>
  );
}

export default function NoticeCard({ n, isOpen, onToggle, companionIds, updatingIds, isArchived, response }) {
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
              className="btn sm primary"
              aria-expanded={respondId === n.id}
              aria-label={`${n.category === 'job' ? 'Apply Online' : 'Register as Plan-Holder'}: ${n.title}`}
              style={{ marginLeft: '.4rem' }}
              onClick={() => toggleResponse(n.id)}
            >
              {n.category === 'job' ? 'Apply Online' : 'Register as Plan-Holder'}
            </button>
          )}
          {respondId === n.id && <NoticeResponseForm n={n} response={response} />}
          {(n.attachment_url || companionIds.has(n.id) || updatingIds.has(n.id)) && (
            <span style={{ marginLeft: '.4rem' }}>
              <RequestAccessibleVersionButton
                documentTitle={n.title}
                documentUrl={`/notices/${n.id}`}
                sourceType="notice"
                sourceId={n.id}
              />
            </span>
          )}
          {isOpen && (
            <div style={{ marginTop: '.65rem', paddingTop: '.6rem', borderTop: '1px solid var(--cd-slate-200)', fontSize: '.9rem', lineHeight: 1.55 }}>
              {n.body && <pre style={{ margin: '0 0 .5rem', whiteSpace: 'pre-wrap', fontFamily: 'inherit' }}>{n.body}</pre>}
              {n.contact_info && <div><strong>Contact / How to Submit:</strong> {n.contact_info}</div>}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
