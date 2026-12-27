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
import BusyButton from '../../../core/BusyButton.jsx';
import { UPLOAD_TYPES } from '../../../core/uploadTypes.js';

interface SaveButtonsProps {
  sectionId: number;
  busy: boolean;
  onExtract: () => void;
  onPdfUpload: (file: File) => void;
}

export default function SaveButtons({ sectionId, busy, onExtract, onPdfUpload }: SaveButtonsProps) {
  return (
    <div className="between">
      <BusyButton type="submit" className="btn primary" busy={busy}>Save Section</BusyButton>
      <div className="actions">
        <BusyButton
          type="button"
          className="btn sm"
          busy={busy}
          onClick={onExtract}
        >
          Import Text from PDF (OCR fallback)
        </BusyButton>
        <input
          id={`sec-pdf-up-${sectionId}`}
          type="file"
          accept={UPLOAD_TYPES.pdf}
          hidden
          onChange={(e) => {
            const f = e.target.files?.[0];
            e.target.value = '';
            if (f) onPdfUpload(f);
          }}
        />
        <BusyButton type="button" className="btn sm" busy={busy} onClick={() => document.getElementById(`sec-pdf-up-${sectionId}`)?.click()}>
          Upload &amp; Auto-Extract PDF
        </BusyButton>
      </div>
    </div>
  );
}
