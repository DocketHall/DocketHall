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
    <details open={(selected.messages || []).length > 0} className="u-border-top-1px-solid-gray-200 u-padding-top-10px">
      <summary className="u-cursor-pointer u-font-weight-700 u-font-size-13px u-margin-bottom-8px">
        Messages &amp; Resident Updates ({(selected.messages || []).length})
      </summary>
      <div className="u-display-grid u-gap-8px">
      {(selected.messages || []).map((m) => (
        <div
          key={m.id}
          className="u-border-1px-solid-slate-200 u-border-radius-6px u-padding-6px-10px u-font-size-13px" style={{ background: m.is_internal ? 'var(--c-amber-100)' : 'var(--c-slate-50)' }}
        >
          <div className="u-display-flex u-justify-content-space-between u-margin-bottom-2px">
            <strong>{m.sender_username} {m.is_internal ? '(Internal Note)' : ''}</strong>
            <span className="muted u-font-size-11px">{formatDate(m.created_at)}</span>
          </div>
          <div className="u-white-space-pre-wrap">{m.body}</div>
        </div>
      ))}
      <form
        onSubmit={handleSendMessage}
        className="u-display-grid u-gap-6px"
      >
        <textarea aria-label="Write an update for the complainant or an internal staff note"
          rows={2}
          placeholder="Write an update for the complainant or an internal staff note..."
          data-field="body"
          value={msgText}
          onChange={(e) => setMsgText(e.target.value)}
        />
        <div className="u-display-flex u-justify-content-space-between u-align-items-center u-flex-wrap-wrap u-gap-8px">
          <label className="u-display-flex u-align-items-center u-gap-6px u-font-size-13px">
            <input
              type="checkbox"
              className="u-width-auto"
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
