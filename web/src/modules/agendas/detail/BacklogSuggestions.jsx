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
import { formatDateOnly } from '../../../core/api.js';
import BusyButton from '../../../core/BusyButton.jsx';
import { holdFocus } from '../../../core/holdFocus.js';
import { recurrenceLabel } from '../backlog/agendaRules.js';

export default function BacklogSuggestions({ backlogMatches, busy, setPopupDismissed, assignBacklogItem }) {
  return (
    <div className="card u-bg-amber-50 u-border-color-amber-300 u-mb-100">
      <div className="between u-mb-50">
        <strong className="u-text-amber-800">
          {backlogMatches.length} scheduled / backlog item(s) ready for this agenda
        </strong>
        <button type="button" className="btn sm" aria-label="Dismiss backlog suggestions" onClick={(e) => { const restore = holdFocus(e.currentTarget); setPopupDismissed(true); restore(); }}>Dismiss</button>
      </div>
      <div className="u-display-flex u-dir-column u-gap-45">
        {backlogMatches.map(it => {
          const isRec = it.recurrence && it.recurrence !== 'none';
          const docCnt = (it.documents || []).length;
          const parts = [];
          if (isRec) parts.push(recurrenceLabel(it));
          if (it.target_date) parts.push(`Due: ${formatDateOnly(it.target_date)}`);
          if (it.assigned_to) parts.push(`Assigned: ${it.assigned_to}`);
          if (it.section) parts.push(it.section);
          if (docCnt) parts.push(`${docCnt} doc(s)`);
          return (
            <div key={it.id} className="between u-bg-white u-border-1px-solid-amber-200 u-radius-6px u-p-p45rem-p65rem u-gap-60">
              <div>
                <strong>{it.title}</strong>
                {parts.length > 0 && <span className="muted"> — {parts.join(' · ')}</span>}
              </div>
              <div className="actions">
                <BusyButton
                  type="button"
                  className="btn sm primary"
                  busy={busy}
                  aria-label={`Add to Agenda: ${it.title}`}
                  data-focus-group="backlog-add"
                  onClick={() => assignBacklogItem(it, isRec)}
                >
                  Add to Agenda
                </BusyButton>
                {!isRec && (
                  <BusyButton
                    type="button"
                    className="btn sm"
                    busy={busy}
                    aria-label={`Copy: ${it.title}`}
                    data-focus-group="backlog-copy"
                    onClick={() => assignBacklogItem(it, true)}
                  >
                    Copy
                  </BusyButton>
                )}
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
