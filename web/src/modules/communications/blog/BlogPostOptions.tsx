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

import { useWatch } from 'react-hook-form';
import type { AppForm } from '../../../core/form.js';
import type { BlogCategory, PostFormValues } from './types.js';

/** Publishing, featuring, feed and notification switches of a post. */
interface BlogPostOptionsProps {
  form: AppForm<PostFormValues>;
  category: BlogCategory | null;
  /** Published already, so whether to email was decided then. */
  decided: boolean;
}

export default function BlogPostOptions({ form, category, decided }: BlogPostOptionsProps) {
  const [published, inFeed, notify] = useWatch({ control: form.control, name: ['is_published', 'include_in_rss', 'notify_subscribers'] });
  return (
    <div className="cluster-section">
      <label className="check-option">
        <input
          type="checkbox"
          className="keep-size"
          {...form.register('is_published')}
        />
        <span>Published on Public Portal</span>
      </label>
      <label className="check-option">
        <input
          type="checkbox"
          className="keep-size"
          {...form.register('is_featured')}
        />
        <span>Pin / Feature Post</span>
      </label>
      <label className="check-option">
        <input
          type="checkbox"
          className="keep-size"
          disabled={category?.rss_policy === 'include' || category?.rss_policy === 'exclude'}
          checked={
            category?.rss_policy === 'include'
              ? true
              : (category?.rss_policy === 'exclude' ? false : inFeed)
          }
          onChange={(e) => form.set('include_in_rss', e.target.checked)}
        />
        <span>
          Include in RSS Feed
          {category?.rss_policy === 'include' && ' (Forced by Category)'}
          {category?.rss_policy === 'exclude' && ' (Excluded by Category)'}
        </span>
      </label>
      {!decided && category?.allow_subscriptions !== false && (
        <label className="check-option">
          <input
            type="checkbox"
            className="keep-size"
            disabled={!published}
            checked={notify && published}
            onChange={(e) => form.set('notify_subscribers', e.target.checked)}
          />
          <span>Notify Blog Subscribers When Published</span>
        </label>
      )}
    </div>
  );
}
