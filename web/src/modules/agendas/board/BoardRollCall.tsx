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
import { voteStyle } from './boardChanges.js';
import type { RollCallVote } from '../types.js';

interface BoardRollCallProps {
  rollCall: RollCallVote[];
}

export default function BoardRollCall({ rollCall }: BoardRollCallProps) {
  return (
    <>
      {rollCall.length > 0 && (
        <div className="card-grid gap-above">
          {rollCall.map((rc, idx) => {
            const st = voteStyle(rc.vote);
            return (
              <div
                key={`${rc.member}-${idx}`}
                style={{
                  background: st.bg,
                  color: st.color,
                  border: `1px solid ${st.border}`,
                  borderRadius: '8px',
                  padding: '.5rem .65rem',
                  display: 'flex',
                  justifyContent: 'space-between',
                  alignItems: 'center',
                  fontWeight: 600,
                  fontSize: '.86rem',
                }}
              >
                <span>{rc.member}</span>
                <span>{st.label}</span>
              </div>
            );
          })}
        </div>
      )}
    </>
  );
}
