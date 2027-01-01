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
import ModalDialog from '../../core/ModalDialog.jsx';
import { ConversionNotices, PreviewCard, PreviewHeader, Unconverted } from './PreviewParts.jsx';
import PreviewPanes from './PreviewPanes.jsx';
import StoredVersion from './StoredVersion.jsx';
import type { AuditItem, HtmlPreview } from './types.js';
import type { Version } from './webVersions.js';

/** A web version of a stored file, or of one chosen on this computer. */
export type Shown = (Version & { item: AuditItem }) | { item: null; preview: HtmlPreview; uploadUrl: string };

/** The title stays here so the dialog and the id that names it are in one file. */
const heading = (title?: string) => <h2 id="pdf-html-preview-title" className="flush">{title}</h2>;

function UploadedFile({ preview, uploadUrl }: { preview: HtmlPreview; uploadUrl: string }) {
  const [split, setSplit] = useState(true);
  return (
    <PreviewCard wide={split}>
      <PreviewHeader title={heading(preview.title)} preview={preview}>
        <button type="button" className="btn sm" onClick={() => setSplit(!split)}>
          {split ? 'Single View' : 'Side-by-Side PDF'}
        </button>
      </PreviewHeader>
      <ConversionNotices preview={preview} />
      <Unconverted gaps={preview.gaps} />
      <PreviewPanes preview={preview} html={preview.html} beside={split ? uploadUrl : ''} />
    </PreviewCard>
  );
}

export default function PreviewDialog({ shown, onClose }: { shown: Shown; onClose: () => void }) {
  return (
    <ModalDialog className="modal-backdrop" ariaLabelledBy="pdf-html-preview-title" onClose={onClose}>
      {shown.item
        ? <StoredVersion item={shown.item} opened={shown} heading={heading} />
        : <UploadedFile preview={shown.preview} uploadUrl={shown.uploadUrl} />}
    </ModalDialog>
  );
}
