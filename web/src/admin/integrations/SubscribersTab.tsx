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
import Tag from '../../core/Tag.jsx';
import { formatDate } from '../../core/api.js';
import { useFeature } from '../../core/features.js';
import DataTable from '../../core/DataTable.jsx';
import EmptyState from '../../core/EmptyState.jsx';
import { BulletinComposer, MailchimpImportCard } from './IntegrationsCards.jsx';
import Pagination from '../../core/Pagination.jsx';
import type { ShowToast } from '../../core/toast.jsx';
import type { Subscribers as SubscribersState } from './useSubscribers.js';

interface SubscribersTabProps {
  subscribers: SubscribersState;
  loadError?: string;
  showToast: ShowToast;
  onReload?: () => void | Promise<void>;
}

export default function SubscribersTab({ subscribers, loadError, showToast, onReload }: SubscribersTabProps) {
  const { subData, subPg, subTotal, loadingSubs, loadMoreSubscribers, removeSubscriber } = subscribers;
  const newslettersOn = useFeature('communications', 'newsletters');
  return (
    <div className="card">
      <div className="between gap-below">
        <div>
          <h2 className="flush">Public Alert Subscribers</h2>
          <p className="muted subtitle">
            Residents subscribed on the Public Portal for automatic email alerts when agendas, City Code sections, or public records are published.
          </p>
        </div>
        <div className="cluster">
          {(subData.topics || []).map((t) => (
            <Tag key={t.id} tone="ok">
              {t.label}: {subData.counts?.[t.id] ?? 0}
            </Tag>
          ))}
        </div>
      </div>

      <BulletinComposer topics={subData.topics || []} userCount={subData.user_count} showToast={showToast} />
      {newslettersOn && (
        <MailchimpImportCard
          topics={subData.topics || []}
          showToast={showToast}
          onImported={() => onReload?.()}
        />
      )}

      {!(subData.subscribers || []).length ? (
        !loadError && <EmptyState>No public subscribers yet.</EmptyState>
      ) : (
        <>
        <div role="region" tabIndex={0} aria-label="Public Alert Subscribers" className="scroll-x">
        <DataTable aria-label="Public Alert Subscribers">
          <thead>
            <tr><th scope="col">Email</th><th scope="col">Topic</th><th scope="col">Status</th><th scope="col">Subscribed</th><th scope="col">Action</th></tr>
          </thead>
          <tbody>
            {subPg.pageItems.map((s) => (
              <tr key={s.id}>
                <td>{s.email}</td>
                <td>{s.topic_label}</td>
                <td>
                  <Tag tone={s.is_active ? 'ok' : 'danger'}>
                    {s.is_active ? 'Active' : s.unsubscribed ? 'Unsubscribed' : 'Not confirmed'}
                  </Tag>
                </td>
                <td className="muted">{s.created_at ? formatDate(s.created_at) : '—'}</td>
                <td>
                  <button
                    type="button"
                    className="btn sm danger"
                    aria-label={`Remove subscriber ${s.email} from ${s.topic_label}`}
                    onClick={() => removeSubscriber(s)}
                  >
                    Remove
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </DataTable>
        </div>
        <Pagination
          page={subPg.page}
          totalPages={subPg.totalPages}
          totalItems={subPg.totalItems}
          pageSize={subPg.pageSize}
          onPageChange={subPg.setPage}
          onPageSizeChange={subPg.setPageSize}
          more={{ hasMore: subData.subscribers.length < subTotal, loading: loadingSubs, loadMore: loadMoreSubscribers, total: subTotal }}
        />
        </>
      )}
    </div>
  );
}
