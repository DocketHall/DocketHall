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
import BusyButton from '../../../core/BusyButton.jsx';
import ImportProblems from '../ImportProblems.jsx';
import { collectDroppedFiles } from './importHelpers.js';
import type { ChangeEvent } from 'react';
import type { PdfImport } from './usePdfImport.js';
import FileInput from '../../../core/FileInput.jsx';
import { useFileCheck } from '../../../core/uploadKinds.js';
import { counted } from '../../../core/words.js';

// Lets the folder button pick a whole folder; React's types do not list `directory`
const FOLDER_PICKER = { webkitdirectory: '', directory: '' };

function DropZone({ queueFiles, importBusy }: { queueFiles: PdfImport['queueFiles']; importBusy: boolean }) {
  const [isDragging, setIsDragging] = useState(false);
  const fitFiles = useFileCheck('code_import');
  const queueDropped = (files: Iterable<File> | null | undefined) => {
    const kept = fitFiles(files);
    if (kept.length || !Array.from(files || []).length) queueFiles(kept);
  };
  // Clear the input so choosing the same files again still counts as a change
  const queueFromInput = (e: ChangeEvent<HTMLInputElement>) => {
    const picked = Array.from(e.target.files || []);
    e.target.value = '';
    if (picked.length) queueFiles(picked);
  };
  return (
    <div
      className={`code-dropzone surface box-pad stack-md gap-below${isDragging ? ' dragging' : ''}`}
      onDragOver={(e) => {
        e.preventDefault();
        setIsDragging(true);
      }}
      onDragLeave={() => setIsDragging(false)}
      onDrop={async (e) => {
        e.preventDefault();
        setIsDragging(false);
        const items = Array.from(e.dataTransfer?.items || []);
        if (items.some((it) => typeof it.webkitGetAsEntry === 'function')) {
          const nested = await Promise.all(items.map((it) => collectDroppedFiles(it.webkitGetAsEntry())));
          queueDropped(nested.flat());
        } else {
          queueDropped(e.dataTransfer?.files);
        }
      }}
    >
      <div className="strong">
        Drag &amp; drop a folder of PDFs, a <code>.zip</code> archive, or an entire Code Book PDF here
      </div>
      <div className="muted small-text">
        Processes in streamed batches with live progress — ideal for migrating an entire municipality at once.
      </div>
      <FileInput
        id="codification-bulk-files"
        multiple
        kind="code_import"
        hidden
        onChange={queueFromInput}
      />
      <FileInput
        id="codification-bulk-folder"
        kind="code_import"
        quiet
        multiple
        {...FOLDER_PICKER}
        hidden
        onChange={queueFromInput}
      />
      <div className="actions">
        <BusyButton type="button" className="btn sm" busy={importBusy} onClick={() => document.getElementById('codification-bulk-files')?.click()}>
          Select PDF / .zip Files
        </BusyButton>
        <BusyButton type="button" className="btn sm" busy={importBusy} onClick={() => document.getElementById('codification-bulk-folder')?.click()}>
          Select Folder
        </BusyButton>
      </div>
    </div>
  );
}

export default function UploadTab({ upload, importBusy, onClear }: { upload: PdfImport; importBusy: boolean; onClear: () => void }) {
  const { files, skipped, queueFiles, importFiles } = upload;
  const megabytes = (files.reduce((sum, f) => sum + (f.size || 0), 0) / (1024 * 1024)).toFixed(1);
  return (
    <div>
      <DropZone queueFiles={queueFiles} importBusy={importBusy} />
      <ImportProblems warnings={skipped.map((name) => `${name}: skipped (only PDF files can be imported)`)} />

      {files.length > 0 && (
        <div className="between box-pad-sm surface gap-below">
          <span className="small-text">
            Ready: <strong>{counted(files.length, 'file')}</strong> ({megabytes} MB)
            {files.slice(0, 3).map((f) => ` · ${f.name}`).join('')}
            {files.length > 3 ? ` + ${files.length - 3} more` : ''}
          </span>
          <div className="actions">
            <BusyButton type="button" className="btn sm" busy={importBusy} onClick={onClear}>
              Clear
            </BusyButton>
            <BusyButton type="button" className="btn sm" busy={importBusy} onClick={() => importFiles(false)}>
              Analyze &amp; Preview Tree
            </BusyButton>
            <BusyButton type="button" className="btn sm primary" busy={importBusy} onClick={() => importFiles(true)}>
              Bulk Import &amp; Codify Now
            </BusyButton>
          </div>
        </div>
      )}
    </div>
  );
}
