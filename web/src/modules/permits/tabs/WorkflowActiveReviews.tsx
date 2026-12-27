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
import Tag from '../../../core/Tag.jsx';
import BusyButton from '../../../core/BusyButton.jsx';
import type { WorkflowStep } from '../detailTypes.js';

/** The review steps waiting on somebody, each with its quick decisions. */
export default function WorkflowActiveReviews({ activeReviews, busy, patchStepStatus }: {
  activeReviews: WorkflowStep[]; busy: boolean; patchStepStatus: (stepId: number, status: string) => void;
}) {
  return (
    <div className="list-grid gap-below">
      {activeReviews.map((w) => {
        const who = w.department && w.assigned_to
          ? `${w.department} (${w.assigned_to})`
          : (w.department || w.assigned_to || 'Unassigned');
        return (
          <div
            key={`active-${w.id}`}
            className="item-row notice info"
          >
            <div>
              <div className="cluster-center">
                <Tag tone="info">
                  Outstanding: {who}
                </Tag>
                <strong>{w.step_name}</strong>
              </div>
              {w.notes && (
                <div className="muted fine-print">
                  {w.notes}
                </div>
              )}
            </div>
            <div className="actions">
              <BusyButton
                type="button"
                className="btn sm primary"
                busy={busy}
                onClick={() => patchStepStatus(w.id, 'approved')}
              >
                Approve Step
              </BusyButton>
              <BusyButton
                type="button"
                className="btn sm"
                busy={busy}
                onClick={() => patchStepStatus(w.id, 'revisions_required')}
              >
                Revisions Required
              </BusyButton>
            </div>
          </div>
        );
      })}
    </div>
  );
}
