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
import { fetchAllPages } from '../../../../core/fetchAllPages.js';
import { usePageTitle } from '../../../../core/pageTitle.js';
import { useToast } from '../../../../core/toast.jsx';
import { useEditAddress } from '../../../../core/useEditAddress.js';
import { useViewFocus } from '../../../../core/useViewFocus.js';
import type { Notice, NoticeResponse } from '../../types.js';
import NoticeResponses, { type ResponsePanel } from './NoticeResponses.jsx';
import PostsCard from './PostsCard.jsx';
import type { NoticesList } from './useNoticesList.js';

/** The list of posts, and under it the responses to one of them. */
export default function PostsAndResponses({ posts, startEdit }: { posts: NoticesList; startEdit: (notice: Notice) => void }) {
  const [respPanel, setRespPanel] = useState<ResponsePanel | null>(null);
  const responsesHeadingRef = useViewFocus(respPanel?.notice.id);
  const showToast = useToast();
  usePageTitle(respPanel && `Responses: ${respPanel.notice.title}`);

  async function openResponses(n: Notice) {
    try {
      const rows = await fetchAllPages(`/api/notices/${n.id}/responses`, { rowsOf: (answer: { items?: NoticeResponse[] }) => answer.items || [], maxPages: Infinity });
      setRespPanel({ notice: n, items: rows });
    } catch (err) {
      showToast((err as Error /* the request throws nothing else */).message || 'Failed to load responses', 'error');
    }
  }

  // Action Items and emails to staff open the answers to a bid or a job posting.
  useEditAddress('responses', { rows: posts.items, editingId: respPanel?.notice.id, open: openResponses, close: () => setRespPanel(null) });

  return (
    <>
      <PostsCard posts={posts} startEdit={startEdit} openResponses={openResponses} />

      {respPanel && <NoticeResponses respPanel={respPanel} setRespPanel={setRespPanel} responsesHeadingRef={responsesHeadingRef} />}
    </>
  );
}
