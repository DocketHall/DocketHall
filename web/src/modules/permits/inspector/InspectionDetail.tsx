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
import type { QueuedInspection } from './storage.js';
import type { InspectorView } from './useInspectionActions.js';
import { inWords } from '../../../core/words.js';
import WordOptions from '../../../core/WordOptions.jsx';

export default function InspectionDetail({ vm }: { vm: InspectorView }) {
  const { setSelectedId, headingRef, activeIns, checklist, setChecklistStatus, busy, handlePhotoCapture, activePhotos, removePhoto, notes, setNotes, signedBy, setSignedBy, signatureData, setSignatureData, formError, result, setResult, keepOnDevice, submitInspection } = vm as InspectorView & { activeIns: QueuedInspection }; // the page draws this only with one open
  return (
    <div className="card single-column" data-no-unsaved>
      <div className="between wraps">
        <div>
          <button type="button" className="btn sm gap-below-sm" onClick={() => setSelectedId(null)}>
            <span aria-hidden="true">←</span> Back to Queue
          </button>
          <h2 ref={headingRef} tabIndex={-1} className="flush">{activeIns.inspection_type}</h2>
          <div className="muted">
            {activeIns.property_address} · Permit {activeIns.permit_number} · {formatDateOnly(activeIns.scheduled_date, 'Unscheduled')}
          </div>
        </div>
        <span className="badge">{inWords('inspection_result', activeIns.result)}</span>
      </div>

          <ChecklistItems checklist={checklist} setChecklistStatus={setChecklistStatus} />

          <FieldPhotos busy={busy} handlePhotoCapture={handlePhotoCapture} activePhotos={activePhotos} removePhoto={removePhoto} />

      <div>
        <label htmlFor="field-notes" className="subheading">
          Field Notes &amp; Corrections
        </label>
        <textarea
          id="field-notes"
          name="notes"
          rows={3}
          placeholder="Enter field observations, code corrections, or conditions…"
          value={notes}
          onChange={(e) => setNotes(e.target.value)}
        />
      </div>

      <div className="stack-md">
        <div>
          <label htmlFor="field-signed-by" className="muted hint-label">
            Signed By (Inspector / Representative)
          </label>
          <input
            id="field-signed-by"
            type="text"
            value={signedBy}
            onChange={(e) => setSignedBy(e.target.value)}
            className="narrow"
          />
        </div>
        <SignaturePad value={signatureData} onChange={setSignatureData} />
      </div>

      <FormError error={formError} />
      <div className="row divided">
        <div>
          <label htmlFor="field-result" className="subheading">Inspection Result</label>
          <select
            id="field-result"
            name="result"
            value={result}
            onChange={(e) => setResult(e.target.value)}
            className="keep-size"
          >
            <option value="scheduled">Not finished yet</option>
            <WordOptions kind="inspection_result" only={['passed', 'partial', 'failed']} />
          </select>
        </div>
        <BusyButton type="button" className="btn primary" busy={busy} onClick={() => submitInspection()}>
          Submit Result
        </BusyButton>
        <button type="button" className="btn" onClick={() => keepOnDevice(false)}>
          Save Offline Draft
        </button>
      </div>
    </div>
  );
}
