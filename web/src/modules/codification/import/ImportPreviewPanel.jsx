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
import { PreviewTreeNode } from '../editor/PreviewTreeNode.jsx';
import { sectionClashes } from './importHelpers.js';

const CLASH_ID = 'import-preview-clashes';

/** Sections with the same number, which would replace each other. */
function ClashList({ clashes }) {
  return (
    <div id={CLASH_ID} role="alert" className="error-msg cod-spaced cod-block">
      <strong>These sections have the same number, and one would replace the other. Renumber or remove all but one of each before you save:</strong>
      <ul className="cod-sublist">
        {clashes.map(({ number, files, paths }) => (
          <li key={paths[0]}>{number}: {paths.length} times{files.length ? ` (${files.join(', ')})` : ''}</li>
        ))}
      </ul>
    </div>
  );
}

/** The editable tree of what an import would add, before it is committed. */
export default function ImportPreviewPanel({ run, editing, oneChapter, onCommit }) {
  const { importPreview, setImportPreview, importBusy } = run;
  const { updatePreviewNodeField, flattenPreviewNode, removePreviewNode } = editing;
  if (!importPreview) return null;
  const clashes = sectionClashes(importPreview.chapters, oneChapter);
  const clashingPaths = new Set(clashes.flatMap((c) => c.paths));
  return (
    <div className="surface cod-inset-sm cod-spaced">
      <div className="between wraps-row">
        <strong>
          Interactive Tree Preview: {importPreview.files_processed} PDF(s), {importPreview.total_nodes || importPreview.total_sections} node(s)
          {importPreview.ocr_files ? ` · OCR used on ${importPreview.ocr_files} PDF(s) (${importPreview.ocr_pages} pages)` : ''}
        </strong>
        <div className="actions">
          <BusyButton type="button" className="btn sm" busy={importBusy} onClick={() => setImportPreview(null)}>Dismiss</BusyButton>
          <BusyButton type="button" className="btn sm primary" busy={importBusy} unavailable={clashes.length > 0} aria-describedby={clashes.length ? CLASH_ID : undefined} onClick={onCommit}>
            {importBusy ? 'Saving…' : 'Commit Preview Into City Code'}
          </BusyButton>
        </div>
      </div>
      <ImportProblems failed={importPreview.failed} warnings={importPreview.warnings} />
      {clashes.length > 0 && <ClashList clashes={clashes} />}
      <div className="cod-preview-list">
        {importPreview.chapters.map((ch, cIdx) => (
          <div key={cIdx} className="panel cod-preview-card">
            <div className="cod-preview-title">
              <span className="badge active cod-code-badge">{ch.code_prefix}</span>
              {ch.title}
            </div>
            <div className="stack-md">
              {ch.sections.map((sec, sIdx) => (
                <PreviewTreeNode
                  key={sIdx}
                  node={sec}
                  path={[cIdx, sIdx]}
                  onUpdateNode={updatePreviewNodeField}
                  onFlattenChildren={flattenPreviewNode}
                  onRemove={removePreviewNode}
                  clashingPaths={clashingPaths}
                  clashId={CLASH_ID}
                />
              ))}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
