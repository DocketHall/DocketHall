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
import { usePagedList } from '../records/shared/usePagedList.js';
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
    <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 10 }}>
        <div>
          <h1 style={{ margin: 0 }}>My Reports</h1>
          <p className="muted" style={{ margin: '4px 0 0' }}>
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
          <div style={{ display: 'grid', gap: 12 }}>
            {items.map((c) => (
              <div
                key={c.id}
                style={{ border: '1px solid var(--cd-gray-200)', borderRadius: 8, padding: 12, display: 'grid', gap: 6 }}
              >
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8 }}>
                  <strong>{c.complaint_number} — {c.subject_property_address || c.ordinance_section || 'Complaint'}</strong>
                  <ComplaintStatusBadge status={c.status} />
                </div>
                <div className="muted" style={{ fontSize: '.8125rem' }}>
                  Filed {formatDate(c.created_at)} · Ordinance: {c.ordinance_section || 'Unspecified'}
                </div>
                <div>{c.conduct_description}</div>
                {c.investigation_report && (
                  <div style={{ background: 'var(--cd-slate-50)', padding: 8, borderRadius: 6, fontSize: '.8125rem' }}>
                    <strong>Investigation Report:</strong> {c.investigation_report}
                  </div>
                )}
                {c.final_resolution && (
                  <div style={{ background: 'var(--cd-green-50)', padding: 8, borderRadius: 6, fontSize: '.8125rem' }}>
                    <strong>Final Resolution:</strong> {c.final_resolution}
                  </div>
                )}
                <div style={{ borderTop: '1px solid var(--cd-slate-100)', paddingTop: 8, display: 'grid', gap: 6 }}>
                  <strong style={{ fontSize: '.75rem' }}>Messages ({(c.messages || []).length})</strong>
                  {(c.messages || []).map((m) => (
                    <div key={m.id} style={{ background: 'var(--cd-slate-50)', padding: '6px 8px', borderRadius: 6, fontSize: '.8125rem' }}>
                      <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 2 }}>
                        <strong>{m.sender_username || 'City Staff'}</strong>
                        <span className="muted" style={{ fontSize: '.6875rem' }}>{formatDate(m.created_at)}</span>
                      </div>
                      <div style={{ whiteSpace: 'pre-wrap' }}>{m.body}</div>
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
                    style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}
                  >
                    <label className="labelled-field">
                      <span>Reply to city staff</span>
                      <input
                        aria-label={`Reply to city staff on ${c.complaint_number}`}
                        data-field="body"
                        style={{ flex: 1, minWidth: 0 }}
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
