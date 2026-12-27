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

import type { Dispatch, SetStateAction } from 'react';
import type { BlogCategory, PostForm } from './types.js';

/** Publishing, featuring, feed and notification switches of a post. */
interface BlogPostOptionsProps {
  postForm: PostForm;
  setPostForm: Dispatch<SetStateAction<PostForm>>;
  selectedCategory: BlogCategory | null;
  /** Published already, so whether to email was decided then. */
  decided: boolean;
}

export default function BlogPostOptions({ postForm, setPostForm, selectedCategory, decided }: BlogPostOptionsProps) {
  return (
    <div className="cluster-section">
      <label className="check-option">
        <input
          type="checkbox"
          className="keep-size"
          checked={postForm.is_published}
          onChange={(e) => { const { checked } = e.target; setPostForm((f) => ({ ...f, is_published: checked })); }}
        />
        <span>Published on Public Portal</span>
      </label>
      <label className="check-option">
        <input
          type="checkbox"
          className="keep-size"
          checked={postForm.is_featured}
          onChange={(e) => { const { checked } = e.target; setPostForm((f) => ({ ...f, is_featured: checked })); }}
        />
        <span>Pin / Feature Post</span>
      </label>
      <label className="check-option">
        <input
          type="checkbox"
          className="keep-size"
          disabled={selectedCategory?.rss_policy === 'include' || selectedCategory?.rss_policy === 'exclude'}
          checked={
            selectedCategory?.rss_policy === 'include'
              ? true
              : (selectedCategory?.rss_policy === 'exclude' ? false : postForm.include_in_rss)
          }
          onChange={(e) => { const { checked } = e.target; setPostForm((f) => ({ ...f, include_in_rss: checked })); }}
        />
        <span>
          Include in RSS Feed
          {selectedCategory?.rss_policy === 'include' && ' (Forced by Category)'}
          {selectedCategory?.rss_policy === 'exclude' && ' (Excluded by Category)'}
        </span>
      </label>
      {!decided && selectedCategory?.allow_subscriptions !== false && (
        <label className="check-option">
          <input
            type="checkbox"
            className="keep-size"
            disabled={!postForm.is_published}
            checked={postForm.notify_subscribers && postForm.is_published}
            onChange={(e) => { const { checked } = e.target; setPostForm((f) => ({ ...f, notify_subscribers: checked })); }}
          />
          <span>Notify Blog Subscribers When Published</span>
        </label>
      )}
    </div>
  );
}
