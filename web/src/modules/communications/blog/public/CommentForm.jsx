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
}) {
  return (
    <form
      onSubmit={handleCommentSubmit}
      style={{
        background: 'var(--cd-slate-50)',
        border: '1px solid var(--cd-slate-300)',
        borderRadius: 8,
        padding: '.9rem 1rem',
      }}
    >
      <h3 style={{ margin: '0 0 .65rem', fontSize: '1rem' }}>Leave a Comment</h3>
      <div className="row" style={{ marginBottom: '.65rem' }}>
        <div className="field" style={{ flex: 1, minWidth: 180 }}>
          <label htmlFor="blog-cm-name">Your Name *</label>
          <input
            id="blog-cm-name"
            autoComplete="name"
            required
            maxLength={120}
            value={cName}
            onChange={(e) => setCName(e.target.value)}
          />
        </div>
        <div className="field" style={{ flex: 1, minWidth: 180 }}>
          <label htmlFor="blog-cm-email">Email (optional, never shown publicly)</label>
          <input
            id="blog-cm-email"
            type="email"
            autoComplete="email"
            maxLength={254}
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
        style={{ position: 'absolute', left: '-9999px', width: 1, height: 1 }}
        value={cWebsite}
        onChange={(e) => setCWebsite(e.target.value)}
      />
      <div className="field" style={{ marginBottom: '.75rem' }}>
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
      {cMsg.text && !cMsg.isError && <div className="ok-msg">{cMsg.text}</div>}
    </form>
  );
}
