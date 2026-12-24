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
import { formatDate } from '../../../core/api.js';
import BusyButton from '../../../core/BusyButton.jsx';
import FormError from '../../../core/FormError.jsx';
import SpeakerSignupSection from '../SpeakerSignupSection.jsx';

function CommentList({ comments }) {
  return (
    <>
      <h3 style={{ margin: '0 0 .5rem', fontSize: '1rem' }}>
        Online Public Comments ({(comments || []).length})
      </h3>
      {!(comments || []).length ? (
        <p className="muted" style={{ margin: '0 0 .75rem' }}>No public comments submitted yet.</p>
      ) : (
        <div style={{ display: 'grid', gap: '.5rem', marginBottom: '.85rem' }}>
          {(comments || []).map((c) => (
            <div key={c.id} style={{ padding: '.6rem .75rem', border: '1px solid var(--cd-slate-200)', borderRadius: 6, background: 'var(--cd-slate-50)' }}>
              <div className="between" style={{ fontSize: '.82rem', marginBottom: '.25rem', gap: '.5rem', flexWrap: 'wrap' }}>
                <strong>{c.author_name || 'Resident'}</strong>
                <span className="muted">
                  {c.item_title ? `Re: ${c.item_title} · ` : ''}
                  {formatDate(c.created_at)}
                </span>
              </div>
              <div style={{ whiteSpace: 'pre-wrap', fontSize: '.92rem' }}>{c.body}</div>
            </div>
          ))}
        </div>
      )}
    </>
  );
}

function CommentForm({ items, draft, onSubmit }) {
  const { commentItemId, setCommentItemId, commentName, setTypedCommentName, commentBody, setCommentBody, commentErr, commentMsg, commentSubmitting } = draft;

  return (
    <form onSubmit={onSubmit} style={{ display: 'grid', gap: '.5rem' }}>
      <div style={{ display: 'flex', gap: '.5rem', flexWrap: 'wrap', alignItems: 'center' }}>
        <label htmlFor="public-comment-item" className="muted" style={{ fontSize: '.86rem' }}>Agenda Item:</label>
        <select
          id="public-comment-item"
          value={commentItemId}
          onChange={(e) => setCommentItemId(e.target.value)}
          style={{ width: 'auto', maxWidth: '100%' }}
        >
          <option value="">General Meeting Comment</option>
          {items.map((it) => (
            <option key={it.id} value={it.id}>{it.title}</option>
          ))}
        </select>
      </div>
      <div>
        <label htmlFor="public-comment-name" style={{ fontSize: '.86rem' }}>Name shown publicly</label>
        <input
          id="public-comment-name"
          type="text"
          autoComplete="name"
          maxLength={80}
          value={commentName}
          onChange={(e) => setTypedCommentName(e.target.value)}
          aria-describedby="public-comment-name-help"
          required
        />
        <div id="public-comment-name-help" className="muted" style={{ fontSize: '.82rem' }}>
          Everyone can see this name beside your comment. Your email address is never shown. City staff can see which account posted it.
        </div>
      </div>
      <label className="labelled-field">
        <span>Public comment for the record</span>
        <textarea
          rows={3}
          aria-label="Public comment for the record"
          placeholder="Write your public comment for the record…"
          value={commentBody}
          onChange={(e) => setCommentBody(e.target.value)}
          required
        />
      </label>
      <FormError error={commentErr} />
      {commentMsg && <div style={{ color: 'var(--cd-green-700)', fontSize: '.86rem' }}>{commentMsg}</div>}
      <div>
        <BusyButton type="submit" className="btn sm primary" busy={commentSubmitting} disabled={!commentName.trim()}>
          {commentSubmitting ? 'Submitting…' : 'Submit Public Comment'}
        </BusyButton>
      </div>
    </form>
  );
}

export default function AgendaComments({ me, onRequireAuth, agendaId: selectedAgendaId, agendaDetail, draft, onSubmit }) {
  return (
    <div style={{ borderTop: '1px solid var(--cd-slate-200)', paddingTop: '.85rem' }}>
      <CommentList comments={agendaDetail.public_comments} />
      {!me ? (
        <div style={{ display: 'flex', alignItems: 'center', gap: '.75rem', flexWrap: 'wrap' }}>
          <span className="muted" style={{ fontSize: '.9rem' }}>Sign in as a verified resident to submit an online public comment.</span>
          <button
            type="button"
            className="btn sm primary"
            onClick={() => onRequireAuth?.('/app', false, 'Sign in to submit an online public comment.')}
          >
            Sign In to Comment
          </button>
        </div>
      ) : (
        <CommentForm items={agendaDetail.items || []} draft={draft} onSubmit={onSubmit} />
      )}
      <SpeakerSignupSection me={me} agendaId={selectedAgendaId} items={agendaDetail.items || []} />
    </div>
  );
}
