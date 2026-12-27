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

import { useRef, useState } from 'react';
import LoadError from '../../../core/LoadError.jsx';
import { useToast } from '../../../core/toast.jsx';
import { pushAppUrl, useUrlTab } from '../../../core/useUrlTab.js';
import { usePageTitle } from '../../../core/pageTitle.js';

import { BlogCategoriesTab, BlogCommentsTab, BlogSettingsTab } from './BlogSecondaryTabs.jsx';
import BlogManageHeader from './BlogManageHeader.jsx';
import BlogPostsTab from './BlogPostsTab.jsx';
import { useKeepFocus } from '../../../core/useKeepFocus.js';
import { useBlogData } from './useBlogData.js';
import { useCategoryFormState, usePostFormState } from './useBlogFormState.js';
import { useCategoryActions } from './useCategoryActions.js';
import { useHomeBlogSettings } from './useHomeBlogSettings.js';
import { useOpenBlogItem } from './useOpenBlogItem.js';
import { usePostActions } from './usePostActions.js';
import {
  BLOG_NOTIFICATION_EVENTS, BLOG_TABS, COMMENT_POLICY_OPTIONS, ITEM_PATH_RE, POLICY_LABELS, RSS_POLICY_OPTIONS,
} from './blogFields.js';
import NotFoundNote from '../../../core/NotFoundNote.jsx';

export default function BlogManagePage({ initialTab = '', initialItemId = null }: { initialTab?: string; initialItemId?: number | null }) {
  const keepRef = useKeepFocus();
  const [tab, setTab] = useUrlTab('blog-manage', BLOG_TABS, 'posts', initialTab);
  const post = usePostFormState();
  const category = useCategoryFormState();
  const [saving, setSaving] = useState(false);
  const showToast = useToast();

  const data = useBlogData(post.setPostForm);
  const home = useHomeBlogSettings(showToast);

  // The item address already acted on, so that later list reloads do not open a form again.
  const openedItemRef = useRef('');

  // Leaving an item must also leave its address, or a reload or Back would open it again.
  const leaveItemUrl = (section: string) => {
    const m = typeof location === 'undefined' ? null : location.pathname.match(ITEM_PATH_RE);
    if (m && m[1] === section) {
      pushAppUrl(section === 'posts' ? '/app/blog-manage' : `/app/blog-manage/${section}`, { replace: true });
    }
  };

  const shared = { data, setTab, openedItemRef, leaveItemUrl, setSaving, showToast };
  const postActions = usePostActions({ post, ...shared });
  const categoryActions = useCategoryActions({ category, ...shared });
  const { startEditPost } = postActions;
  const { startEditCategory } = categoryActions;
  const { categories, posts, commentData, loadCategories, loadPosts, loadComments } = data;
  const { editPostId, postForm } = post;

  const missing = useOpenBlogItem({
    categories, posts, loaded: data.loaded, editCatId: category.editCatId, editPostId, initialItemId, initialTab, setTab,
    startEditCategory, startEditPost, openedItemRef,
  });

  const pendingCount = commentData.counts?.pending || 0;

  // The titles are keyed by tab, which the address decides.
  usePageTitle(editPostId ? `Editing: ${postForm.title}` : ({ posts: 'Posts', categories: 'Categories', comments: 'Comments', settings: 'Settings' } as Record<string, string>)[tab]);

  return (
    <section ref={keepRef} id="section-blog-manage">
      <BlogManageHeader tab={tab} setTab={setTab} postCount={posts.length} categoryCount={categories.length} pendingCount={pendingCount} />

      {missing && <NotFoundNote what={missing} />}
      {(tab === 'posts' || tab === 'categories') && data.categoriesError && (
        <LoadError what="Blog categories" message={data.categoriesError} onRetry={data.retryCategories} />
      )}
      {tab === 'posts' && (
        <BlogPostsTab post={post} data={data} saving={saving} showToast={showToast} actions={postActions} />
      )}

      {tab === 'categories' && data.loaded.categories && (
        <BlogCategoriesTab
          headingRef={category.catHeadingRef}
          categories={categories} editCatId={category.editCatId}
          catForm={category.catForm} setCatForm={category.setCatForm}
          COMMENT_POLICY_OPTIONS={COMMENT_POLICY_OPTIONS} RSS_POLICY_OPTIONS={RSS_POLICY_OPTIONS}
          POLICY_LABELS={POLICY_LABELS} saving={saving} handleSaveCategory={categoryActions.handleSaveCategory} formError={category.categoryError}
          resetCategoryForm={categoryActions.resetCategoryForm} catImageInputKey={category.catImageInputKey}
          setCatImageFile={category.setCatImageFile} editingCatObj={category.editingCatObj} setEditingCatObj={category.setEditingCatObj}
          loadCategories={loadCategories} loadPosts={loadPosts} loadComments={loadComments}
          startEditCategory={startEditCategory} showToast={showToast}
        />
      )}
      {tab === 'comments' && (
        <BlogCommentsTab
          commentsError={data.commentsError} commentData={commentData} commentFilter={data.commentFilter} setCommentFilter={data.setCommentFilter}
          loadComments={loadComments} loadPosts={loadPosts}
        />
      )}
      {tab === 'settings' && (
        <BlogSettingsTab {...home} events={BLOG_NOTIFICATION_EVENTS} />
      )}
    </section>
  );
}
