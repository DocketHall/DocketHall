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
import CloseDialogButton from '../../../core/CloseDialogButton.jsx';
import Field from '../../../core/Field.jsx';
import ModalDialog from '../../../core/ModalDialog.jsx';
import ModalHeader from '../../../core/ModalHeader.jsx';
import { useToast } from '../../../core/toast.jsx';

export interface OrdinanceNotice {
  heading: string;
  text: string;
}

/** The text of a newspaper notice, to copy and send. */
export default function NoticeDialog({ notice, onClose }: { notice: OrdinanceNotice; onClose: () => void }) {
  const showToast = useToast();
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(notice.text);
      showToast('Notice copied', 'ok');
    } catch {
      showToast('The notice could not be copied. Select the text and copy it.', 'error');
    }
  };
  return (
    <ModalDialog ariaLabelledBy="ordinance-notice-title" onClose={onClose} className="modal-backdrop">
      <div className="modal-card md stack">
        <ModalHeader id="ordinance-notice-title">{notice.heading}</ModalHeader>
        <Field label="Text of the Notice" hint="Made from the saved dates. Read it through before you send it to the newspaper.">
          <textarea rows={16} readOnly value={notice.text} />
        </Field>
        <div className="actions actions-end">
          <CloseDialogButton />
          <button type="button" className="btn primary" onClick={() => void copy()}>Copy Text</button>
        </div>
      </div>
    </ModalDialog>
  );
}
