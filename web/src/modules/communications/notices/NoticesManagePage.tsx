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

import { api } from '../../../core/api.js';
import TabList from '../../../core/TabList.jsx';
import { scrollBehavior } from '../../../core/a11y.js';
import ModuleNotificationsCard from '../../../core/ModuleNotificationsCard.jsx';
import { pushAppUrl } from '../../../core/useUrlTab.js';
import { useDetailFromUrl } from '../../../core/useDetailFromUrl.js';
import { fetchAllPages } from '../../../core/fetchAllPages.js';
import { noticeToForm, NOTICE_NOTIFICATION_EVENTS } from './manage/constants.js';
import { useNoticesState } from './manage/useNoticesState.js';
import { useNoticesList } from './manage/useNoticesList.js';
import { useNoticeEditing } from './manage/useNoticeEditing.js';
import NoticeForm from './manage/NoticeForm.jsx';
import PostsCard from './manage/PostsCard.jsx';
import NoticeResponses from './manage/NoticeResponses.jsx';
import { useEditAddress } from '../../../core/useEditAddress.js';
import { guardNavigation } from '../../../core/unsavedChanges.js';
import type { Notice, NoticeResponse } from '../types.js';
import LoadingSkeleton from '../../../core/LoadingSkeleton.jsx';
import OpenProblem from '../../../core/OpenProblem.jsx';
import type { StaffNoticeOut } from '../../../core/apiTypes/index.js';

interface NoticesManagePageProps {
  initialTab?: string;
  initialNoticeId?: number | null;
}

export default function NoticesManagePage({ initialTab = '', initialNoticeId = null }: NoticesManagePageProps) {
  const state = useNoticesState({ initialTab });
  const listed = useNoticesList(state);
  const editing = useNoticeEditing({ ...state, ...listed });
  const vm = { ...state, ...listed, ...editing };
  const {
    tab, setTab, editingId, setEditingId, setBaseForm, setForm, setStoredFile, setRespPanel, showToast, respPanel, responsesHeadingRef,
    items, list, clearAttachment, stopEditing,
  } = vm;

  function startEdit(n: Notice, pushUrl = true) {
    if (editingId !== n.id) {
      clearAttachment();
      setEditingId(n.id);
      setBaseForm(noticeToForm(n));
      setForm(noticeToForm(n));
      setStoredFile(n.attachment_filename || '');
    }
    setTab('create', { skipUrl: true });
    const target = `/app/notices-manage/${n.id}`;
    if (pushUrl && location.pathname !== target) pushAppUrl(target);
    window.scrollTo({ top: 0, behavior: scrollBehavior() });
  }

  const opened = useDetailFromUrl({
    initialId: initialNoticeId,
    selectedId: editingId,
    items,
    ready: !list.asking, // a post opens as it is now, not as it was listed a while ago
    onOpen: (n: Notice) => startEdit(n, false),
    onClose: () => { if (editingId) stopEditing(); },
    fetchOne: (id: number) => api<StaffNoticeOut>(`/api/notices/${id}`),
  });

  const notOpened = opened.missing || Boolean(opened.failed);

  async function openResponses(n: Notice) {
    try {
      const rows = await fetchAllPages(`/api/notices/${n.id}/responses`, { rowsOf: (answer: { items?: NoticeResponse[] }) => answer.items || [], maxPages: Infinity });
      setRespPanel({ notice: n, items: rows });
    } catch (err) {
      showToast((err as Error /* the request throws nothing else */).message || 'Failed to load responses', 'error');
    }
  }

  // Action Items and emails to staff open the answers to a bid or a job posting.
  useEditAddress('responses', { rows: items, editingId: respPanel?.notice.id, open: openResponses, close: () => setRespPanel(null) });

  return (
    <section id="section-notices-manage">
      <div className="between gap-below">
        <h1 className="flush">News, Notices, Bids &amp; Jobs</h1>
        <div className="actions">
          {tab !== 'create' && (
            <button type="button" className="btn primary" onClick={() => guardNavigation(() => { if (editingId) stopEditing(); setTab('create'); })}>
              + Create Post
            </button>
          )}
          <a href="/notices" target="_blank" rel="noreferrer" className="btn sm">View Public Notices<span className="sr-only"> (opens in new tab)</span></a>
        </div>
      </div>

      <TabList
        label="Public notices sections"
        tab={tab === 'notifications' ? tab : 'list'}
        onTab={setTab}
        tabs={[
          ['list', `All Posts (${items.length}${list.hasMore ? '+' : ''})`],
          ['notifications', 'Email Notifications'],
        ]}
      />
      <OpenProblem opened={opened} what="post" />
      {tab === 'create' && opened.opening && <LoadingSkeleton label="Loading the post…" />}
      {tab === 'create' && !opened.opening && !notOpened && <NoticeForm vm={vm} />}

      {(tab === 'list' || notOpened) && (
      <>
      <PostsCard vm={{ ...vm, startEdit, openResponses }} />

      {respPanel && <NoticeResponses respPanel={respPanel} setRespPanel={setRespPanel} responsesHeadingRef={responsesHeadingRef} />}
      </>
      )}

      {tab === 'notifications' && (
      <ModuleNotificationsCard
        moduleId="notices"
        title="News & Notices Email Notifications"
        events={NOTICE_NOTIFICATION_EVENTS}
      />
      )}
    </section>
  );
}
