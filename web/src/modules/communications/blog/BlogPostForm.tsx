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

import { useMemo, type FormEventHandler } from 'react';
import type { ShowToast } from '../../../core/toast.jsx';
import type { BlogCategory } from './types.js';
import type { usePostFormState } from './useBlogFormState.js';
import BusyButton from '../../../core/BusyButton.jsx';
import FormError from '../../../core/FormError.jsx';
import BlogPostFields from './BlogPostFields.jsx';
import BlogPostImageField from './BlogPostImageField.jsx';
import BlogPostOptions from './BlogPostOptions.jsx';
import { COMMENT_POLICY_OPTIONS, POLICY_LABELS } from './blogFields.js';

interface BlogPostFormProps {
  post: ReturnType<typeof usePostFormState>;
  categories: BlogCategory[];
  loadPosts: () => unknown;
  saving: boolean;
  showToast: ShowToast;
  handleSavePost: FormEventHandler<HTMLFormElement>;
  resetPostForm: () => void;
}

export default function BlogPostForm({ post, categories, loadPosts, saving, showToast, handleSavePost, resetPostForm }: BlogPostFormProps) {
  const {
    postForm, setPostForm, editPostId, postHeadingRef, postError, editingPostObj, setEditingPostObj,
    postImageFile, setPostImageFile, postImageInputKey,
  } = post;

  const selectedCategory = useMemo(
    () => categories.find((c) => String(c.id) === String(postForm.category_id)) || null,
    [categories, postForm.category_id]
  );

  const parsedTagsPreview = useMemo(
    () => (postForm.tags_text || '').split(',').map((t: string) => t.trim()).filter(Boolean),
    [postForm.tags_text]
  );

  return (
    <div className="card">
      <h2 ref={postHeadingRef} tabIndex={-1}>{editPostId ? 'Edit Blog Post' : 'Create Blog Post'}</h2>
      {categories.length === 0 ? (
        <p className="muted flush">
          Create a blog category first under the <strong>Categories &amp; Custom Headers</strong> tab before adding posts.
        </p>
      ) : (
        <form onSubmit={handleSavePost}>
          <FormError error={postError} fields={{ title: 'blog-post-title', category_id: 'blog-post-cat', author_name: 'blog-post-author', lead_in: 'blog-post-lead', body: 'blog-post-body', tags_text: 'blog-post-tags', publish_at: 'blog-post-start', expires_at: 'blog-post-stop', comment_policy_override: 'blog-post-comments' }} />
          <BlogPostFields categories={categories} postForm={postForm} setPostForm={setPostForm} parsedTagsPreview={parsedTagsPreview} />

          <div className="row gap-below align-top">
            <BlogPostImageField
              postForm={postForm}
              setPostForm={setPostForm}
              postImageFile={postImageFile}
              setPostImageFile={setPostImageFile}
              postImageInputKey={postImageInputKey}
              editingPostObj={editingPostObj}
              setEditingPostObj={setEditingPostObj}
              loadPosts={loadPosts}
              showToast={showToast}
            />

            <div className="field field-md">
              <label htmlFor="blog-post-comments">Comment Setting Override</label>
              <select
                id="blog-post-comments"
                value={postForm.comment_policy_override}
                onChange={(e) => { const { value } = e.target; setPostForm((f) => ({ ...f, comment_policy_override: value })); }}
              >
                <option value="inherit">
                  Inherit Category ({POLICY_LABELS[selectedCategory?.comment_policy || 'moderated']})
                </option>
                {COMMENT_POLICY_OPTIONS.map((opt) => (
                  <option key={opt.value} value={opt.value}>{opt.label}</option>
                ))}
              </select>
            </div>
          </div>

          <BlogPostOptions
            postForm={postForm}
            setPostForm={setPostForm}
            selectedCategory={selectedCategory}
            decided={Boolean(editingPostObj?.is_published) && editingPostObj?.computed_status !== 'scheduled'}
          />


          <div className="actions">
            <BusyButton type="submit" className="btn primary" busy={saving}>
              {saving ? 'Saving…' : (editPostId ? 'Save Changes' : (postForm.is_published ? 'Save & Publish Post' : 'Save Draft'))}
            </BusyButton>
            {editPostId && (
              <button type="button" className="btn" onClick={resetPostForm}>
                Cancel
              </button>
            )}
          </div>
        </form>
      )}
    </div>
  );
}
