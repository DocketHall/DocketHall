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

import { withTold } from '../../../core/mailStatus.js';
import RequiredMark from '../../../core/RequiredMark.jsx';
import { useState } from 'react';
import { api, todayIso } from '../../../core/api.js';
import { useAppForm } from '../../../core/form.js';
import { useToast } from '../../../core/toast.jsx';
import BusyButton from '../../../core/BusyButton.jsx';
import Form from '../../../core/Form.jsx';
import type { PermitDetail } from '../detailTypes.js';
import type { PermitDetailOut } from '../../../core/apiTypes/index.js';

const BLANK = { inspection_type: 'Final Inspection', scheduled_date: '', requested_window: '', inspector: '', notes: '' };

/** Asks for or schedules an inspection, or says why an applicant cannot yet. */
export default function InspectionScheduling({ permit, isManager, onUpdated }: {
  permit: PermitDetail; isManager?: boolean; onUpdated: (permit: PermitDetail) => void;
}) {
  const showToast = useToast();
  const [blank, setBlank] = useState(BLANK);
  const form = useAppForm({
    values: blank,
    record: permit.id,
    blankAfter: true,
    send: (values) => api<PermitDetailOut>(`/api/permits/${permit.id}/inspections`, {
      method: 'POST',
      body: JSON.stringify({
        ...values, inspection_type: values.inspection_type.trim(), inspector: values.inspector.trim(), notes: values.notes.trim(),
      }),
    }),
    done: (updated, { inspection_type, inspector }) => {
      setBlank({ ...BLANK, inspection_type, inspector });
      showToast(isManager ? withTold('Inspection scheduled with field checklist', updated) : 'Inspection requested. City staff will confirm it.', 'ok');
      onUpdated(updated);
    },
  });

  return (
    <>
      {!isManager && permit.status !== 'approved' && permit.status !== 'issued' ? (
        <p className="muted surface box-pad-sm">
          Self-service inspection scheduling opens once your permit is <strong>Approved</strong> or <strong>Issued</strong>.
        </p>
      ) : (
        <Form of={form} className="row entry-form">
          <div className="field field-wide">
            <label htmlFor="permitinspectionstab-inspection-type">Inspection Type<RequiredMark /></label>
            <input id="permitinspectionstab-inspection-type"
              list="dockethall-insp-types"
              required
              placeholder="e.g. Footing, Framing, Electrical, Final Inspection"
              {...form.register('inspection_type')}
            />
            <datalist id="dockethall-insp-types">
              <option value="Footing Inspection" />
              <option value="Framing Inspection" />
              <option value="Electrical Rough / Final" />
              <option value="Plumbing Rough / Final" />
              <option value="Erosion Control Inspection" />
              <option value="Final Inspection" />
            </datalist>
          </div>
          <div className="field">
            <label htmlFor="permitinspectionstab-requested-scheduled-date">Requested / Scheduled Date</label>
            <input id="permitinspectionstab-requested-scheduled-date" type="date" min={isManager ? undefined : todayIso()} {...form.register('scheduled_date')} aria-describedby={isManager ? undefined : 'inspection-date-hint'} />
            {!isManager && <p id="inspection-date-hint" className="field-hint">A weekday that is not a federal holiday. Staff confirm it.</p>}
          </div>
          <div className="field">
            <label htmlFor="permitinspectionstab-preferred-window">Preferred Window</label>
            <select id="permitinspectionstab-preferred-window" {...form.register('requested_window')}>
              <option value="">Anytime</option>
              <option value="AM (8am–12pm)">AM (8am–12pm)</option>
              <option value="PM (12pm–4pm)">PM (12pm–4pm)</option>
            </select>
          </div>
          {isManager && (
            <div className="field field-grow">
              <label htmlFor="permitinspectionstab-inspector">Inspector</label>
              <input id="permitinspectionstab-inspector" list="permit-inspector-names" placeholder="Inspector username" {...form.register('inspector')} />
            </div>
          )}
          <div className="field field-wide">
            <label htmlFor="permitinspectionstab-notes">Notes</label>
            <input id="permitinspectionstab-notes" placeholder="Access instructions or notes" {...form.register('notes')} />
          </div>
          <BusyButton type="submit" className="btn sm primary" busy={form.busy}>{isManager ? 'Schedule Inspection' : 'Request Inspection'}</BusyButton>
        </Form>
      )}
    </>
  );
}
