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

import { useEffect } from 'react';
import { api, formatDate } from '../../core/api.js';
import LoadingSkeleton from '../../core/LoadingSkeleton.jsx';
import EmptyState from '../../core/EmptyState.jsx';
import { useToast } from '../../core/toast.jsx';
import LoadError from '../../core/LoadError.jsx';
import { listOf, refresh } from '../../core/loaded.js';
import { useOpenRecord } from '../../core/address.js';
import { useApi } from '../../core/useApi.js';
import BusyButton from '../../core/BusyButton.jsx';
import Form from '../../core/Form.jsx';
import { NOT_SENT, useAppForm } from '../../core/form.js';
import StatusBadge from '../../core/StatusBadge.jsx';
import type { Complaint, WorkOrder } from './types.js';
import NotFoundNote from '../../core/NotFoundNote.jsx';
import type { MyComplaintsOut, StaffComplaintOut } from '../../core/apiTypes/index.js';

type ServiceRequest = Pick<WorkOrder, 'work_order_number' | 'category' | 'location' | 'status'>;

function ReplyForm({ complaint: { id, complaint_number: number } }: { complaint: Complaint }) {
  const showToast = useToast();
  const form = useAppForm({
    values: { body: '' },
    blankAfter: true,
    send: async (values) => {
      const body = values.body.trim();
      if (!body) return NOT_SENT;
      return api<StaffComplaintOut>(`/api/complaints/${id}/messages`, { method: 'POST', body: JSON.stringify({ body, is_internal: false }) });
    },
    done: async () => {
      await refresh('/api/complaints');
      showToast('Reply sent', 'ok');
    },
  });
  return (
    <Form of={form} className="cluster">
      <label className="labelled-field">
        <span>Reply to city staff</span>
        <input aria-label={`Reply to city staff on ${number}`} className="grow" placeholder="Reply to city staff..." {...form.register('body')} />
      </label>
      <BusyButton
        type="submit"
        className="btn sm primary"
        aria-label={form.busy ? `Sending reply on ${number}` : `Send reply on ${number}`}
        busy={form.busy}
      >
        {form.busy ? 'Sending…' : 'Send'}
      </BusyButton>
    </Form>
  );
}

export default function MyComplaintsPage({ onNavigate }: { onNavigate: (section: string) => void }) {
  const mine = useApi<MyComplaintsOut>('/api/complaints/mine', { fallback: 'The list could not be loaded.' });
  const { loading } = mine;
  const items: Complaint[] = listOf(mine.data?.items);
  const requests: ServiceRequest[] = listOf(mine.data?.service_requests);
  const [linkedId] = useOpenRecord('my-complaints');
  const linkedIsListed = items.some((c) => c.id === linkedId);
  // An emailed link names one report: bring it into view once the list is there.
  useEffect(() => {
    if (!linkedIsListed) return;
    const heading = document.getElementById(`my-report-${linkedId}`);
    heading?.scrollIntoView?.();
    heading?.focus();
  }, [linkedIsListed, linkedId]);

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
        {!mine.asking && !mine.error && linkedId !== null && !linkedIsListed && <NotFoundNote what="report" />}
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
                  <ReplyForm complaint={c} />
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
