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
import BusyButton from '../../../../core/BusyButton.jsx';
import FormError from '../../../../core/FormError.jsx';
import SentConfirmation from '../../../../core/SentConfirmation.jsx';
import type { useCommentForm } from './useCommentForm.js';
import { EMAIL_LENGTH } from '../../../../core/contactLimits.js';

type CommentFormProps = ReturnType<typeof useCommentForm> & { policy?: string };

export default function CommentForm({
  policy,
  handleCommentSubmit,
  cName,
  setCName,
  cEmail,
  setCEmail,
  cBody,
  setCBody,
  cWebsite,
  setCWebsite,
  cBusy,
  cMsg,
}: CommentFormProps) {
  return (
    <form
      onSubmit={handleCommentSubmit}
      className="surface box-pad"
    >
      <h3 className="card-title gap-below-sm">Leave a Comment</h3>
      <div className="row gap-below">
        <div className="field field-md">
          <label htmlFor="blog-cm-name">Your Name *</label>
          <input
            id="blog-cm-name"
            autoComplete="name"
            required
            maxLength={80}
            value={cName}
            onChange={(e) => setCName(e.target.value)}
          />
        </div>
        <div className="field field-md">
          <label htmlFor="blog-cm-email">Email (optional, never shown publicly)</label>
          <input
            id="blog-cm-email"
            type="email"
            autoComplete="email"
            maxLength={EMAIL_LENGTH}
            value={cEmail}
            onChange={(e) => setCEmail(e.target.value)}
          />
        </div>
      </div>
      <input
        type="text"
        tabIndex={-1}
        autoComplete="off"
        aria-hidden="true"
        className="sr-only"
        value={cWebsite}
        onChange={(e) => setCWebsite(e.target.value)}
      />
      <div className="field gap-below">
        <label htmlFor="blog-cm-body">Comment *</label>
        <textarea
          id="blog-cm-body"
          required
          rows={3}
          maxLength={4000}
          placeholder={
            policy === 'moderated'
              ? 'Comments are reviewed by staff before appearing publicly...'
              : 'Share your thoughts on this article...'
          }
          value={cBody}
          onChange={(e) => setCBody(e.target.value)}
        />
      </div>
      <FormError
        error={cMsg.isError ? (cMsg.error || cMsg.text) : null}
        fields={{ author_name: 'blog-cm-name', author_email: 'blog-cm-email', body: 'blog-cm-body' }}
      />
      <BusyButton type="submit" className="btn primary" busy={cBusy}>
        {cBusy ? 'Submitting…' : 'Submit Comment'}
      </BusyButton>
      {cMsg.text && !cMsg.isError && <SentConfirmation heading={cMsg.text} />}
    </form>
  );
}
