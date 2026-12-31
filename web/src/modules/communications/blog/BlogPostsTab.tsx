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
import OpenProblem from '../../../core/OpenProblem.jsx';
import { useViewFocus } from '../../../core/useViewFocus.js';
import BlogPostForm from './BlogPostForm.jsx';
import BlogPostList from './BlogPostList.jsx';
import type { BlogCategory, BlogPost } from './types.js';
import type { BlogPosts } from './useBlogData.js';
import { useFormRecord } from '../useFormRecord.js';

export default function BlogPostsTab({ categories, list }: { categories: BlogCategory[]; list: BlogPosts }) {
  const { record, visit, address, open, close, keep } = useFormRecord<BlogPost>('blog-manage/posts', { items: list.posts, ready: list.loaded, closed: 'blog-manage' });
  const headingRef = useViewFocus(record?.id);
  return (
    <>
      <OpenProblem opened={address} what="post" />
      <CreatePanel label="+ New Post" editing={Boolean(record)} savedCount={list.posts.length}>
        <BlogPostForm post={record} visit={visit} headingRef={headingRef} categories={categories} onKeep={keep} onClose={close} />
      </CreatePanel>

      <BlogPostList
        categories={categories}
        list={list}
        startEditPost={(p) => open(p.id)}
        closeDeletedPost={(id) => { if (id === record?.id) close(); }}
      />
    </>
  );
}
