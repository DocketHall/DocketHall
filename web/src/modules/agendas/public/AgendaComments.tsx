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
import Field from '../../../core/Field.jsx';
import Form from '../../../core/Form.jsx';
import SentConfirmation from '../../../core/SentConfirmation.jsx';
import SpeakerSignupSection from '../SpeakerSignupSection.jsx';
import type { UserPayload } from '../../../core/types.js';
import type { AgendaComment, PublicAgenda } from '../types.js';
import type { CommentDraft, RequireAuth } from './useCommentDraft.js';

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

function CommentForm({ items, draft: { form, message } }: { items: PublicAgenda['items']; draft: CommentDraft }) {
  return (
    <Form of={form} className="stack-md">
      <div className="cluster-center">
        <label htmlFor="public-comment-item" className="muted small-text">Agenda Item:</label>
        <select id="public-comment-item" className="fit-width" {...form.register('agenda_item_id')}>
          <option value="">General Meeting Comment</option>
          {items.map((it) => (
            <option key={it.id} value={it.id}>{it.title}</option>
          ))}
        </select>
      </div>
      <Field
        label="Name shown publicly"
        hint="Everyone can see this name beside your comment. Your email address is never shown. City staff can see which account posted it."
        required
      >
        <input type="text" autoComplete="name" maxLength={80} {...form.register('author_name')} />
      </Field>
      <Field label="Public comment for the record" required>
        <textarea rows={3} placeholder="Write your public comment for the record…" {...form.register('body')} />
      </Field>
      {message && <SentConfirmation heading={message} />}
      <div>
        <BusyButton type="submit" className="btn sm primary" busy={form.busy}>
          {form.busy ? 'Submitting…' : 'Submit Public Comment'}
        </BusyButton>
      </div>
    </Form>
  );
}

interface AgendaCommentsProps {
  me?: UserPayload | null;
  onRequireAuth?: RequireAuth;
  agendaId: number;
  agendaDetail: PublicAgenda;
  draft: CommentDraft;
}

export default function AgendaComments({ me, onRequireAuth, agendaId: selectedAgendaId, agendaDetail, draft }: AgendaCommentsProps) {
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
        <CommentForm items={agendaDetail.items || []} draft={draft} />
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
