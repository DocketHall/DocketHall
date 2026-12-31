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
import React, { useState } from 'react';
import { api, todayIso } from '../../../core/api.js';
import { useToast } from '../../../core/toast.jsx';
import BusyButton from '../../../core/BusyButton.jsx';
import FormError from '../../../core/FormError.jsx';
import type { PermitDetail } from '../detailTypes.js';
import type { PermitDetailOut } from '../../../core/apiTypes/index.js';

/** Asks for or schedules an inspection, or says why an applicant cannot yet. */
export default function InspectionScheduling({ permit, isManager, busy, setBusy, onUpdated }: {
  permit: PermitDetail; isManager?: boolean; busy: boolean; setBusy: (busy: boolean) => void; onUpdated: (permit: PermitDetail) => void;
}) {
  const [scheduleError, setScheduleError] = useState<unknown>(null);
  const [inspType, setInspType] = useState('Final Inspection');
  const [inspDate, setInspDate] = useState('');
  const [inspWindow, setInspWindow] = useState('');
  const [inspInspector, setInspInspector] = useState('');
  const [inspNotes, setInspNotes] = useState('');
  const showToast = useToast();

  return (
    <>
      {!isManager && permit.status !== 'approved' && permit.status !== 'issued' ? (
        <p className="muted surface box-pad-sm">
          Self-service inspection scheduling opens once your permit is <strong>Approved</strong> or <strong>Issued</strong>.
        </p>
      ) : (
        <form
          className="row entry-form"
          onSubmit={async (e) => {
            e.preventDefault();
            setScheduleError(null);
            if (busy) return;
            setBusy(true);
            try {
              const updated = await api<PermitDetailOut>(`/api/permits/${permit.id}/inspections`, {
                method: 'POST',
                body: JSON.stringify({
                  inspection_type: inspType.trim(),
                  scheduled_date: inspDate,
                  requested_window: inspWindow,
                  inspector: inspInspector.trim(),
                  notes: inspNotes.trim(),
                }),
              });
              setInspDate('');
              setInspWindow('');
              setInspNotes('');
              showToast(isManager ? withTold('Inspection scheduled with field checklist', updated) : 'Inspection requested. City staff will confirm it.', 'ok');
              onUpdated(updated);
            } catch (err) {
              setScheduleError(err);
            } finally {
              setBusy(false);
            }
          }}
        >
          <FormError error={scheduleError} />
          <div className="field field-wide">
            <label htmlFor="permitinspectionstab-inspection-type">Inspection Type<RequiredMark /></label>
            <input id="permitinspectionstab-inspection-type"
              list="dockethall-insp-types"
              required
              placeholder="e.g. Footing, Framing, Electrical, Final Inspection"
              name="inspection_type" value={inspType}
              onChange={(e) => setInspType(e.target.value)}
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
            <input id="permitinspectionstab-requested-scheduled-date" type="date" min={isManager ? undefined : todayIso()} name="scheduled_date" value={inspDate} onChange={(e) => setInspDate(e.target.value)} aria-describedby={isManager ? undefined : 'inspection-date-hint'} />
            {!isManager && <p id="inspection-date-hint" className="field-hint">A weekday that is not a federal holiday. Staff confirm it.</p>}
          </div>
          <div className="field">
            <label htmlFor="permitinspectionstab-preferred-window">Preferred Window</label>
            <select id="permitinspectionstab-preferred-window" name="requested_window" value={inspWindow} onChange={(e) => setInspWindow(e.target.value)}>
              <option value="">Anytime</option>
              <option value="AM (8am–12pm)">AM (8am–12pm)</option>
              <option value="PM (12pm–4pm)">PM (12pm–4pm)</option>
            </select>
          </div>
          {isManager && (
            <div className="field field-grow">
              <label htmlFor="permitinspectionstab-inspector">Inspector</label>
              <input id="permitinspectionstab-inspector" list="permit-inspector-names" placeholder="Inspector username" name="inspector" value={inspInspector} onChange={(e) => setInspInspector(e.target.value)} />
            </div>
          )}
          <div className="field field-wide">
            <label htmlFor="permitinspectionstab-notes">Notes</label>
            <input id="permitinspectionstab-notes" placeholder="Access instructions or notes" name="notes" value={inspNotes} onChange={(e) => setInspNotes(e.target.value)} />
          </div>
          <BusyButton type="submit" className="btn sm primary" busy={busy}>{isManager ? 'Schedule Inspection' : 'Request Inspection'}</BusyButton>
        </form>
      )}
    </>
  );
}
