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

import React, { useMemo, useState } from 'react';
import CategoryHeader, { hasCategoryHeader } from './public/CategoryHeader.jsx';
import CategoryModal from './public/CategoryModal.jsx';
import FeedToolbar from './public/FeedToolbar.jsx';
import LiveEditBar from './public/LiveEditBar.jsx';
import PostList from './public/PostList.jsx';
import PostModal from './public/PostModal.jsx';
import PostView from './public/PostView.jsx';
import { useActivePostSlug } from './public/useActivePostSlug.js';
import { useBlogFeed } from './public/useBlogFeed.js';
import { useBlogPost } from './public/useBlogPost.js';
import type { UserPayload } from '../../../core/types.js';
import type { BlogCategory, ReadPost } from './types.js';
import { useCopyPostLink } from './public/useCopyPostLink.js';
import { usePostFocus } from './public/usePostFocus.js';
import { hasPermission } from '../../../core/roles.js';

interface BlogPublicTabProps {
  me?: UserPayload | null;
  initialPostSlug?: string;
  onSlugChange?: (slug: string) => void;
}

export default function BlogPublicTab({ me, initialPostSlug = '', onSlugChange }: BlogPublicTabProps) {
  const canManage = hasPermission(me, 'blog.manage');

  const [liveEdit, setLiveEdit] = useState(false);

  const [selectedCat, setSelectedCat] = useState('');
  const [selectedTag, setSelectedTag] = useState('');
  const [q, setQ] = useState('');

  const { activePostSlug, selectPostSlug } = useActivePostSlug(initialPostSlug, onSlugChange);
  const {
    categories, posts, postsPg, tags, loading, feedError, hasMore, moreBusy, loadFeed, loadMorePosts,
  } = useBlogFeed({ liveEdit, canManage, selectedCat, selectedTag, q });
  const { detail, detailLoading, detailError, reloadPost } = useBlogPost({ activePostSlug, canManage });

  const { postHeadingRef } = usePostFocus({
    activePostSlug, detail, detailLoading, loading,
    resultKey: `${q}|${selectedCat}|${selectedTag}`, postCount: posts.length,
  });
  const { copyMsg, copyPostLink } = useCopyPostLink(activePostSlug);

  const activeCategoryObj = useMemo(
    () => categories.find((c) => c.slug === selectedCat) || null,
    [categories, selectedCat]
  );

  // What is open for editing on the page itself.
  const [editedPost, setEditedPost] = useState<ReadPost | 'new' | null>(null);
  const [editedCategory, setEditedCategory] = useState<BlogCategory | null>(null);

  const canEdit = liveEdit && canManage;
  const filterByTag = (t: string) => {
    setSelectedTag(t);
    selectPostSlug('');
  };

  return (
    <div className="stack-lg">
      {canManage && <LiveEditBar liveEdit={liveEdit} setLiveEdit={setLiveEdit} onNewPost={() => setEditedPost('new')} />}

      <FeedToolbar
        q={q}
        setQ={setQ}
        filters={{
          categories, tags, selectedCat, setSelectedCat, selectedTag, setSelectedTag, selectPostSlug,
        }}
      />

      {!activePostSlug && hasCategoryHeader(activeCategoryObj, canEdit) && (
        <CategoryHeader activeCategoryObj={activeCategoryObj! /* or the header is only offered for editing */} canEdit={canEdit} onEdit={() => setEditedCategory(activeCategoryObj)} />
      )}

      {activePostSlug ? (
        <PostView
          detail={detail}
          loading={detailLoading}
          detailError={detailError}
          onRetry={reloadPost}
          headingRef={postHeadingRef}
          copyMsg={copyMsg}
          copyPostLink={copyPostLink}
          canEdit={canEdit}
          onEdit={setEditedPost}
          onBack={() => selectPostSlug('')}
          onTag={filterByTag}
          me={me}
        />
      ) : (
        <PostList
          loading={loading}
          feedError={feedError}
          loadFeed={loadFeed}
          posts={posts}
          postsPg={postsPg}
          canEdit={canEdit}
          onEdit={setEditedPost}
          onRead={selectPostSlug}
          hasMore={hasMore}
          moreBusy={moreBusy}
          loadMorePosts={loadMorePosts}
        />
      )}

      {editedPost && (
        <PostModal
          post={editedPost === 'new' ? null : editedPost}
          categories={categories}
          startsWith={{ category_id: String(activeCategoryObj?.id || categories[0]?.id || ''), author_name: me?.username || '' }}
          onClose={() => setEditedPost(null)}
          onSaved={(saved) => { if (activePostSlug && saved.slug) selectPostSlug(saved.slug); }}
        />
      )}

      {editedCategory && <CategoryModal category={editedCategory} onClose={() => setEditedCategory(null)} />}
    </div>
  );
}
