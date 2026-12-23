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
import ModalDialog from '../../../../core/ModalDialog.jsx';
import ModalHeader from '../../../../core/ModalHeader.jsx';
import RichTextEditor from '../../../../core/RichTextEditor.jsx';

export default function PostModal({
  postModal,
  setPostModal,
  savePostModal,
  categories,
  modalBusy,
  modalErr,
}) {
  return (
    <ModalDialog
      ariaLabelledBy="blog-post-modal-title"
      onClose={() => setPostModal(null)}
      className="modal-backdrop"
    >
      <div className="modal-card lg">
        <ModalHeader id="blog-post-modal-title" onClose={() => setPostModal(null)}>{postModal.id ? 'Live Edit: Blog Post' : 'Live Edit: New Blog Post'}</ModalHeader>
        <form onSubmit={savePostModal}>
          <div className="row" style={{ marginBottom: '.75rem' }}>
            <div className="field" style={{ flex: 2, minWidth: 220 }}>
              <label htmlFor="live-post-title">Post Title *</label>
              <input
                id="live-post-title"
                required
                value={postModal.title}
                onChange={(e) => { const { value } = e.target; setPostModal((m) => ({ ...m, title: value })); }}
              />
            </div>
            <div className="field" style={{ flex: 1, minWidth: 160 }}>
              <label htmlFor="live-post-cat">Category *</label>
              <select aria-required="true"
                id="live-post-cat"
                value={postModal.category_id}
                onChange={(e) => { const { value } = e.target; setPostModal((m) => ({ ...m, category_id: value })); }}
              >
                {categories.map((c) => (
                  <option key={c.id} value={c.id}>{c.name}</option>
                ))}
              </select>
            </div>
          </div>
          <div className="row" style={{ marginBottom: '.75rem' }}>
            <div className="field" style={{ flex: 1, minWidth: 180 }}>
              <label htmlFor="live-post-author">Author / Byline</label>
              <input
                id="live-post-author"
                value={postModal.author_name}
                onChange={(e) => { const { value } = e.target; setPostModal((m) => ({ ...m, author_name: value })); }}
              />
            </div>
            <div className="field" style={{ flex: 1, minWidth: 180 }}>
              <label htmlFor="live-post-tags">Tags (comma-separated)</label>
              <input
                id="live-post-tags"
                value={postModal.tags_text}
                onChange={(e) => { const { value } = e.target; setPostModal((m) => ({ ...m, tags_text: value })); }}
              />
            </div>
          </div>
          <div className="field" style={{ marginBottom: '.75rem' }}>
            <label htmlFor="live-post-lead">Lead-In Summary</label>
            <textarea
              id="live-post-lead"
              rows={2}
              value={postModal.lead_in}
              onChange={(e) => { const { value } = e.target; setPostModal((m) => ({ ...m, lead_in: value })); }}
            />
          </div>
          <div style={{ marginBottom: '.75rem' }}>
            <RichTextEditor
              id="live-post-body"
              label="Full Post Content"
              rows={8}
              value={postModal.body}
              onChange={(next) => setPostModal((m) => ({ ...m, body: next }))}
            />
          </div>
          <div style={{ display: 'flex', gap: '1.1rem', flexWrap: 'wrap', marginBottom: '.85rem' }}>
            <label style={{ display: 'inline-flex', alignItems: 'center', gap: '.4rem', cursor: 'pointer', fontSize: '.9rem' }}>
              <input
                type="checkbox"
                style={{ width: 'auto' }}
                checked={postModal.is_published}
                onChange={(e) => { const { checked } = e.target; setPostModal((m) => ({ ...m, is_published: checked })); }}
              />
              <span>{postModal.goLiveLabel || 'Publish Immediately'}</span>
            </label>
            <label style={{ display: 'inline-flex', alignItems: 'center', gap: '.4rem', cursor: 'pointer', fontSize: '.9rem' }}>
              <input
                type="checkbox"
                style={{ width: 'auto' }}
                checked={postModal.is_featured}
                onChange={(e) => { const { checked } = e.target; setPostModal((m) => ({ ...m, is_featured: checked })); }}
              />
              <span>Featured</span>
            </label>
            <label style={{ display: 'inline-flex', alignItems: 'center', gap: '.4rem', cursor: 'pointer', fontSize: '.9rem' }}>
              <input
                type="checkbox"
                style={{ width: 'auto' }}
                checked={postModal.include_in_rss}
                onChange={(e) => { const { checked } = e.target; setPostModal((m) => ({ ...m, include_in_rss: checked })); }}
              />
              <span>Include in RSS</span>
            </label>
            <label style={{ display: 'inline-flex', alignItems: 'center', gap: '.4rem', cursor: 'pointer', fontSize: '.9rem' }}>
              <input
                type="checkbox"
                style={{ width: 'auto' }}
                disabled={!postModal.is_published}
                checked={postModal.notify_subscribers && postModal.is_published}
                onChange={(e) => { const { checked } = e.target; setPostModal((m) => ({ ...m, notify_subscribers: checked })); }}
              />
              <span>Notify Subscribers</span>
            </label>
          </div>
          {modalErr && <div className="error-msg" role="alert" style={{ marginBottom: '.65rem' }}>{modalErr}</div>}
          <div className="actions">
            <BusyButton type="submit" className="btn primary" busy={modalBusy}>
              {modalBusy ? 'Saving…' : 'Save Post'}
            </BusyButton>
            <button type="button" className="btn" onClick={() => setPostModal(null)}>Cancel</button>
          </div>
        </form>
      </div>
    </ModalDialog>
  );
}
