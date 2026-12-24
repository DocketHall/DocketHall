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

import { formatDateOnly } from '../../../core/api.js';
import FormError from '../../../core/FormError.jsx';
import BusyButton from '../../../core/BusyButton.jsx';
import SignaturePad from './SignaturePad.jsx';
import ChecklistItems from './ChecklistItems.jsx';
import FieldPhotos from './FieldPhotos.jsx';

export default function InspectionDetail({ vm }) {
  const { setSelectedId, headingRef, activeIns, checklist, setChecklistStatus, busy, handlePhotoCapture, activePhotos, removePhoto, notes, setNotes, signedBy, setSignedBy, signatureData, setSignatureData, formError, result, setResult, saveOfflineDraft, submitInspection } = vm;
  return (
    <div className="card u-display-grid u-cols-minmax-0-1fr u-gap-100" data-no-unsaved>
      <div className="between u-wrap-wrap u-gap-50">
        <div>
          <button type="button" className="btn sm u-mb-40" onClick={() => setSelectedId(null)}>
            <span aria-hidden="true">←</span> Back to Queue
          </button>
          <h2 ref={headingRef} tabIndex={-1} className="u-m-0">{activeIns.inspection_type}</h2>
          <div className="muted u-fs-90">
            {activeIns.property_address} · Permit {activeIns.permit_number} · {formatDateOnly(activeIns.scheduled_date, 'Unscheduled')}
          </div>
        </div>
        <span className="badge">{activeIns.result}</span>
      </div>

          <ChecklistItems checklist={checklist} setChecklistStatus={setChecklistStatus} />

          <FieldPhotos busy={busy} handlePhotoCapture={handlePhotoCapture} activePhotos={activePhotos} removePhoto={removePhoto} />

      <div>
        <label htmlFor="field-notes" className="u-fw-600 u-block u-mb-30">
          Field Notes &amp; Corrections
        </label>
        <textarea
          id="field-notes"
          rows={3}
          placeholder="Enter field observations, code corrections, or conditions…"
          value={notes}
          onChange={(e) => setNotes(e.target.value)}
        />
      </div>

      <div className="u-display-grid u-gap-50">
        <div>
          <label htmlFor="field-signed-by" className="muted u-fs-80 u-block">
            Signed By (Inspector / Representative)
          </label>
          <input
            id="field-signed-by"
            type="text"
            value={signedBy}
            onChange={(e) => setSignedBy(e.target.value)}
            className="u-maxw-320px"
          />
        </div>
        <SignaturePad value={signatureData} onChange={setSignatureData} />
      </div>

      <FormError error={formError} />
      <div className="u-display-flex u-gap-50 u-wrap-wrap u-items-flex-end u-border-top-1px-solid-slate-200 u-pt-85">
        <div>
          <label htmlFor="field-result" className="u-fw-600 u-block u-mb-30">Inspection Result</label>
          <select
            id="field-result"
            name="result"
            value={result}
            onChange={(e) => setResult(e.target.value)}
            className="u-w-auto u-minh-40px"
          >
            <option value="scheduled">Not finished yet</option>
            <option value="passed">Passed</option>
            <option value="partial">Partial Pass</option>
            <option value="failed">Failed</option>
          </select>
        </div>
        <BusyButton type="button" className="btn primary" busy={busy} onClick={() => submitInspection()}>
          Submit Result
        </BusyButton>
        <button type="button" className="btn" onClick={() => saveOfflineDraft(result)}>
          Save Offline Draft
        </button>
      </div>
    </div>
  );
}
