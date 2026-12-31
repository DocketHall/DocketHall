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
import { api } from '../../core/api.js';
import { useToast } from '../../core/toast.jsx';
import { AttachmentRetry } from './EvidenceUpload.jsx';
import ComplaintForm from './public/ComplaintForm.jsx';
import { useComplaintFiling } from './public/useComplaintFiling.js';
import { useOrdinancePresets } from './useOrdinancePresets.js';
import { useViewFocus } from '../../core/useViewFocus.js';
import type { Resident } from './types.js';
import type { FiledComplaint } from './types.js';
import type { StaffComplaintOut } from '../../core/apiTypes/index.js';

const send = (body: object) => api<StaffComplaintOut>('/api/complaints', { method: 'POST', body: JSON.stringify(body) });

/** The public complaint form in the workspace, where a complaint is filed under the person's account. */
export default function ComplaintsFilePage({ me, onNavigate }: { me?: Resident | null; onNavigate: (section: string) => void }) {
  const showToast = useToast();
  const ordinances = useOrdinancePresets();
  const [submittedRec, setSubmittedRec] = useState<FiledComplaint | null>(null);
  const filing = useComplaintFiling(me, (created) => {
    setSubmittedRec(created);
    showToast(`Complaint ${created.complaint_number} submitted`, 'ok');
  }, send);
  const { pending, setPending, submitting, retryAttachments, finishFiling, clearFormMsg } = filing;
  // The retry panel and the "filed" card replace the pressed button.
  const outcomeRef = useViewFocus(pending ? 'retry' : submittedRec ? 'filed' : null);

  return (
    <div className="page-narrow stack-lg">
      <div>
        <h1 className="flush">File a Code Complaint</h1>
        <p className="muted gap-above-sm flush-bottom">
          There is <strong>no cost or fee</strong> to file a complaint. Pursuant to applicable
          public-records law, your name and contact details are kept{' '}
          <strong>confidential</strong> and are never published in the Complaint Log Book.
        </p>
      </div>

      {submittedRec && (
        <div className="form-success">
          <div ref={outcomeRef} tabIndex={-1}>
            <strong>Complaint Filed:</strong> {submittedRec.complaint_number}
          </div>
          <p>Your complaint has been logged for staff review.</p>
          <div className="form-actions">
            {!submittedRec.is_anonymous && (
              <button
                type="button"
                className="btn sm primary"
                onClick={() => onNavigate('my-complaints')}
              >
                Track in My Reports
              </button>
            )}
            <button
              type="button"
              className="btn sm"
              onClick={() => onNavigate('complaints-log')}
            >
              View Public Complaint Log Book
            </button>
            <button
              type="button"
              className="btn sm"
              onClick={() => { clearFormMsg(); setSubmittedRec(null); }}
            >
              File Another Complaint
            </button>
          </div>
        </div>
      )}

      {pending ? (
        <AttachmentRetry
          headingRef={outcomeRef}
          complaint={pending.complaint}
          failed={pending.failed}
          busy={submitting}
          onRetry={retryAttachments}
          onReplace={(list) => setPending((p) => ({ ...p!, files: list.length ? list : p!.failed.map((x) => x.file) }))}
          onFinish={() => finishFiling(pending.complaint)}
        />
      ) : !submittedRec && (
        <ComplaintForm me={me} filing={filing} ordinances={ordinances} heading="" />
      )}
    </div>
  );
}
