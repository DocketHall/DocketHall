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

import React, { useState } from 'react';
import { api } from '../../../core/api.js';
import { useToast } from '../../../core/toast.jsx';
import RequestChangesForm from '../RequestChangesForm.jsx';
import WorkflowActiveReviews from './WorkflowActiveReviews.jsx';
import WorkflowStepForm from './WorkflowStepForm.jsx';
import WorkflowStepsTable from './WorkflowStepsTable.jsx';
import PermitMessages from './PermitMessages.jsx';
import { FINISHED_STATUSES } from '../statuses.js';
import type { PermitDetail, StaffUser } from '../detailTypes.js';
import { inSentence } from '../../../core/words.js';
import type { PermitDetailOut } from '../../../core/apiTypes/index.js';

export function outstandingReviewTags(permit: Partial<Pick<PermitDetail, 'status' | 'workflow_steps'>> | null | undefined) {
  // Nothing is waited for on a finished permit, whatever its steps were left at.
  const steps = FINISHED_STATUSES.includes(permit?.status || '') ? [] : permit?.workflow_steps || [];
  return steps
    .filter((w) => w.status === 'in_progress' && (w.department || w.assigned_to))
    .map((w) => {
      const who = w.department && w.assigned_to
        ? `${w.department} (${w.assigned_to})`
        : (w.department || w.assigned_to);
      return {
        id: w.id,
        label: `Outstanding: ${who}`,
        stepName: w.step_name,
        assignedTo: w.assigned_to,
        department: w.department,
        notes: w.notes,
      };
    });
}

export default function PermitWorkflowTab({ permit, isManager, staffUsers = [], onUpdated }: {
  permit: PermitDetail; isManager?: boolean; staffUsers?: StaffUser[]; onUpdated: (permit: PermitDetail) => void;
}) {
  const [busy, setBusy] = useState(false);
  const [changesStepId, setChangesStepId] = useState<number | null>(null);
  const showToast = useToast();

  const workflow = permit.workflow_steps || [];
  const changesStep = workflow.find((w) => w.id === changesStepId);
  const activeReviews = FINISHED_STATUSES.includes(permit.status) ? [] : workflow.filter((w) => w.status === 'in_progress');

  async function patchStepStatus(stepId: number, nextStatus: string) {
    // The applicant has to be told what to change.
    if (nextStatus === 'revisions_required') {
      setChangesStepId(stepId);
      return;
    }
    setBusy(true);
    try {
      const updated = await api<PermitDetailOut>(`/api/permits/${permit.id}/workflow/${stepId}`, {
        method: 'PATCH',
        body: JSON.stringify({ status: nextStatus }),
      });
      onUpdated(updated);
      showToast(`Workflow step updated to ${inSentence('review_step_status', nextStatus)}`, 'ok');
    } catch (err) {
      showToast((err as Error).message || 'Failed to update workflow step', 'error');
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="stack-lg">
      <div className="card">
        <h2>{isManager ? 'Department Review Workflow' : 'Review Progress'}</h2>

        {isManager && activeReviews.length > 0 && <WorkflowActiveReviews activeReviews={activeReviews} busy={busy} patchStepStatus={patchStepStatus} />}

        {isManager && changesStep && (
          <div className="gap-below">
            <strong>Request changes: {changesStep.step_name}</strong>
            <RequestChangesForm key={changesStep.id} permit={permit} step={changesStep} onUpdated={onUpdated} onClose={() => setChangesStepId(null)} />
          </div>
        )}

        {isManager && <WorkflowStepForm permit={permit} staffUsers={staffUsers} busy={busy} setBusy={setBusy} onUpdated={onUpdated} />}

        <WorkflowStepsTable
          permit={permit} workflow={workflow} isManager={isManager} staffUsers={staffUsers} busy={busy} setBusy={setBusy}
          patchStepStatus={patchStepStatus} onUpdated={onUpdated}
        />
      </div>

      <PermitMessages permit={permit} isManager={isManager} busy={busy} setBusy={setBusy} onUpdated={onUpdated} />
    </div>
  );
}
