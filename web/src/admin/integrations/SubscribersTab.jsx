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
import { formatDate } from '../../core/api.js';
import BusyButton from '../../core/BusyButton.jsx';
import DataTable from '../../core/DataTable.jsx';
import EmptyState from '../../core/EmptyState.jsx';
import { BulletinComposer } from './IntegrationsCards.jsx';
import Pagination from '../../core/Pagination.jsx';

export default function SubscribersTab({ subscribers, loadError, showToast }) {
  const { subData, subPg, subTotal, loadingSubs, loadMoreSubscribers, removeSubscriber } = subscribers;
  return (
    <div className="card">
      <div className="between" style={{ marginBottom: '.75rem' }}>
        <div>
          <h2 style={{ margin: 0 }}>Public Alert Subscribers</h2>
          <p className="muted" style={{ margin: '4px 0 0' }}>
            Residents subscribed on the Public Portal for automatic email alerts when agendas, City Code sections, or public records are published.
          </p>
        </div>
        <div style={{ display: 'flex', gap: '.4rem', flexWrap: 'wrap' }}>
          {(subData.topics || []).map((t) => (
            <span key={t.id} className="badge active">
              {t.label}: {subData.counts?.[t.id] ?? 0}
            </span>
          ))}
        </div>
      </div>

      <BulletinComposer topics={subData.topics || []} showToast={showToast} />

      {!(subData.subscribers || []).length ? (
        !loadError && <EmptyState>No public subscribers yet.</EmptyState>
      ) : (
        <>
        <div role="region" tabIndex={0} aria-label="Public Alert Subscribers" style={{ overflowX: 'auto' }}>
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
                  <span className={`badge ${s.is_active ? 'active' : 'disabled'}`}>
                    {s.is_active ? 'Active' : 'Unsubscribed'}
                  </span>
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
        />
        {subData.subscribers.length < subTotal && (
          <div className="actions" style={{ marginTop: '.6rem' }}>
            <BusyButton type="button" className="btn sm" busy={loadingSubs} onClick={loadMoreSubscribers}>
              {loadingSubs ? 'Loading…' : 'Load more subscribers'}
            </BusyButton>
            <span className="muted" style={{ fontSize: '.85rem' }}>
              Showing {subData.subscribers.length} of {subTotal} subscriptions.
            </span>
          </div>
        )}
        </>
      )}
    </div>
  );
}
