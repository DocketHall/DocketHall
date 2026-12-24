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

import React, { useRef } from 'react';
import BusyButton from '../../../core/BusyButton.jsx';
import { ProposedAction } from './ProposedAction.jsx';

/** What became of a change, once it was confirmed or cancelled. */
function Outcome({ action, onNavigate }) {
  if (action.state === 'cancelled') {
    return <span className="muted u-fs-74 u-fw-600">✕ Cancelled</span>;
  }
  return (
    <div className="u-fs-76 u-white-space-pre-wrap u-overflow-wrap-anywhere">
      <strong>{action.state === 'confirmed' ? '✓ Confirmed' : 'Not done'}</strong> {action.outcome}
      {action.route && (
        <button type="button" className="btn sm" onClick={() => onNavigate?.(action.route)}>
          Open &rarr;
        </button>
      )}
    </div>
  );
}

/** The changes a reply proposes. Each is confirmed or cancelled on its own. */
export default function PendingActions({ message: m, index: i, busy, handleConfirm, handleCancel, onNavigate }) {
  const boxRef = useRef(null);
  const waiting = m.pendingActions.filter((pa) => !pa.state).length;
  const decide = (decision, j) => {
    // The buttons are replaced by a status line. While others wait, stay beside them.
    if (waiting > 1) boxRef.current?.focus();
    decision(i, j, waiting > 1);
  };
  return (
    <div
      ref={boxRef}
      role="group"
      aria-label="Proposed changes"
      tabIndex={-1}
      className="u-mt-45 u-p-p45rem-p55rem u-bg-slate-50 u-border-1px-solid-slate-300 u-radius-6px"
    >
      <div className="u-fs-75 u-fw-700 u-text-slate-700 u-mb-25">
        {m.pendingActions.length > 1 ? 'Proposed Changes (confirm each one, from the top):' : 'Proposed Change:'}
      </div>
      <ul className="u-m-0-0-p2rem-1p05rem u-p-0 u-fs-78 u-text-slate-800">
        {m.pendingActions.map((pa, j) => {
          const name = pa.title || pa.summary;
          return (
            <li key={j} className="u-mb-50">
              <ProposedAction action={pa} />
              {pa.error && <div role="alert" className="u-text-red-800">{pa.error}</div>}
              {pa.state ? <Outcome action={pa} onNavigate={onNavigate} /> : (
                <div className="flex gap-xs">
                  <BusyButton
                    type="button"
                    className="btn sm primary"
                    aria-label={`Confirm: ${name}`}
                    busy={busy}
                    onClick={() => decide(handleConfirm, j)}
                  >
                    Confirm
                  </BusyButton>
                  <BusyButton
                    type="button"
                    className="btn sm"
                    aria-label={`Cancel: ${name}`}
                    busy={busy}
                    onClick={() => decide(handleCancel, j)}
                  >
                    Cancel
                  </BusyButton>
                </div>
              )}
            </li>
          );
        })}
      </ul>
    </div>
  );
}
