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

import CreatePanel from '../../../core/CreatePanel.jsx';
import BlogPostForm from './BlogPostForm.jsx';
import BlogPostList from './BlogPostList.jsx';
import type { ShowToast } from '../../../core/toast.jsx';
import type { useBlogData } from './useBlogData.js';
import type { usePostFormState } from './useBlogFormState.js';
import type { usePostActions } from './usePostActions.js';

interface BlogPostsTabProps {
  post: ReturnType<typeof usePostFormState>;
  data: ReturnType<typeof useBlogData>;
  saving: boolean;
  showToast: ShowToast;
  actions: ReturnType<typeof usePostActions>;
  openPost: (id: number) => void;
}

export default function BlogPostsTab({ post, data, saving, showToast, actions, openPost }: BlogPostsTabProps) {
  const { editPostId } = post;
  const { categories, posts } = data;
  return (
    <>
      <CreatePanel label="+ New Post" editing={Boolean(editPostId)} savedCount={posts.length}>
        <BlogPostForm
          post={post}
          categories={categories}
          saving={saving}
          showToast={showToast}
          handleSavePost={actions.handleSavePost}
          resetPostForm={actions.resetPostForm}
        />
      </CreatePanel>

      <BlogPostList data={data} startEditPost={(p) => openPost(p.id)} closeDeletedPost={actions.closeDeletedPost} />
    </>
  );
}
