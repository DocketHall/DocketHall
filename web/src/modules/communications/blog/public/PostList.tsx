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

import React from 'react';
import BusyButton from '../../../../core/BusyButton.jsx';
import EmptyState from '../../../../core/EmptyState.jsx';
import LoadingSkeleton from '../../../../core/LoadingSkeleton.jsx';
import Pagination from '../../../../core/Pagination.jsx';
import PostCard from './PostCard.jsx';
import type { BlogPost } from '../types.js';
import type { useBlogFeed } from './useBlogFeed.js';

type PostListProps = Pick<ReturnType<typeof useBlogFeed>,
  'loading' | 'feedError' | 'loadFeed' | 'posts' | 'postsPg' | 'hasMore' | 'moreBusy' | 'loadMorePosts'> & {
  canEdit: boolean;
  onEdit: (post: BlogPost) => void;
  onRead: (slug: string) => void;
};

export default function PostList({
  loading,
  feedError,
  loadFeed,
  posts,
  postsPg,
  canEdit,
  onEdit,
  onRead,
  hasMore,
  moreBusy,
  loadMorePosts,
}: PostListProps) {
  if (loading) {
    return <div className="card"><LoadingSkeleton variant="table" label="Loading blog articles…" /></div>;
  }
  if (feedError && posts.length === 0) {
    return (
      <div className="card">
        <div role="alert" className="error-msg flush">
          Blog posts could not be loaded: {feedError}{' '}
          <button type="button" className="btn sm" onClick={loadFeed}>Try Again</button>
        </div>
      </div>
    );
  }
  if (posts.length === 0) {
    return <div className="card"><EmptyState>No published blog posts match your filters yet.</EmptyState></div>;
  }
  return (
    <>
      <div className="card-grid">
        {postsPg.pageItems.map((p: BlogPost) => (
          <PostCard key={p.id} p={p} canEdit={canEdit} onEdit={onEdit} onRead={onRead} />
        ))}
      </div>
      {(postsPg.totalPages > 1 || feedError || hasMore) && (
        <div className="card flush-bottom">
          <Pagination
            page={postsPg.page}
            totalPages={postsPg.totalPages}
            totalItems={postsPg.totalItems}
            pageSize={postsPg.pageSize}
            onPageChange={postsPg.setPage}
            onPageSizeChange={postsPg.setPageSize}
            pageSizeOptions={[12, 24, 48]}
          />
          {feedError && <div role="alert" className="error-msg">{feedError}</div>}
          {hasMore && (
            <div className="actions gap-above">
              <BusyButton className="btn sm" busy={moreBusy} onClick={loadMorePosts}>
                {moreBusy ? 'Loading…' : 'Load Older Posts'}
              </BusyButton>
              <span className="muted small-text">Showing the first {posts.length} posts.</span>
            </div>
          )}
        </div>
      )}
    </>
  );
}
