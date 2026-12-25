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
import type { useCaseEntryActions } from './useCaseEntryActions.js';
import type { Complaint } from '../types.js';

export default function CaseMessages({ selected, msgText, setMsgText, msgInternal, setMsgInternal, error, actions }: {
  selected: Complaint;
  msgText: string;
  setMsgText: (text: string) => void;
  msgInternal: boolean;
  setMsgInternal: (internal: boolean) => void;
  error: unknown;
  actions: ReturnType<typeof useCaseEntryActions>;
}) {
  const { sendingMsg, handleSendMessage } = actions;
  return (
    <details open={(selected.messages || []).length > 0} className="divided">
      <summary className="disclosure gap-below-sm">
        Messages &amp; Resident Updates ({(selected.messages || []).length})
      </summary>
      <div className="stack-md">
      {(selected.messages || []).map((m) => (
        <div
          key={m.id}
          className={`${m.is_internal ? 'box-warn' : 'surface'} box-pad small-text`}
        >
          <div className="head-row">
            <strong>{m.sender_username} {m.is_internal ? '(Internal Note)' : ''}</strong>
            <span className="muted small-text">{formatDate(m.created_at)}</span>
          </div>
          <div className="keep-lines">{m.body}</div>
        </div>
      ))}
      <form
        onSubmit={handleSendMessage}
        className="stack-md"
      >
        <label className="labelled-field">
          <span>Write an update for the complainant or an internal staff note</span>
          <textarea
            rows={2}
            data-field="body"
            value={msgText}
            onChange={(e) => setMsgText(e.target.value)}
          />
        </label>
        <div className="cluster-between">
          <label className="check-option">
            <input
              type="checkbox"
              className="fit-width"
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
