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
import { scrollBehavior, handleTabListKeyDown } from '../../../core/a11y.js';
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
import { guardNavigation } from '../../../core/unsavedChanges.js';
import type { UserPayload } from '../../../core/types.js';
import type { Notice, NoticeResponse } from '../types.js';

interface NoticesManagePageProps {
  me?: UserPayload | null;
  initialTab?: string;
  initialNoticeId?: number | null;
}

export default function NoticesManagePage({ me = null, initialTab = '', initialNoticeId = null }: NoticesManagePageProps) {
  const state = useNoticesState({ me, initialTab });
  const listed = useNoticesList(state);
  const editing = useNoticeEditing({ ...state, ...listed });
  const vm = { ...state, ...listed, ...editing };
  const {
    tab, setTab, editingId, setEditingId, setBaseForm, setForm, setStoredFile, setRespPanel, showToast, respPanel, responsesHeadingRef,
    items, list, overrideDialog, clearAttachment, stopEditing,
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

  useDetailFromUrl({
    initialId: initialNoticeId,
    selectedId: editingId,
    items,
    ready: list.loaded || Boolean(list.error),
    onOpen: (n: Notice) => startEdit(n, false),
    onClose: () => { if (editingId) stopEditing(); },
    fetchOne: (id: number) => api(`/api/notices/${id}`),
    onError: (err: Error) => showToast(err.message || 'That post could not be opened', 'error'),
  });

  async function openResponses(n: Notice) {
    try {
      const rows = await fetchAllPages(`/api/notices/${n.id}/responses`, { rowsOf: (answer: { items?: NoticeResponse[] }) => answer.items || [], maxPages: Infinity });
      setRespPanel({ notice: n, items: rows });
    } catch (err) {
      showToast((err as Error /* the request throws nothing else */).message || 'Failed to load responses', 'error');
    }
  }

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

      <div className="tabs" role="tablist" aria-label="Public notices sections" onKeyDown={handleTabListKeyDown}>
        <button role="tab" aria-selected={tab !== 'notifications'} tabIndex={tab !== 'notifications' ? 0 : -1} type="button" className={`btn sm${tab !== 'notifications' ? ' active' : ''}`} onClick={() => setTab('list')}>
          All Posts ({items.length}{list.hasMore ? '+' : ''})
        </button>
        <button role="tab" aria-selected={tab === 'notifications'} tabIndex={tab === 'notifications' ? 0 : -1} type="button" className={`btn sm${tab === 'notifications' ? ' active' : ''}`} onClick={() => setTab('notifications')}>
          Email Notifications
        </button>
      </div>
      {tab === 'create' && <NoticeForm vm={vm} />}

      {tab === 'list' && (
      <>
      <PostsCard vm={{ ...vm, startEdit, openResponses }} />

      {respPanel && <NoticeResponses respPanel={respPanel} setRespPanel={setRespPanel} responsesHeadingRef={responsesHeadingRef} />}
      </>
      )}

      {tab === 'notifications' && (
      <ModuleNotificationsCard
        moduleId="notices"
        title="News & Notices Email Notifications"
        events={NOTICE_NOTIFICATION_EVENTS as never[] /* the card is JavaScript, typed from its empty default */}
      />
      )}
      {overrideDialog}
    </section>
  );
}
