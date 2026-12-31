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

import { useState } from 'react';
import { BLANK_PROPOSAL, toFields } from './proposalFields.js';
import type { EditedSubmission } from '../types.js';
import type { ProposalDraft } from './proposalFields.js';

/** The proposal being written or edited, and the files waiting to go with it. */
export default function useProposalDraft() {
  const [editing, setEditing] = useState<EditedSubmission | null>(null);
  const [fields, setFields] = useState(BLANK_PROPOSAL);
  const [queuedFiles, setQueuedFiles] = useState<File[]>([]);
  const setField = (name: keyof ProposalDraft, value: string) => setFields((cur) => ({ ...cur, [name]: value }));
  const reset = () => {
    setEditing(null);
    setFields(BLANK_PROPOSAL);
    setQueuedFiles([]);
  };
  const edit = (submission: EditedSubmission) => {
    setEditing(submission);
    setFields(toFields(submission));
    setQueuedFiles([]);
  };
  return { editing, setEditing, fields, setField, queuedFiles, setQueuedFiles, reset, edit };
}
