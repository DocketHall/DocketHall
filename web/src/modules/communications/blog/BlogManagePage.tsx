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

import LoadError from '../../../core/LoadError.jsx';
import { useTab } from '../../../core/address.js';
import { listOf } from '../../../core/loaded.js';
import { usePageTitle } from '../../../core/pageTitle.js';
import { useApi } from '../../../core/useApi.js';
import { useKeepFocus } from '../../../core/useKeepFocus.js';
import type { PublicBlogCategoryOut } from '../../../core/apiTypes/index.js';
import { BlogCategoriesTab, BlogCommentsTab, BlogSettingsTab } from './BlogSecondaryTabs.jsx';
import BlogManageHeader from './BlogManageHeader.jsx';
import BlogPostsTab from './BlogPostsTab.jsx';
import { useBlogComments, useBlogPosts } from './useBlogData.js';
import { BLOG_TABS } from './blogFields.js';

export default function BlogManagePage() {
  const keepRef = useKeepFocus();
  const [tab, setTab] = useTab('blog-manage', BLOG_TABS);
  const loadedCategories = useApi<PublicBlogCategoryOut[]>('/api/blog/categories');
  const categories = listOf(loadedCategories.data);
  const list = useBlogPosts();
  const comments = useBlogComments();

  // The titles are keyed by tab, which the address decides. The form of a post adds which one is open.
  usePageTitle(({ posts: 'Posts', categories: 'Categories', comments: 'Comments', settings: 'Settings' } as Record<string, string>)[tab]);

  return (
    <section ref={keepRef} id="section-blog-manage">
      <BlogManageHeader tab={tab} setTab={setTab} postCount={list.posts.length} categoryCount={categories.length} pendingCount={comments.queue.counts?.pending || 0} />

      {(tab === 'posts' || tab === 'categories') && loadedCategories.error && (
        <LoadError what="Blog categories" message={loadedCategories.error} onRetry={loadedCategories.reload} />
      )}
      {tab === 'posts' && <BlogPostsTab categories={categories} list={list} />}
      {tab === 'categories' && loadedCategories.data && <BlogCategoriesTab categories={categories} />}
      {tab === 'comments' && (
        <BlogCommentsTab
          commentsError={comments.error} commentData={comments.queue} commentFilter={comments.status} setCommentFilter={comments.setStatus}
          onRetry={comments.reload}
        />
      )}
      {tab === 'settings' && <BlogSettingsTab />}
    </section>
  );
}
