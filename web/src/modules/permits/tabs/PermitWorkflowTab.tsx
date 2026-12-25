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
import type { ComponentType } from 'react';
import type { PermitDetail, StaffUser, WorkflowStep } from '../detailTypes.js';

// The form is JavaScript, where the default `step = null` reads as never a step.
const ChangesForm = RequestChangesForm as ComponentType<{
  permit: PermitDetail; step?: WorkflowStep; onUpdated: (permit: PermitDetail) => void; onClose: () => void;
}>;

export function outstandingReviewTags(permit: Pick<PermitDetail, 'workflow_steps'> | null | undefined) {
  const steps = permit?.workflow_steps || [];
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
  const activeReviews = workflow.filter((w) => w.status === 'in_progress');

  async function patchStepStatus(stepId: number, nextStatus: string) {
    // The applicant has to be told what to change.
    if (nextStatus === 'revisions_required') {
      setChangesStepId(stepId);
      return;
    }
    setBusy(true);
    try {
      const updated = await api<PermitDetail>(`/api/permits/${permit.id}/workflow/${stepId}`, {
        method: 'PATCH',
        body: JSON.stringify({ status: nextStatus }),
      });
      onUpdated(updated);
      showToast(`Workflow step updated to ${nextStatus.replace('_', ' ')}`, 'ok');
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
            <ChangesForm key={changesStep.id} permit={permit} step={changesStep} onUpdated={onUpdated} onClose={() => setChangesStepId(null)} />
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
