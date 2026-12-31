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
import type { RefObject } from 'react';
import { useWatch } from 'react-hook-form';
import { formatDateOnly } from '../../../core/api.js';
import VisitBadge from '../VisitBadge.jsx';
import FormError from '../../../core/FormError.jsx';
import BusyButton from '../../../core/BusyButton.jsx';
import SignaturePad from './SignaturePad.jsx';
import ChecklistItems from './ChecklistItems.jsx';
import FieldPhotos from './FieldPhotos.jsx';
import { draftOf, formValues, isConnectionError, openedVisit } from './storage.js';
import { sendDraft } from './useVisitDrafts.js';
import { needsReason } from '../tabs/visitReason.js';
import { useAppForm } from '../../../core/form.js';
import { NotConfirmed, validationError } from '../../../core/http.js';
import { useToast } from '../../../core/toast.jsx';
import type { FieldPhoto, InspectionDraft, QueuedInspection, VisitForm } from './storage.js';
import type { UpdateDrafts } from './useVisitDrafts.js';
import type { Me } from '../detailTypes.js';
import WordOptions from '../../../core/WordOptions.jsx';

interface InspectionDetailProps {
  ins: QueuedInspection;
  /** The visit as it is saved on this device. */
  draft?: InspectionDraft;
  me?: Me | null;
  scope: string;
  online: boolean;
  headingRef: RefObject<HTMLHeadingElement | null>;
  updateDrafts: UpdateDrafts;
  /** Those of this visit that are not uploaded yet. */
  photos: FieldPhoto[];
  addPhotos: (added: FieldPhoto[]) => Promise<boolean>;
  removePhoto: (id: string) => Promise<void>;
  uploadPhoto: (photo: FieldPhoto) => Promise<void>;
  onBack: () => void;
  /** The server has the visit. What it says of photos still on this device is passed on. */
  onSubmitted: (photoErrors: string[]) => Promise<void>;
}

/** The visit that is open. Give it the inspection's id as `key`: the form is filled once, and a refresh of the queue leaves it alone. */
export default function InspectionDetail({
  ins, draft, me, scope, online, headingRef, updateDrafts, photos, addPhotos, removePhoto, uploadPhoto, onBack, onSubmitted,
}: InspectionDetailProps) {
  const toast = useToast();
  const [opened] = useState(() => openedVisit(ins, draft));
  // What the form was filled with, or what was last kept on this device.
  const [kept, setKept] = useState(() => formValues(ins, draft, me));
  const [addingPhotos, setAddingPhotos] = useState(false);
  const inspId = String(ins.id);

  /** Keeps the visit on this device: a draft to go on with, or a finished visit that is sent once there is a connection. */
  const keepOnDevice = (values: VisitForm, finished: boolean) => {
    const next = draftOf(ins, values, { finished, opened, me });
    const ok = updateDrafts((latest) => {
      const waiting = latest[inspId]?.photos;
      return { ...latest, [inspId]: waiting?.length ? { ...next, photos: waiting } : next };
    });
    if (!ok) throw new Error('This device\'s storage is full, so the visit was not saved. Keep this page open and submit when you have a connection.');
    toast(finished
      ? 'Saved on this device. It is sent when you are back online.'
      : 'Draft saved on this device. It is not sent until you submit the result.');
    return { onDevice: true };
  };

  const form = useAppForm({
    values: kept,
    send: async (values) => {
      if (values.result === 'scheduled') {
        throw validationError([{ loc: ['body', 'result'], msg: 'Choose the result before you submit. To finish later, save a draft.' }]);
      }
      if (needsReason(values.result, values.checklist, values.notes)) {
        throw validationError([{ loc: ['body', 'notes'], msg: 'Write in the notes what must be corrected, or mark the checklist items that failed.' }]);
      }
      if (!online) return keepOnDevice(values, true);
      try {
        await sendDraft(ins.id, draftOf(ins, values, { finished: true, opened, me }));
      } catch (err) {
        if (isConnectionError(err)) return keepOnDevice(values, true);
        if (err instanceof NotConfirmed) throw err;
        throw new Error(`Inspection not saved: ${(err as Error).message}`, { cause: err });
      }
      updateDrafts((latest) => {
        if (latest[inspId]?.photos?.length) latest[inspId] = { ...latest[inspId], inspectionPatched: true };
        else delete latest[inspId];
        return latest;
      });
      return { onDevice: false };
    },
    done: async ({ onDevice }, values) => {
      setKept(values);
      if (onDevice) return;
      let photoError = '';
      for (const photo of photos) {
        try {
          await uploadPhoto(photo);
        } catch (err) {
          photoError = isConnectionError(err) ? 'no connection' : (err as Error).message;
          break;
        }
      }
      toast(`Inspection marked ${values.result}`);
      await onSubmitted(photoError ? [`Photos for ${ins.inspection_type} are still on this device: ${photoError}`] : []);
    },
  });
  const checklist = useWatch({ control: form.control, name: 'checklist' });
  const signature = useWatch({ control: form.control, name: 'signature_data' });
  const busy = form.busy || addingPhotos;

  const saveDraft = () => {
    const values = form.getValues();
    try {
      keepOnDevice(values, false);
      setKept(values);
    } catch (err) {
      form.setError(err);
    }
  };

  return (
    // Not a <form>, as Enter must not send a result.
    <div className="card single-column">
      <div className="between wraps">
        <div>
          <button type="button" className="btn sm gap-below-sm" onClick={onBack}>
            <span aria-hidden="true">←</span> Back to Queue
          </button>
          <h2 ref={headingRef} tabIndex={-1} className="flush">{ins.inspection_type}</h2>
          <div className="muted">
            {ins.property_address} · Permit {ins.permit_number} · {formatDateOnly(ins.scheduled_date, 'Unscheduled')}
          </div>
        </div>
        <VisitBadge ins={ins} />
      </div>

          <ChecklistItems
            checklist={checklist}
            setChecklistStatus={(idx, status) => form.set('checklist', checklist.map((item, i) => (i === idx ? { ...item, status } : item)))}
          />

          <FieldPhotos
            ins={ins}
            scope={scope}
            online={online}
            busy={busy}
            photos={photos}
            addPhotos={addPhotos}
            removePhoto={removePhoto}
            uploadPhoto={uploadPhoto}
            onBusy={setAddingPhotos}
            onError={form.setError}
          />

      <div>
        <label htmlFor="field-notes" className="subheading">
          Field Notes &amp; Corrections
        </label>
        <textarea
          id="field-notes"
          rows={3}
          placeholder="Enter field observations, code corrections, or conditions…"
          {...form.register('notes')}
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
            className="narrow"
            {...form.register('signed_by')}
          />
        </div>
        <SignaturePad value={signature} onChange={(next) => form.set('signature_data', next)} />
      </div>

      <FormError error={form.error} />
      <div className="row divided">
        <div>
          <label htmlFor="field-result" className="subheading">Inspection Result</label>
          <select
            id="field-result"
            className="keep-size"
            {...form.register('result')}
          >
            <option value="scheduled">Not finished yet</option>
            <WordOptions kind="inspection_result" only={['passed', 'partial', 'failed']} />
          </select>
        </div>
        <BusyButton type="button" className="btn primary" busy={busy} onClick={() => { if (!busy) void form.submit(); }}>
          Submit Result
        </BusyButton>
        <button type="button" className="btn" onClick={saveDraft}>
          Save Offline Draft
        </button>
      </div>
    </div>
  );
}
