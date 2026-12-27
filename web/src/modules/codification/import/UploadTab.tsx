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
import ImportProblems from '../ImportProblems.jsx';
import { collectDroppedFiles } from './importHelpers.js';
import type { ImportRun } from './useImportRun.js';
import type { PdfImport } from './usePdfImport.js';
import FileInput from '../../../core/FileInput.jsx';
import { useFileCheck } from '../../../core/uploadKinds.js';
import { counted } from '../../../core/words.js';

// Lets the folder button pick a whole folder; React's types do not list `directory`
const FOLDER_PICKER = { webkitdirectory: '', directory: '' };

function DropZone({ upload, importBusy }: { upload: PdfImport; importBusy: boolean }) {
  const { isDragging, setIsDragging, queueFiles, queueFromInput } = upload;
  const fitFiles = useFileCheck('code_import');
  const queueDropped = (files: Iterable<File> | null | undefined) => {
    const kept = fitFiles(files);
    if (kept.length || !Array.from(files || []).length) queueFiles(kept);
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

export default function UploadTab({ upload, run }: { upload: PdfImport; run: ImportRun }) {
  const { importFiles, setImportFiles, skippedFiles, totalSelectedMb, runBatchedPdfImport } = upload;
  const { importBusy, setImportPreview } = run;
  return (
    <div>
      <DropZone upload={upload} importBusy={importBusy} />
      <ImportProblems warnings={skippedFiles.map((name) => `${name}: skipped (only PDF files can be imported)`)} />

      {importFiles.length > 0 && (
        <div className="between box-pad-sm surface gap-below">
          <span className="small-text">
            Ready: <strong>{counted(importFiles.length, 'file')}</strong> ({totalSelectedMb} MB)
            {importFiles.slice(0, 3).map((f) => ` · ${f.name}`).join('')}
            {importFiles.length > 3 ? ` + ${importFiles.length - 3} more` : ''}
          </span>
          <div className="actions">
            <BusyButton type="button" className="btn sm" busy={importBusy} onClick={() => { setImportFiles([]); setImportPreview(null); }}>
              Clear
            </BusyButton>
            <BusyButton type="button" className="btn sm" busy={importBusy} onClick={() => runBatchedPdfImport(false)}>
              Analyze &amp; Preview Tree
            </BusyButton>
            <BusyButton type="button" className="btn sm primary" busy={importBusy} onClick={() => runBatchedPdfImport(true)}>
              Bulk Import &amp; Codify Now
            </BusyButton>
          </div>
        </div>
      )}
    </div>
  );
}
