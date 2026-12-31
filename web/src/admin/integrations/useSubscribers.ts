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
import { api } from '../../core/api.js';
import { confirmAction } from '../../core/ConfirmDialog.jsx';
import { usePagination } from '../../core/Pagination.jsx';
import type { ShowToast } from '../../core/toast.jsx';
import { useApi } from '../../core/useApi.js';
import { SETTINGS_FAILED } from './settingsPage.js';
import type { Subscriber, SubscriberData } from './types.js';
import type { SubscriberDataOut } from '../../core/apiTypes/index.js';

const NO_SUBSCRIBERS: SubscriberData = { topics: [], counts: {}, subscribers: [], total: 0, user_count: 0 };

export function useSubscribers(showToast: ShowToast) {
  const loaded = useApi<SubscriberDataOut>('/api/subscriptions', SETTINGS_FAILED);
  const subData = loaded.data ?? NO_SUBSCRIBERS;
  const [loadingSubs, setLoadingSubs] = useState(false);
  const subPg = usePagination(subData.subscribers, 25);

  const subTotal = subData.total ?? (subData.subscribers || []).length;

  async function loadMoreSubscribers() {
    setLoadingSubs(true);
    try {
      const more = await api<SubscriberDataOut>(`/api/subscriptions?offset=${subData.subscribers.length}`);
      loaded.change((now) => {
        const seen = new Set(now.subscribers.map((x) => x.id));
        return { ...now, total: more.total, subscribers: [...now.subscribers, ...more.subscribers.filter((x) => !seen.has(x.id))] };
      });
    } catch (err) {
      showToast((err as Error).message || 'Could not load more subscribers', 'error');
    } finally {
      setLoadingSubs(false);
    }
  }

  async function removeSubscriber(sub: Subscriber) {
    if (!(await confirmAction({
      title: `Remove ${sub.email}?`,
      message: `They stop receiving ${sub.topic_label} emails, and only they can subscribe again.`,
      confirmLabel: 'Remove',
      danger: true,
    }))) return;
    try {
      await api(`/api/subscriptions/${sub.id}`, { method: 'DELETE' });
      loaded.change((now) => ({
        ...now,
        total: Math.max(0, (now.total ?? now.subscribers.length) - 1),
        counts: { ...now.counts, [sub.topic]: Math.max(0, (now.counts?.[sub.topic] ?? 0) - 1) },
        subscribers: now.subscribers.filter((x) => x.id !== sub.id),
      }));
      showToast('Subscriber removed', 'ok');
    } catch (err) {
      showToast((err as Error).message || 'Could not remove the subscriber', 'error');
    }
  }

  return { subData, loadError: loaded.error, reload: loaded.reload, subPg, subTotal, loadingSubs, loadMoreSubscribers, removeSubscriber };
}

export type Subscribers = ReturnType<typeof useSubscribers>;
