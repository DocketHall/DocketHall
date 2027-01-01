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
import { allAyes, voteChange } from '../rollCall.js';
import type { RollCallVote } from '../types.js';
import type { ItemMinutes } from '../rollCall.js';

interface RollCallVotesProps {
  rollCall: RollCallVote[];
  values: ItemMinutes;
  setValues: (patch: Partial<ItemMinutes>) => void;
  attendance?: string;
}

export default function RollCallVotes({ rollCall, values, setValues, attendance }: RollCallVotesProps) {
  return (
    <>
      {rollCall.length > 0 && (
        <div className="gap-below">
          <div className="between gap-below-sm">
            <div className="small-text"><h4 className="plain-heading">Roll-Call Vote</h4></div>
            <button type="button" className="btn sm" onClick={() => setValues(allAyes(values, rollCall, attendance))}>All Ayes</button>
          </div>
          <div className="stack-sm">
            {rollCall.map((rc) => (
              <div key={rc.member} className="between box-pad-sm panel">
                <strong className="small-text">{rc.member}</strong>
                <div className="inline-group">
                  {['aye', 'nay', 'abstain', 'absent'].map((vk) => (
                    <button
                      key={vk}
                      type="button"
                      aria-pressed={rc.vote === vk}
                      aria-label={`${rc.member}: vote ${vk}`}
                      className={`btn sm${rc.vote === vk ? ' primary' : ''}`}
                      onClick={() => setValues(voteChange(values, rollCall, rc.member, vk))}
                    >
                      {vk[0].toUpperCase() + vk.slice(1)}
                    </button>
                  ))}
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

    </>
  );
}
