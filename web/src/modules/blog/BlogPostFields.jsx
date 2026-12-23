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

import RichTextEditor from '../../core/RichTextEditor.jsx';

/** Title, byline, text, tags and display dates of a post. */
export default function BlogPostFields({ categories, postForm, setPostForm, parsedTagsPreview }) {
  return (
    <>
      <div className="row" style={{ marginBottom: '.75rem' }}>
        <div className="field" style={{ flex: 2, minWidth: 230 }}>
          <label htmlFor="blog-post-title">Post Title (required)</label>
          <input
            id="blog-post-title"
            required
            placeholder="e.g. Spring Parks Improvement Schedule & Trail Updates"
            value={postForm.title}
            onChange={(e) => { const { value } = e.target; setPostForm((f) => ({ ...f, title: value })); }}
          />
        </div>
        <div className="field" style={{ flex: 1, minWidth: 180 }}>
          <label htmlFor="blog-post-cat">Blog Category *</label>
          <select aria-required="true"
            id="blog-post-cat"
            value={postForm.category_id}
            onChange={(e) => { const { value } = e.target; setPostForm((f) => ({ ...f, category_id: value })); }}
          >
            {categories.map((c) => (
              <option key={c.id} value={c.id}>{c.name}</option>
            ))}
          </select>
        </div>
        <div className="field" style={{ flex: 1, minWidth: 160 }}>
          <label htmlFor="blog-post-author">Author / Department Byline</label>
          <input
            id="blog-post-author"
            aria-describedby="blog-post-author-hint"
            placeholder="e.g. City Administrator"
            value={postForm.author_name}
            onChange={(e) => { const { value } = e.target; setPostForm((f) => ({ ...f, author_name: value })); }}
          />
          <span id="blog-post-author-hint" className="muted" style={{ fontSize: '.8rem' }}>Shown as City Staff if left blank.</span>
        </div>
      </div>

      <div className="field" style={{ marginBottom: '.75rem' }}>
        <label htmlFor="blog-post-lead">Lead-In Summary (displayed on Blog overview &amp; RSS preview)</label>
        <textarea
          id="blog-post-lead"
          rows={2}
          placeholder="Concise 1–2 sentence introduction shown in feed cards..."
          value={postForm.lead_in}
          onChange={(e) => { const { value } = e.target; setPostForm((f) => ({ ...f, lead_in: value })); }}
        />
      </div>

      <div style={{ marginBottom: '.75rem' }}>
        <RichTextEditor
          id="blog-post-body"
          label="Full Post Content (Rich Custom Formatting)"
          rows={10}
          placeholder="Write your article using headings, bullet lists, callouts, links, or dividers..."
          value={postForm.body}
          onChange={(next) => setPostForm((f) => ({ ...f, body: next }))}
          helpText="Supports headings (H2/H3), bold, italic, text colors, bullet/numbered lists, quote callouts, links, and horizontal dividers."
        />
      </div>

      <div className="row" style={{ marginBottom: '.75rem' }}>
        <div className="field" style={{ flex: 2, minWidth: 220 }}>
          <label htmlFor="blog-post-tags">Tags (comma-separated keywords)</label>
          <input
            id="blog-post-tags"
            placeholder="e.g. Public Works, Parks, Budget"
            value={postForm.tags_text}
            onChange={(e) => { const { value } = e.target; setPostForm((f) => ({ ...f, tags_text: value })); }}
          />
          {parsedTagsPreview.length > 0 && (
            <div style={{ display: 'flex', gap: '.3rem', flexWrap: 'wrap', marginTop: '.25rem' }}>
              {parsedTagsPreview.map((t, idx) => (
                <span key={`${t}-${idx}`} className="badge neutral">{t}</span>
              ))}
            </div>
          )}
        </div>
        <div className="field" style={{ minWidth: 190 }}>
          <label htmlFor="blog-post-start">Start Display Date / Time</label>
          <input
            id="blog-post-start"
            type="datetime-local"
            value={postForm.publish_at}
            onChange={(e) => { const { value } = e.target; setPostForm((f) => ({ ...f, publish_at: value })); }}
          />
        </div>
        <div className="field" style={{ minWidth: 160 }}>
          <label htmlFor="blog-post-stop">Stop Display Date (optional)</label>
          <input
            id="blog-post-stop"
            type="date"
            value={postForm.expires_at}
            onChange={(e) => { const { value } = e.target; setPostForm((f) => ({ ...f, expires_at: value })); }}
          />
        </div>
      </div>
    </>
  );
}
