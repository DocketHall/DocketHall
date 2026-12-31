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
import { api } from '../../core/api.js';
import TellApplicantForm from './TellApplicantForm.jsx';
import type { PermitSummary, WorkflowStep } from './types.js';
import type { PermitDetailOut } from '../../core/apiTypes/index.js';

interface RequestChangesFormProps {
  permit: Pick<PermitSummary, 'id'>;
  step?: Pick<WorkflowStep, 'id'> | null;
  onUpdated: (permit: PermitDetailOut) => void;
  onClose: () => void;
  within?: string;
}

/** Tells the applicant what to change and moves the permit to Needs Info. */
export default function RequestChangesForm({ permit, step = null, onUpdated, onClose, within }: RequestChangesFormProps) {
  const [path, body] = step
    ? [`/workflow/${step.id}`, (text: string) => ({ status: 'revisions_required', applicant_message: text })] as const
    : ['', (text: string) => ({ status: 'needs_info', review_notes: text })] as const;
  return (
    <TellApplicantForm
      question="What must the applicant change?"
      button="Send Request"
      done="Changes requested"
      save={(text) => api<PermitDetailOut>(`/api/permits/${permit.id}${path}`, { method: 'PATCH', body: JSON.stringify(body(text)) })}
      onUpdated={onUpdated}
      onClose={onClose}
      within={within}
    />
  );
}
