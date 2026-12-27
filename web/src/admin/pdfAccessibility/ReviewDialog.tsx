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

import React, { useState } from 'react';
import BusyButton from '../../core/BusyButton.jsx';
import Field from '../../core/Field.jsx';
import FormError from '../../core/FormError.jsx';
import ModalDialog from '../../core/ModalDialog.jsx';
import ModalHeader from '../../core/ModalHeader.jsx';
import CloseDialogButton from '../../core/CloseDialogButton.jsx';
import PersonChecks from '../../core/PersonChecks.jsx';
import type { AuditItem } from './types.js';

interface ReviewDialogProps {
  reviewItem: AuditItem; // the dialog is open only while there is one
  setReviewItem: (item: null) => void;
  reviewBusy: boolean;
  reviewError: unknown;
  markReviewed: (item: AuditItem, note: string) => unknown;
}

/** Record that a person checked a file, and how. */
export default function ReviewDialog({ reviewItem, setReviewItem, reviewBusy, reviewError, markReviewed }: ReviewDialogProps) {
  const [note, setNote] = useState('');
  return (
    <ModalDialog className="modal-backdrop" ariaLabelledBy="pdf-review-title" onClose={() => setReviewItem(null)} busy={reviewBusy}>
      <div className="modal-card sm">
        <ModalHeader id="pdf-review-title">Mark Reviewed</ModalHeader>
        <p className="gap-below flush-top">{reviewItem.title}</p>
        <PersonChecks />
        <form noValidate onSubmit={(e) => { e.preventDefault(); markReviewed(reviewItem, note); }}>
          <FormError error={reviewError} />
          <Field label="What you checked and how" hint="For example: read it with a screen reader, and compared the headings and tables." required>
            <textarea name="note" rows={3} maxLength={500} value={note} onChange={(e) => setNote(e.target.value)} />
          </Field>
          <div className="modal-footer">
            <CloseDialogButton />
            <BusyButton type="submit" className="btn primary" busy={reviewBusy}>{reviewBusy ? 'Saving…' : 'Record Review'}</BusyButton>
          </div>
        </form>
      </div>
    </ModalDialog>
  );
}
