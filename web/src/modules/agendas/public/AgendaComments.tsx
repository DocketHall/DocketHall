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
import SentConfirmation from '../../../core/SentConfirmation.jsx';
import SpeakerSignupSection from '../SpeakerSignupSection.jsx';
import type { FormEvent } from 'react';
import type { UserPayload } from '../../../core/types.js';
import type { AgendaComment, PublicAgenda } from '../types.js';
import type { RequireAuth, useCommentDraft } from './useCommentDraft.js';

interface CommentListProps {
  comments: AgendaComment[];
}

function CommentList({ comments }: CommentListProps) {
  return (
    <>
      <h3 className="panel-title">
        Online Public Comments ({(comments || []).length})
      </h3>
      {!(comments || []).length ? (
        <p className="muted flush-top gap-below-sm">No public comments submitted yet.</p>
      ) : (
        <div className="stack-md gap-below">
          {(comments || []).map((c) => (
            <div key={c.id} className="box-pad surface">
              <div className="between small-text">
                <strong>{c.author_name || 'Resident'}</strong>
                <span className="muted">
                  {c.item_title ? `Re: ${c.item_title} · ` : ''}
                  {formatDate(c.created_at)}
                </span>
              </div>
              <div className="keep-lines small-text">{c.body}</div>
            </div>
          ))}
        </div>
      )}
    </>
  );
}

interface CommentFormProps {
  items: PublicAgenda['items'];
  draft: ReturnType<typeof useCommentDraft>;
  onSubmit: (e: FormEvent) => void;
}

function CommentForm({ items, draft, onSubmit }: CommentFormProps) {
  const { commentItemId, setCommentItemId, commentName, setTypedCommentName, commentBody, setCommentBody, commentErr, commentMsg, commentSubmitting } = draft;

  return (
    <form onSubmit={onSubmit} className="stack-md">
      <div className="cluster-center">
        <label htmlFor="public-comment-item" className="muted small-text">Agenda Item:</label>
        <select
          id="public-comment-item"
          value={commentItemId}
          onChange={(e) => setCommentItemId(e.target.value)}
          className="fit-width"
        >
          <option value="">General Meeting Comment</option>
          {items.map((it) => (
            <option key={it.id} value={it.id}>{it.title}</option>
          ))}
        </select>
      </div>
      <div>
        <label htmlFor="public-comment-name" className="small-text">Name shown publicly</label>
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
        <div id="public-comment-name-help" className="muted small-text">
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
      {commentMsg && <SentConfirmation heading={commentMsg} />}
      <div>
        <BusyButton type="submit" className="btn sm primary" busy={commentSubmitting} disabled={!commentName.trim()}>
          {commentSubmitting ? 'Submitting…' : 'Submit Public Comment'}
        </BusyButton>
      </div>
    </form>
  );
}

interface AgendaCommentsProps {
  me?: UserPayload | null;
  onRequireAuth?: RequireAuth;
  agendaId: number;
  agendaDetail: PublicAgenda;
  draft: ReturnType<typeof useCommentDraft>;
  onSubmit: (e: FormEvent) => void;
}

export default function AgendaComments({ me, onRequireAuth, agendaId: selectedAgendaId, agendaDetail, draft, onSubmit }: AgendaCommentsProps) {
  return (
    <div className="divided">
      <CommentList comments={agendaDetail.public_comments} />
      {agendaDetail.comments_open === false ? (
        <p className="muted small-text">
          Written comments closed when this meeting started. Contact the City Clerk about it.
        </p>
      ) : !me ? (
        <div className="cluster-tight">
          <span className="muted small-text">Sign in as a verified resident to submit an online public comment.</span>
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
      <SpeakerSignupSection
        me={me}
        agendaId={selectedAgendaId}
        items={agendaDetail.items || []}
        open={agendaDetail.speakers_open !== false}
      />
    </div>
  );
}
