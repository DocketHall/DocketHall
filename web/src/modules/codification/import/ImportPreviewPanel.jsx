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

/** The editable tree of what an import would add, before it is committed. */
export default function ImportPreviewPanel({ run, editing, onCommit }) {
  const { importPreview, setImportPreview, importBusy } = run;
  const { updatePreviewNodeField, flattenPreviewNode, removePreviewChild } = editing;
  if (!importPreview) return null;
  return (
    <div style={{ border: '1px solid var(--cd-slate-300)', borderRadius: 8, padding: '.85rem', background: 'var(--cd-slate-50)', marginTop: '.75rem' }}>
      <div className="between" style={{ marginBottom: '.5rem', flexWrap: 'wrap', gap: '.5rem' }}>
        <strong>
          Interactive Tree Preview: {importPreview.files_processed} PDF(s), {importPreview.total_nodes || importPreview.total_sections} node(s)
          {importPreview.ocr_files ? ` · OCR used on ${importPreview.ocr_files} PDF(s) (${importPreview.ocr_pages} pages)` : ''}
        </strong>
        <div className="actions">
          <BusyButton type="button" className="btn sm" busy={importBusy} onClick={() => setImportPreview(null)}>Dismiss</BusyButton>
          <BusyButton type="button" className="btn sm primary" busy={importBusy} onClick={onCommit}>
            {importBusy ? 'Saving…' : 'Commit Preview Into City Code'}
          </BusyButton>
        </div>
      </div>
      <ImportProblems failed={importPreview.failed} warnings={importPreview.warnings} />
      <div style={{ display: 'grid', gap: '.65rem', maxHeight: 400, overflowY: 'auto' }}>
        {importPreview.chapters.map((ch, cIdx) => (
          <div key={cIdx} style={{ background: 'var(--cd-white)', border: '1px solid var(--cd-slate-200)', borderRadius: 6, padding: '.65rem .8rem' }}>
            <div style={{ fontWeight: 700, marginBottom: '.4rem' }}>
              <span className="badge active" style={{ marginRight: 6 }}>{ch.code_prefix}</span>
              {ch.title}
            </div>
            <div style={{ display: 'grid', gap: '.5rem' }}>
              {ch.sections.map((sec, sIdx) => (
                <PreviewTreeNode
                  key={sIdx}
                  node={sec}
                  path={[cIdx, sIdx]}
                  onUpdateNode={updatePreviewNodeField}
                  onFlattenChildren={flattenPreviewNode}
                  onRemoveChild={removePreviewChild}
                />
              ))}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
