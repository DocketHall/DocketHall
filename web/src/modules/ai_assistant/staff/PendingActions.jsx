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
import BusyButton from '../../../core/BusyButton.jsx';
import { ProposedAction } from './ProposedAction.jsx';

export default function PendingActions({ message: m, index: i, busy, handleConfirm, handleCancel }) {
  return (
    <div
      style={{
        marginTop: '.45rem',
        padding: '.45rem .55rem',
        background: 'var(--cd-slate-50)',
        border: '1px solid var(--cd-slate-300)',
        borderRadius: '6px',
      }}
    >
      <div style={{ fontSize: '.75rem', fontWeight: 700, color: 'var(--cd-slate-700)', marginBottom: '.25rem' }}>
        Proposed Changes:
      </div>
      <ul style={{ margin: '0 0 .45rem 1.05rem', padding: 0, fontSize: '.78rem', color: 'var(--cd-slate-800)' }}>
        {m.pendingActions.map((pa, j) => (
          <li key={j} style={{ marginBottom: '.35rem' }}>
            <ProposedAction action={pa} />
          </li>
        ))}
      </ul>
      {!m.resolvedState ? (
        <div style={{ display: 'flex', gap: '.4rem' }}>
          <BusyButton
            type="button"
            className="btn sm primary"
            busy={busy}
            onClick={() => handleConfirm(i, m.pendingActions)}
            style={{ fontSize: '.75rem' }}
          >
            Confirm
          </BusyButton>
          <BusyButton
            type="button"
            className="btn sm"
            busy={busy}
            onClick={() => handleCancel(i)}
            style={{ fontSize: '.75rem' }}
          >
            Cancel
          </BusyButton>
        </div>
      ) : (
        <span className="muted" style={{ fontSize: '.74rem', fontWeight: 600 }}>
          {m.resolvedState === 'confirmed' ? '✓ Confirmed' : '✕ Cancelled'}
        </span>
      )}
    </div>
  );
}
