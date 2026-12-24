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

import { useCallback, useState } from 'react';
import { api, formatDate } from '../../core/api.js';
import LoadingSkeleton from '../../core/LoadingSkeleton.jsx';
import EmptyState from '../../core/EmptyState.jsx';
import { useToast } from '../../core/toast.jsx';
import LoadError from '../../core/LoadError.jsx';
import { usePagedList } from '../../core/usePagedList.js';
import { ComplaintStatusBadge } from './constants.jsx';
import BusyButton from '../../core/BusyButton.jsx';
import FormError from '../../core/FormError.jsx';

export default function MyComplaintsPage({ onNavigate }) {
  const showToast = useToast();
  const loadMine = useCallback(async () => (await api('/api/complaints/mine')).items || [], []);
  const mine = usePagedList(loadMine, { pageSize: Infinity });
  const { items, setItems, loading } = mine;
  const [replyById, setReplyById] = useState({});
  const [sendingId, setSendingId] = useState(null);
  const [replyErr, setReplyErr] = useState({});

  return (
    <div className="u-display-flex u-dir-column u-gap-16px">
      <div className="u-display-flex u-justify-space-between u-items-center u-wrap-wrap u-gap-10px">
        <div>
          <h1 className="u-m-0">My Reports</h1>
          <p className="muted u-m-4px-0-0">
            Code complaints you filed with your name. Anonymous complaints can be followed in the public Complaint Log Book.
          </p>
        </div>
        <button type="button" className="btn primary" onClick={() => onNavigate('complaints-file')}>
          + File a Code Complaint
        </button>
      </div>

      <div className="card">
        {mine.error && <LoadError message={mine.error} onRetry={mine.reload} />}
        {loading ? (
          <LoadingSkeleton variant="table" label="Loading your reports…" />
        ) : items.length === 0 ? !mine.error && (
          <EmptyState>You have not filed any code complaints yet.</EmptyState>
        ) : (
          <div className="u-display-grid u-gap-12px">
            {items.map((c) => (
              <div
                key={c.id}
                className="u-border-1px-solid-gray-200 u-radius-8px u-p-12px u-display-grid u-gap-6px"
              >
                <div className="u-display-flex u-justify-space-between u-items-center u-gap-8px">
                  <strong>{c.complaint_number} — {c.subject_property_address || c.ordinance_section || 'Complaint'}</strong>
                  <ComplaintStatusBadge status={c.status} />
                </div>
                <div className="muted u-fs-p8125rem">
                  Filed {formatDate(c.created_at)} · Ordinance: {c.ordinance_section || 'Unspecified'}
                </div>
                <div>{c.conduct_description}</div>
                {c.investigation_report && (
                  <div className="u-bg-slate-50 u-p-8px u-radius-6px u-fs-p8125rem">
                    <strong>Investigation Report:</strong> {c.investigation_report}
                  </div>
                )}
                {c.final_resolution && (
                  <div className="u-bg-green-50 u-p-8px u-radius-6px u-fs-p8125rem">
                    <strong>Final Resolution:</strong> {c.final_resolution}
                  </div>
                )}
                <div className="u-border-top-1px-solid-slate-100 u-pt-8px u-display-grid u-gap-6px">
                  <strong className="u-fs-75">Messages ({(c.messages || []).length})</strong>
                  {(c.messages || []).map((m) => (
                    <div key={m.id} className="u-bg-slate-50 u-p-6px-8px u-radius-6px u-fs-p8125rem">
                      <div className="u-display-flex u-justify-space-between u-mb-2px">
                        <strong>{m.sender_username || 'City Staff'}</strong>
                        <span className="muted u-fs-p6875rem">{formatDate(m.created_at)}</span>
                      </div>
                      <div className="u-white-space-pre-wrap">{m.body}</div>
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
                        const updated = await api(`/api/complaints/${c.id}/messages`, {
                          method: 'POST',
                          body: JSON.stringify({ body: txt, is_internal: false }),
                        });
                        setItems((prev) => prev.map((x) => (x.id === c.id ? updated : x)));
                        setReplyById((prev) => ({ ...prev, [c.id]: '' }));
                        showToast('Reply sent', 'ok');
                      } catch (err) {
                        setReplyErr((prev) => ({ ...prev, [c.id]: err }));
                      } finally {
                        setSendingId(null);
                      }
                    }}
                    className="u-display-flex u-gap-6px u-wrap-wrap"
                  >
                    <label className="labelled-field">
                      <span>Reply to city staff</span>
                      <input
                        aria-label={`Reply to city staff on ${c.complaint_number}`}
                        data-field="body"
                        className="u-grow u-minw-0"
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
    </div>
  );
}
