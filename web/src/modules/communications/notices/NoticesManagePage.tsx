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
import ModuleNotificationsCard from '../../../core/ModuleNotificationsCard.jsx';
import { useTab } from '../../../core/address.js';
import { usePageTitle } from '../../../core/pageTitle.js';
import { useViewFocus } from '../../../core/useViewFocus.js';
import { NOTICE_NOTIFICATION_EVENTS, NOTICE_TABS } from './manage/constants.js';
import { useNoticesList } from './manage/useNoticesList.js';
import NoticeForm from './manage/NoticeForm.jsx';
import PostsAndResponses from './manage/PostsAndResponses.jsx';
import { useFormRecord } from '../useFormRecord.js';
import type { Notice } from '../types.js';
import LoadingSkeleton from '../../../core/LoadingSkeleton.jsx';
import OpenProblem from '../../../core/OpenProblem.jsx';
import type { StaffNoticeOut } from '../../../core/apiTypes/index.js';

export default function NoticesManagePage() {
  const [tab, setTab] = useTab('notices-manage', NOTICE_TABS, { ofRecord: 'create' });
  const posts = useNoticesList();
  const { items, list } = posts;
  const { record, visit, address, open, keep } = useFormRecord<Notice>('notices-manage', {
    items,
    ready: !list.asking, // a post opens as it is now, not as it was listed a while ago
    fetchOne: (id) => api<StaffNoticeOut>(`/api/notices/${id}`),
  });
  const headingRef = useViewFocus(tab === 'create' ? record?.id || 'new' : null);
  const notOpened = address.missing || Boolean(address.failed);

  // The list adds whose responses are open.
  usePageTitle({ list: '', create: record ? `Edit: ${record.title}` : 'Create Post', notifications: 'Email Notifications' }[tab]);

  return (
    <section id="section-notices-manage">
      <div className="between gap-below">
        <h1 className="flush">News, Notices, Bids &amp; Jobs</h1>
        <div className="actions">
          {tab !== 'create' && (
            <button type="button" className="btn primary" onClick={() => setTab('create')}>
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
      <OpenProblem opened={address} what="post" />
      {tab === 'create' && address.opening && <LoadingSkeleton label="Loading the post…" />}
      {tab === 'create' && !address.opening && !notOpened && (
        <NoticeForm key={visit} notice={record} headingRef={headingRef} onKeep={keep} onClose={(options) => setTab('list', options)} />
      )}

      {(tab === 'list' || notOpened) && <PostsAndResponses posts={posts} startEdit={(n) => open(n.id)} />}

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
