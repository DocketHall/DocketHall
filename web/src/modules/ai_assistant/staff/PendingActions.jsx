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
    return <span className="muted" style={{ fontSize: '.74rem', fontWeight: 600 }}>✕ Cancelled</span>;
  }
  return (
    <div style={{ fontSize: '.76rem', whiteSpace: 'pre-wrap', overflowWrap: 'anywhere' }}>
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
      style={{
        marginTop: '.45rem',
        padding: '.45rem .55rem',
        background: 'var(--cd-slate-50)',
        border: '1px solid var(--cd-slate-300)',
        borderRadius: '6px',
      }}
    >
      <div style={{ fontSize: '.75rem', fontWeight: 700, color: 'var(--cd-slate-700)', marginBottom: '.25rem' }}>
        {m.pendingActions.length > 1 ? 'Proposed Changes (confirm each one, from the top):' : 'Proposed Change:'}
      </div>
      <ul style={{ margin: '0 0 .2rem 1.05rem', padding: 0, fontSize: '.78rem', color: 'var(--cd-slate-800)' }}>
        {m.pendingActions.map((pa, j) => {
          const name = pa.title || pa.summary;
          return (
            <li key={j} style={{ marginBottom: '.5rem' }}>
              <ProposedAction action={pa} />
              {pa.error && <div role="alert" style={{ color: 'var(--cd-red-800)' }}>{pa.error}</div>}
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
