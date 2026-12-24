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
    <div className="card" data-no-unsaved style={{ display: 'grid', gridTemplateColumns: 'minmax(0, 1fr)', gap: '1rem' }}>
      <div className="between" style={{ flexWrap: 'wrap', gap: '.5rem' }}>
        <div>
          <button type="button" className="btn sm" onClick={() => setSelectedId(null)} style={{ marginBottom: '.4rem' }}>
            <span aria-hidden="true">←</span> Back to Queue
          </button>
          <h2 ref={headingRef} tabIndex={-1} style={{ margin: 0 }}>{activeIns.inspection_type}</h2>
          <div className="muted" style={{ fontSize: '.88rem' }}>
            {activeIns.property_address} · Permit {activeIns.permit_number} · {formatDateOnly(activeIns.scheduled_date, 'Unscheduled')}
          </div>
        </div>
        <span className="badge">{activeIns.result}</span>
      </div>

          <ChecklistItems checklist={checklist} setChecklistStatus={setChecklistStatus} />

          <FieldPhotos busy={busy} handlePhotoCapture={handlePhotoCapture} activePhotos={activePhotos} removePhoto={removePhoto} />

      <div>
        <label htmlFor="field-notes" style={{ fontWeight: 600, display: 'block', marginBottom: '.3rem' }}>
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

      <div style={{ display: 'grid', gap: '.5rem' }}>
        <div>
          <label htmlFor="field-signed-by" className="muted" style={{ fontSize: '.82rem', display: 'block' }}>
            Signed By (Inspector / Representative)
          </label>
          <input
            id="field-signed-by"
            type="text"
            value={signedBy}
            onChange={(e) => setSignedBy(e.target.value)}
            style={{ maxWidth: 320 }}
          />
        </div>
        <SignaturePad value={signatureData} onChange={setSignatureData} />
      </div>

      <FormError error={formError} />
      <div style={{ display: 'flex', gap: '.5rem', flexWrap: 'wrap', alignItems: 'flex-end', borderTop: '1px solid var(--cd-slate-200)', paddingTop: '.85rem' }}>
        <div>
          <label htmlFor="field-result" style={{ fontWeight: 600, display: 'block', marginBottom: '.3rem' }}>Inspection Result</label>
          <select
            id="field-result"
            name="result"
            value={result}
            onChange={(e) => setResult(e.target.value)}
            style={{ width: 'auto', minHeight: 40 }}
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
