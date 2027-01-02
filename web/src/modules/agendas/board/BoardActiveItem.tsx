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
import BoardRollCall from './BoardRollCall.jsx';
import type { LiveBoard } from '../types.js';

interface BoardActiveItemProps {
  active: NonNullable<LiveBoard['active_item']>;
}

/** The item being voted on, with its tally and roll call. */
export default function BoardActiveItem({ active }: BoardActiveItemProps) {
  const tally = active.tally || { aye: 0, nay: 0, abstain: 0 };
  const rollCall = Array.isArray(active.minutes_roll_call) ? active.minutes_roll_call : [];
  return (
    <div className="box-pad surface gap-below">
      <div className="kicker">
        Item {active.position}{active.section ? ` · ${active.section}` : ''}
      </div>
      <h3 className="panel-title">
        {active.title}
      </h3>
      {active.recommended_motion && (
        <div className="small-text">
          <strong>Motion:</strong> {active.recommended_motion}
        </div>
      )}

      {/* Large Tally Counters */}
      <div className="cluster gap-above">
        <div className="grow box-pad box-success text-success">
          <div className="small-strong">AYE</div>
          <div className="stat-value-lg">{tally.aye}</div>
        </div>
        <div className="grow box-pad box-error text-error">
          <div className="small-strong">NAY</div>
          <div className="stat-value-lg">{tally.nay}</div>
        </div>
        <div className="grow box-pad box-warn text-warn">
          <div className="small-strong">ABSTAIN</div>
          <div className="stat-value-lg">{tally.abstain}</div>
        </div>
      </div>

      {(active.minutes_action || active.minutes_vote || active.minutes_motion_by) && (
        <div className="cluster-tight small-text gap-above-sm">
          {active.minutes_action && <span><strong>Action:</strong> {active.minutes_action}</span>}
          {active.minutes_vote && <span><strong>Vote:</strong> {active.minutes_vote}</span>}
          {active.minutes_motion_by && <span><strong>Motion:</strong> {active.minutes_motion_by}</span>}
          {active.minutes_second_by && <span><strong>Second:</strong> {active.minutes_second_by}</span>}
        </div>
      )}

      <BoardRollCall rollCall={rollCall} />
      {(active.motions ?? []).map((motion) => (
        <div key={motion.id} className="gap-above">
          <h4 className="plain-heading">Further motion: {motion.motion}</h4>
          <div className="cluster-tight small-text">
            {motion.minutes_action && <span><strong>Action:</strong> {motion.minutes_action}</span>}
            {motion.minutes_vote && <span><strong>Vote:</strong> {motion.minutes_vote}</span>}
            {motion.minutes_motion_by && <span><strong>Motion:</strong> {motion.minutes_motion_by}</span>}
            {motion.minutes_second_by && <span><strong>Second:</strong> {motion.minutes_second_by}</span>}
          </div>
          <BoardRollCall rollCall={motion.minutes_roll_call} />
        </div>
      ))}
    </div>
  );
}
