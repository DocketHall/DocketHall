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

import { useState } from 'react';
import LoadError from '../../../core/LoadError.jsx';
import { useToast } from '../../../core/toast.jsx';
import { useOpenRecord, useTab } from '../../../core/address.js';
import { usePageTitle } from '../../../core/pageTitle.js';

import { BlogCategoriesTab, BlogCommentsTab, BlogSettingsTab } from './BlogSecondaryTabs.jsx';
import BlogManageHeader from './BlogManageHeader.jsx';
import BlogPostsTab from './BlogPostsTab.jsx';
import { useKeepFocus } from '../../../core/useKeepFocus.js';
import { useBlogData } from './useBlogData.js';
import { useCategoryFormState, usePostFormState } from './useBlogFormState.js';
import { useCategoryActions } from './useCategoryActions.js';
import { useHomeBlogSettings } from './useHomeBlogSettings.js';
import { usePostActions } from './usePostActions.js';
import {
  BLOG_NOTIFICATION_EVENTS, BLOG_TABS, COMMENT_POLICY_OPTIONS, POLICY_LABELS, RSS_POLICY_OPTIONS,
} from './blogFields.js';
import OpenProblem from '../../../core/OpenProblem.jsx';
import { useDetailFromUrl } from '../../../core/useDetailFromUrl.js';

/** The lists have every post and category, so there is no request for one. */
const notListed = () => Promise.reject(Object.assign(new Error(), { status: 404 }));

export default function BlogManagePage() {
  const keepRef = useKeepFocus();
  const [tab, setTab] = useTab('blog-manage', BLOG_TABS);
  const data = useBlogData();
  const post = usePostFormState(data.categories);
  const category = useCategoryFormState();
  const [saving, setSaving] = useState(false);
  const showToast = useToast();

  const home = useHomeBlogSettings(showToast);

  const [postId, openPost] = useOpenRecord('blog-manage/posts', { closed: 'blog-manage' });
  const [categoryId, openCategory] = useOpenRecord('blog-manage/categories');
  const postActions = usePostActions({ post, openPost, setSaving, showToast });
  const categoryActions = useCategoryActions({ category, openCategory, setSaving, showToast });
  const { categories, posts, commentData } = data;
  const { editPostId, postForm } = post;

  const openedPost = useDetailFromUrl({
    id: postId, selectedId: editPostId, items: posts, ready: data.postsLoaded,
    onOpen: postActions.showPost, onClose: () => postActions.showPost(null), fetchOne: notListed,
  });
  const openedCategory = useDetailFromUrl({
    id: categoryId, selectedId: category.editCatId, items: categories, ready: data.categoriesLoaded,
    onOpen: categoryActions.showCategory, onClose: () => categoryActions.showCategory(null), fetchOne: notListed,
  });

  const pendingCount = commentData.counts?.pending || 0;

  // The titles are keyed by tab, which the address decides.
  usePageTitle(editPostId ? `Editing: ${postForm.title}` : ({ posts: 'Posts', categories: 'Categories', comments: 'Comments', settings: 'Settings' } as Record<string, string>)[tab]);

  return (
    <section ref={keepRef} id="section-blog-manage">
      <BlogManageHeader tab={tab} setTab={setTab} postCount={posts.length} categoryCount={categories.length} pendingCount={pendingCount} />

      <OpenProblem opened={openedPost} what="post" />
      <OpenProblem opened={openedCategory} what="category" />
      {(tab === 'posts' || tab === 'categories') && data.categoriesError && (
        <LoadError what="Blog categories" message={data.categoriesError} onRetry={data.retryCategories} />
      )}
      {tab === 'posts' && (
        <BlogPostsTab post={post} data={data} saving={saving} showToast={showToast} actions={postActions} openPost={openPost} />
      )}

      {tab === 'categories' && data.categoriesLoaded && (
        <BlogCategoriesTab
          headingRef={category.catHeadingRef}
          categories={categories} editCatId={category.editCatId}
          catForm={category.catForm} setCatForm={category.setCatForm}
          COMMENT_POLICY_OPTIONS={COMMENT_POLICY_OPTIONS} RSS_POLICY_OPTIONS={RSS_POLICY_OPTIONS}
          POLICY_LABELS={POLICY_LABELS} saving={saving} handleSaveCategory={categoryActions.handleSaveCategory} formError={category.categoryError}
          resetCategoryForm={categoryActions.resetCategoryForm} catImageInputKey={category.catImageInputKey}
          setCatImageFile={category.setCatImageFile} editingCatObj={category.editingCatObj} setEditingCatObj={category.setEditingCatObj}
          startEditCategory={(c) => openCategory(c.id)} showToast={showToast}
        />
      )}
      {tab === 'comments' && (
        <BlogCommentsTab
          commentsError={data.commentsError} commentData={commentData} commentFilter={data.commentFilter} setCommentFilter={data.setCommentFilter}
          onRetry={data.retryComments}
        />
      )}
      {tab === 'settings' && (
        <BlogSettingsTab {...home} events={BLOG_NOTIFICATION_EVENTS} />
      )}
    </section>
  );
}
