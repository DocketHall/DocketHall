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
import type { ChatTurn, PendingAction } from '../types.js';

/** Confirm or cancel one proposed change of one reply. */
export type Decide = (msgIndex: number, actionIndex: number, othersWait: boolean) => void;

export type ReplyWithChanges = ChatTurn & { pendingActions: PendingAction[] };

/** What became of a change, once it was confirmed or cancelled. */
function Outcome({ action, onNavigate }: { action: PendingAction; onNavigate?: (route: string) => void }) {
  if (action.state === 'cancelled') {
    return <span className="muted small-text strong">✕ Cancelled</span>;
  }
  return (
    <div className="small-text wrap-anywhere keep-lines">
      <strong>{action.state === 'confirmed' ? '✓ Confirmed' : 'Not done'}</strong> {action.outcome}
      {action.route && (
        <button type="button" className="btn sm" onClick={() => onNavigate?.(action.route!)}>
          Open &rarr;
        </button>
      )}
    </div>
  );
}

/** The changes a reply proposes. Each is confirmed or cancelled on its own. */
interface PendingActionsProps {
  message: ReplyWithChanges;
  index: number;
  busy: boolean;
  handleConfirm: Decide;
  handleCancel: Decide;
  onNavigate?: (route: string) => void;
}

export default function PendingActions({ message: m, index: i, busy, handleConfirm, handleCancel, onNavigate }: PendingActionsProps) {
  const boxRef = useRef<HTMLDivElement>(null);
  const waiting = m.pendingActions.filter((pa) => !pa.state).length;
  const decide = (decision: Decide, j: number) => {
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
      className="surface box-pad small-text gap-above-sm"
    >
      <div className="kicker">
        {m.pendingActions.length > 1 ? 'Proposed Changes (confirm each one, from the top):' : 'Proposed Change:'}
      </div>
      <ul className="note-list small-text">
        {m.pendingActions.map((pa, j) => {
          const name = pa.title || pa.summary;
          return (
            <li key={j} className="gap-below-sm">
              <ProposedAction action={pa} />
              {pa.error && <div role="alert" className="text-error">{pa.error}</div>}
              {pa.state ? <Outcome action={pa} onNavigate={onNavigate} /> : (
                <div className="cluster">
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
