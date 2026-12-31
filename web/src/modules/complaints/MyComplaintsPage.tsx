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

import { useCallback, useEffect, useState } from 'react';
import { api, formatDate } from '../../core/api.js';
import LoadingSkeleton from '../../core/LoadingSkeleton.jsx';
import EmptyState from '../../core/EmptyState.jsx';
import { useToast } from '../../core/toast.jsx';
import LoadError from '../../core/LoadError.jsx';
import { usePagedList } from '../../core/usePagedList.js';
import BusyButton from '../../core/BusyButton.jsx';
import FormError from '../../core/FormError.jsx';
import StatusBadge from '../../core/StatusBadge.jsx';
import type { Complaint, WorkOrder } from './types.js';
import NotFoundNote from '../../core/NotFoundNote.jsx';
import type { MyComplaintsOut, StaffComplaintOut } from '../../core/apiTypes/index.js';

type ServiceRequest = Pick<WorkOrder, 'work_order_number' | 'category' | 'location' | 'status'>;

export default function MyComplaintsPage({ onNavigate, initialId }: { onNavigate: (section: string) => void; initialId?: number }) {
  const showToast = useToast();
  const [requests, setRequests] = useState<ServiceRequest[]>([]);
  const loadMine = useCallback(async (): Promise<Complaint[]> => {
    const data = await api<MyComplaintsOut>('/api/complaints/mine');
    setRequests(data.service_requests || []);
    return data.items || [];
  }, []);
  const mine = usePagedList(loadMine, { pageSize: Infinity });
  const { loading } = mine;
  const setItems = mine.setItems;
  const items: Complaint[] = mine.items;
  // An emailed link names one report: bring it into view once the list is there.
  useEffect(() => {
    if (loading || !initialId) return;
    const heading = document.getElementById(`my-report-${initialId}`);
    heading?.scrollIntoView?.();
    heading?.focus();
  }, [loading, initialId]);
  const [replyById, setReplyById] = useState<Record<number, string>>({});
  const [sendingId, setSendingId] = useState<number | null>(null);
  const [replyErr, setReplyErr] = useState<Record<number, unknown>>({});

  return (
    <div className="stack-lg">
      <div className="cluster-between">
        <div>
          <h1 className="flush">My Reports</h1>
          <p className="muted gap-above-sm flush-bottom">
            Code complaints you filed with your name, signed in or with your verified email address. Anonymous complaints can be followed in the public Complaint Log Book. 311 requests sent with your verified email address are listed below them.
          </p>
        </div>
        <button type="button" className="btn primary" onClick={() => onNavigate('complaints-file')}>
          + File a Code Complaint
        </button>
      </div>

      <div className="card">
        {!loading && !mine.error && Boolean(initialId) && !items.some((c) => c.id === initialId) && <NotFoundNote what="report" />}
        {mine.error && <LoadError message={mine.error} onRetry={mine.reload} />}
        {loading ? (
          <LoadingSkeleton variant="table" label="Loading your reports…" />
        ) : items.length === 0 ? !mine.error && (
          <EmptyState>You have not filed any code complaints yet.</EmptyState>
        ) : (
          <div className="stack">
            {items.map((c) => (
              <div
                key={c.id}
                className="panel box-pad stack-md"
              >
                <div className="between">
                  <h2 id={`my-report-${c.id}`} tabIndex={-1} className="plain-heading">{c.complaint_number} — {c.subject_property_address || c.ordinance_section || 'Complaint'}</h2>
                  <StatusBadge kind="complaint_status" status={c.status} />
                </div>
                <div className="muted small-text">
                  Filed {formatDate(c.created_at)} · Ordinance: {c.ordinance_section || 'Unspecified'}
                </div>
                <div>{c.conduct_description}</div>
                {c.investigation_report && (
                  <div className="surface box-pad small-text">
                    <strong>Investigation Report:</strong> {c.investigation_report}
                  </div>
                )}
                {c.final_resolution && (
                  <div className="box-success box-pad small-text">
                    <strong>Final Resolution:</strong> {c.final_resolution}
                  </div>
                )}
                <div className="divided list-grid">
                  <div className="small-text"><h3 className="plain-heading">Messages ({(c.messages || []).length})</h3></div>
                  {(c.messages || []).map((m) => (
                    <div key={m.id} className="surface box-pad small-text">
                      <div className="head-row">
                        <strong>{m.sender_username || 'City Staff'}</strong>
                        <span className="muted small-text">{formatDate(m.created_at)}</span>
                      </div>
                      <div className="keep-lines">{m.body}</div>
                    </div>
                  ))}
                  <form
                    onSubmit={async (e) => {
                      e.preventDefault();
                      const txt = (replyById[c.id] || '').trim();
                      if (!txt) return;
                      setSendingId(c.id);
                      setReplyErr((prev) => ({ ...prev, [c.id]: null }));
                      try {
                        const updated = await api<StaffComplaintOut>(`/api/complaints/${c.id}/messages`, {
                          method: 'POST',
                          body: JSON.stringify({ body: txt, is_internal: false }),
                        });
                        setItems((prev: Complaint[]) => prev.map((x) => (x.id === c.id ? updated : x)));
                        setReplyById((prev) => ({ ...prev, [c.id]: '' }));
                        showToast('Reply sent', 'ok');
                      } catch (err) {
                        setReplyErr((prev) => ({ ...prev, [c.id]: err }));
                      } finally {
                        setSendingId(null);
                      }
                    }}
                    className="cluster"
                  >
                    <label className="labelled-field">
                      <span>Reply to city staff</span>
                      <input
                        aria-label={`Reply to city staff on ${c.complaint_number}`}
                        data-field="body"
                        className="grow"
                        placeholder="Reply to city staff..."
                        value={replyById[c.id] || ''}
                        onChange={(e) => { const { value } = e.target; setReplyById((prev) => ({ ...prev, [c.id]: value })); }}
                      />
                    </label>
                    <BusyButton
                      type="submit"
                      className="btn sm primary"
                      aria-label={sendingId === c.id ? `Sending reply on ${c.complaint_number}` : `Send reply on ${c.complaint_number}`}
                      busy={sendingId === c.id}
                    >
                      {sendingId === c.id ? 'Sending…' : 'Send'}
                    </BusyButton>
                    <FormError error={replyErr[c.id]} />
                  </form>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      {requests.length > 0 && (
        <div className="card stack">
          <h2 className="flush">311 Service Requests</h2>
          {requests.map((r) => (
            <div key={r.work_order_number} className="panel box-pad between">
              <div>
                <h3 className="plain-heading">{r.work_order_number}</h3>
                <div className="muted small-text">{[r.category, r.location].filter(Boolean).join(' · ')}</div>
              </div>
              <StatusBadge kind="work_order_status" status={r.status} />
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
