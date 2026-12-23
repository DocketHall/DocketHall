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

export default function BlogPostsTab({ post, data, saving, showToast, actions }) {
  const { editPostId } = post;
  const { categories, posts, loadPosts } = data;
  return (
    <>
      <CreatePanel label="+ New Post" editing={Boolean(editPostId)} savedCount={posts.length}>
        <BlogPostForm
          post={post}
          categories={categories}
          loadPosts={loadPosts}
          saving={saving}
          showToast={showToast}
          handleSavePost={actions.handleSavePost}
          resetPostForm={actions.resetPostForm}
        />
      </CreatePanel>

      <BlogPostList data={data} startEditPost={actions.startEditPost} />
    </>
  );
}
