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

import BusyButton from '../../../core/BusyButton.jsx';
import FormError from '../../../core/FormError.jsx';
import { formatDate } from '../../../core/api.js';

export default function CaseMessages({ selected, msgText, setMsgText, msgInternal, setMsgInternal, error, actions }) {
  const { sendingMsg, handleSendMessage } = actions;
  return (
    <details open={(selected.messages || []).length > 0} style={{ borderTop: '1px solid var(--cd-gray-200)', paddingTop: 10 }}>
      <summary style={{ cursor: 'pointer', fontWeight: 700, fontSize: '.8125rem', marginBottom: 8 }}>
        Messages &amp; Resident Updates ({(selected.messages || []).length})
      </summary>
      <div style={{ display: 'grid', gap: 8 }}>
      {(selected.messages || []).map((m) => (
        <div
          key={m.id}
          style={{
            background: m.is_internal ? 'var(--cd-amber-100)' : 'var(--cd-slate-50)',
            border: '1px solid var(--cd-slate-200)',
            borderRadius: 6,
            padding: '6px 10px',
            fontSize: '.8125rem',
          }}
        >
          <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 2 }}>
            <strong>{m.sender_username} {m.is_internal ? '(Internal Note)' : ''}</strong>
            <span className="muted" style={{ fontSize: '.6875rem' }}>{formatDate(m.created_at)}</span>
          </div>
          <div style={{ whiteSpace: 'pre-wrap' }}>{m.body}</div>
        </div>
      ))}
      <form
        onSubmit={handleSendMessage}
        style={{ display: 'grid', gap: 6 }}
      >
        <label className="labelled-field">
          <span>Write an update</span>
          <textarea aria-label="Write an update for the complainant or an internal staff note"
            rows={2}
            placeholder="Write an update for the complainant or an internal staff note..."
            data-field="body"
            value={msgText}
            onChange={(e) => setMsgText(e.target.value)}
          />
        </label>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 8 }}>
          <label style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: '.8125rem' }}>
            <input
              type="checkbox"
              style={{ width: 'auto' }}
              checked={msgInternal}
              onChange={(e) => setMsgInternal(e.target.checked)}
            />
            <span>Internal note (hidden from resident &amp; public)</span>
          </label>
          <BusyButton type="submit" className="btn sm primary" busy={sendingMsg}>
            {sendingMsg ? 'Sending...' : 'Send Message'}
          </BusyButton>
        </div>
        <FormError error={error} />
      </form>
      </div>
    </details>
  );
}
