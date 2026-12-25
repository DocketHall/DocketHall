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
import { useCommentForm, type CommentMessage } from './public/useCommentForm.js';
import type { UserPayload } from '../../../core/types.js';
import type { CategoryModalForm, ModalSetter, PostModalForm } from './types.js';
import { useCopyPostLink } from './public/useCopyPostLink.js';
import { useLiveEditModals } from './public/useLiveEditModals.js';
import { usePostFocus } from './public/usePostFocus.js';
import { useSubscribe } from './public/useSubscribe.js';

interface BlogPublicTabProps {
  me?: UserPayload | null;
  initialPostSlug?: string;
  onSlugChange?: (slug: string) => void;
}

export default function BlogPublicTab({ me, initialPostSlug = '', onSlugChange }: BlogPublicTabProps) {
  const canManage = Boolean(
    me && Array.isArray(me.permissions) && (me.permissions.includes('*') || me.permissions.includes('blog.manage'))
  );

  const [liveEdit, setLiveEdit] = useState(false);

  const [selectedCat, setSelectedCat] = useState('');
  const [selectedTag, setSelectedTag] = useState('');
  const [q, setQ] = useState('');
  // Held here so that loading an article can clear it.
  const [cMsg, setCMsg] = useState<CommentMessage>({ text: '', isError: false });

  const { activePostSlug, selectPostSlug } = useActivePostSlug(initialPostSlug, onSlugChange);
  const {
    categories, posts, postsPg, tags, loading, feedError, hasMore, moreBusy, loadFeed, loadMorePosts,
  } = useBlogFeed({ liveEdit, canManage, selectedCat, selectedTag, q });
  const { detail, detailLoading, detailError, settledSlug, loadPostDetail } = useBlogPost({
    activePostSlug, canManage, setCMsg,
  });
  const commentForm = useCommentForm({ me, detail, loadPostDetail, cMsg, setCMsg });
  const subscribe = useSubscribe();

  const { postPending, postHeadingRef } = usePostFocus({
    activePostSlug, detail, detailLoading, settledSlug, loading,
    resultKey: `${q}|${selectedCat}|${selectedTag}`, postCount: posts.length,
  });
  const { copyMsg, copyPostLink } = useCopyPostLink(activePostSlug);

  const activeCategoryObj = useMemo(
    () => categories.find((c) => c.slug === selectedCat) || null,
    [categories, selectedCat]
  );

  const {
    postModal, setPostModal, catModal, setCatModal, modalBusy, modalErr,
    openNewPostModal, openEditPostModal, openEditCatModal, savePostModal, saveCatModal,
  } = useLiveEditModals({
    me, categories, activeCategoryObj, activePostSlug, selectPostSlug, loadFeed, loadPostDetail,
  });

  const canEdit = liveEdit && canManage;
  const filterByTag = (t: string) => {
    setSelectedTag(t);
    selectPostSlug('');
  };

  return (
    <div className="stack-lg">
      {canManage && <LiveEditBar liveEdit={liveEdit} setLiveEdit={setLiveEdit} onNewPost={openNewPostModal} />}

      <FeedToolbar
        q={q}
        setQ={setQ}
        subscribe={subscribe}
        filters={{
          categories, tags, liveEdit, selectedCat, setSelectedCat, selectedTag, setSelectedTag, selectPostSlug,
        }}
      />

      {!activePostSlug && hasCategoryHeader(activeCategoryObj, canEdit) && (
        <CategoryHeader activeCategoryObj={activeCategoryObj! /* or the header is only offered for editing */} canEdit={canEdit} onEdit={openEditCatModal} />
      )}

      {activePostSlug ? (
        <PostView
          detail={detail}
          postPending={postPending}
          detailError={detailError}
          loadPostDetail={loadPostDetail}
          headingRef={postHeadingRef}
          copyMsg={copyMsg}
          copyPostLink={copyPostLink}
          canEdit={canEdit}
          onEdit={openEditPostModal}
          onBack={() => selectPostSlug('')}
          onTag={filterByTag}
          commentForm={commentForm}
        />
      ) : (
        <PostList
          loading={loading}
          feedError={feedError}
          loadFeed={loadFeed}
          posts={posts}
          postsPg={postsPg}
          canEdit={canEdit}
          onEdit={openEditPostModal}
          onRead={selectPostSlug}
          hasMore={hasMore}
          moreBusy={moreBusy}
          loadMorePosts={loadMorePosts}
        />
      )}

      {postModal && (
        <PostModal
          postModal={postModal}
          setPostModal={setPostModal as ModalSetter<PostModalForm> /* the dialog is open only with a draft */}
          savePostModal={savePostModal}
          categories={categories}
          modalBusy={modalBusy}
          modalErr={modalErr}
        />
      )}

      {catModal && (
        <CategoryModal
          catModal={catModal}
          setCatModal={setCatModal as ModalSetter<CategoryModalForm>}
          saveCatModal={saveCatModal}
          modalBusy={modalBusy}
          modalErr={modalErr}
        />
      )}
    </div>
  );
}
