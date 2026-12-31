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
import Field from '../../../core/Field.jsx';
import type { EditedSubmission, TargetAgenda } from '../types.js';
import MoreDetails from '../MoreDetails.jsx';
import type { ReactNode } from 'react';
import { ANOTHER_DATE, meetingChoice, toFields } from './proposalFields.js';
import type { ProposalDraft } from './proposalFields.js';

interface ProposalFieldsProps {
  fields: ProposalDraft;
  setField: (name: keyof ProposalDraft, value: string) => void;
  editing: EditedSubmission | null;
  targets: TargetAgenda[];
  /** Something in the folded part needs attention. */
  hasError: boolean;
  /** The attachments, which come before the folded part. */
  children: ReactNode;
}

/** A title and why it matters are enough. Staff can fill in the rest. */
export default function ProposalFields({ fields, setField, editing, targets, hasError, children }: ProposalFieldsProps) {
  const saved = editing ? toFields(editing) : null;
  const moreOpen = hasError || Boolean(saved && (saved.section || saved.motion || saved.fiscal));
  const chooseMeeting = (choice: string) => {
    setField('targetAgendaId', choice);
    // Or the proposal would ask for one meeting and another day.
    if (choice !== ANOTHER_DATE) { setField('targetDate', ''); setField('targetNote', ''); }
  };
  return (
    <>
      <div className="row gap-below">
        <Field label="Item Title" className="field-main" required>
          <input id="cs-title" placeholder="e.g. Resolution Supporting Park Trail Grant" value={fields.title} onChange={(e) => setField('title', e.target.value)} />
        </Field>
      </div>
      <div className="field gap-below">
        <label htmlFor="cs-desc">Description / Background</label>
        <textarea id="cs-desc" rows={3} placeholder="e.g., Why this item is needed, who it affects, and any background for the council packet..." value={fields.description} onChange={(e) => setField('description', e.target.value)} />
      </div>
      <div className="row gap-below">
        <div className="field field-md">
          <label htmlFor="cs-target-agenda">Requested Agenda (optional)</label>
          <select id="cs-target-agenda" value={fields.targetAgendaId} onChange={(e) => chooseMeeting(e.target.value)}>
            <option value="">Any upcoming agenda</option>
            {editing?.target_agenda_id && !targets.some(a => a.id === editing.target_agenda_id) && (
              <option value={editing.target_agenda_id}>{editing.target_agenda_title || 'Previously requested agenda'} (no longer open)</option>
            )}
            {targets.map(a => (
              <option key={a.id} value={a.id}>{meetingChoice(a)}</option>
            ))}
            <option value={ANOTHER_DATE}>Another date…</option>
          </select>
        </div>
        {fields.targetAgendaId === ANOTHER_DATE && (
          <>
            <div className="field">
              <label htmlFor="cs-target-date">Requested Meeting Date (optional)</label>
              <input id="cs-target-date" type="date" value={fields.targetDate} onChange={(e) => setField('targetDate', e.target.value)} />
            </div>
            <div className="field field-md">
              <label htmlFor="cs-target-note">Timing Note (optional)</label>
              <input id="cs-target-note" placeholder="e.g. Before the budget hearing" value={fields.targetNote} onChange={(e) => setField('targetNote', e.target.value)} />
            </div>
          </>
        )}
      </div>
      {children}
      <MoreDetails label="More details (section, motion, cost)" className="gap-below" open={moreOpen}>
        <div className="row gap-above-sm">
        <div className="field field-sm">
          <label htmlFor="cs-section">Suggested Section (optional)</label>
          <input id="cs-section" placeholder="e.g. New Business" value={fields.section} onChange={(e) => setField('section', e.target.value)} />
        </div>
        <div className="field field-md">
          <label htmlFor="cs-motion">Recommended Motion (optional)</label>
          <input id="cs-motion" placeholder="e.g. Move to approve..." value={fields.motion} onChange={(e) => setField('motion', e.target.value)} />
        </div>
        <div className="field field-md">
          <label htmlFor="cs-fiscal">Fiscal Impact (optional)</label>
          <input id="cs-fiscal" placeholder="e.g. None / $5,000" value={fields.fiscal} onChange={(e) => setField('fiscal', e.target.value)} />
        </div>
        </div>
      </MoreDetails>
    </>
  );
}
