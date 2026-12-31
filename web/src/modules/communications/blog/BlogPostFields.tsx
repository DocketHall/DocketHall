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

import Field from '../../../core/Field.jsx';
import Tag from '../../../core/Tag.jsx';
import { useWatch } from 'react-hook-form';
import type { AppForm } from '../../../core/form.js';
import RichTextField from '../RichTextField.jsx';
import type { BlogCategory, PostFormValues } from './types.js';

/** Title, byline, text, tags and display dates of a post. */
export default function BlogPostFields({ form, categories }: { form: AppForm<PostFormValues>; categories: BlogCategory[] }) {
  const typedTags = useWatch({ control: form.control, name: 'tags_text' });
  const tags = typedTags.split(',').map((t) => t.trim()).filter(Boolean);
  return (
    <>
      <div className="row gap-below">
        <Field label="Post Title" className="field-main" required>
          <input
            id="blog-post-title" placeholder="e.g. Spring Parks Improvement Schedule & Trail Updates"
            {...form.register('title')}
          />
        </Field>
        <Field label="Blog Category" className="field-md" required>
          <select id="blog-post-cat"
            {...form.register('category_id')}
          >
            {categories.map((c) => (
              <option key={c.id} value={c.id}>{c.name}</option>
            ))}
          </select>
        </Field>
        <div className="field field-sm">
          <label htmlFor="blog-post-author">Author / Department Byline</label>
          <input
            id="blog-post-author"
            aria-describedby="blog-post-author-hint"
            placeholder="e.g. City Administrator"
            {...form.register('author_name')}
          />
          <span id="blog-post-author-hint" className="muted fine-print">Shown as City Staff if left blank.</span>
        </div>
      </div>

      <div className="field gap-below">
        <label htmlFor="blog-post-lead">Lead-In Summary (displayed on Blog overview &amp; RSS preview)</label>
        <textarea
          id="blog-post-lead"
          rows={2}
          placeholder="Concise 1–2 sentence introduction shown in feed cards..."
          {...form.register('lead_in')}
        />
      </div>

      <div className="gap-below">
        <RichTextField
          form={form}
          name="body"
          id="blog-post-body"
          label="Full Post Content (Rich Custom Formatting)"
          rows={10}
          placeholder="Write your article using headings, bullet lists, callouts, links, or dividers..."
          helpText="Supports headings (H2/H3), bold, italic, text colors, bullet/numbered lists, quote callouts, links, and horizontal dividers."
        />
      </div>

      <div className="row gap-below">
        <div className="field field-main">
          <label htmlFor="blog-post-tags">Tags (comma-separated keywords)</label>
          <input
            id="blog-post-tags"
            placeholder="e.g. Public Works, Parks, Budget"
            {...form.register('tags_text')}
          />
          {tags.length > 0 && (
            <div className="cluster gap-above-sm">
              {tags.map((t, idx) => (
                <Tag key={`${t}-${idx}`} >{t}</Tag>
              ))}
            </div>
          )}
        </div>
        <div className="field field-sm">
          <label htmlFor="blog-post-start">Start Display Date / Time</label>
          <input
            id="blog-post-start"
            type="datetime-local"
            {...form.register('publish_at')}
          />
        </div>
        <div className="field field-sm">
          <label htmlFor="blog-post-stop">Stop Display Date (optional)</label>
          <input
            id="blog-post-stop"
            type="date"
            {...form.register('expires_at')}
          />
        </div>
      </div>
    </>
  );
}
