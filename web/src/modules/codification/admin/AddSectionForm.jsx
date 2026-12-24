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
import { api } from '../../../core/api.js';
import FormError from '../../../core/FormError.jsx';
import { useUnsavedChanges } from '../../../core/unsavedChanges.js';
import { flattenTreeSections } from '../codeHelpers.jsx';

/**
 * Kept by the page, whose addresses are under `within`, so what was typed survives a switch of tab. The chosen chapter is passed in
 * because loading the code corrects it.
 */
export function useAddSectionForm({ within, newSecChapId, setNewSecChapId, loadCode, showToast }) {
  const [addSectionError, setAddSectionError] = useState(null);
  const [addWarnings, setAddWarnings] = useState([]);
  const [newSecParentId, setNewSecParentId] = useState('');
  const [newSecNum, setNewSecNum] = useState('');
  const [newSecTitle, setNewSecTitle] = useState('');
  useUnsavedChanges(Boolean(newSecNum.trim() || newSecTitle.trim()), { within });

  const handleSubmit = async (e) => {
    e.preventDefault();
    setAddSectionError(null);
    setAddWarnings([]);
    try {
      const created = await api('/api/codification/sections', {
        method: 'POST',
        body: JSON.stringify({
          chapter_id: Number(newSecChapId),
          parent_id: newSecParentId ? Number(newSecParentId) : null,
          section_number: newSecNum.trim(),
          title: newSecTitle.trim(),
        }),
      });
      setAddWarnings(created?.warnings || []);
      setNewSecNum(''); setNewSecTitle('');
      showToast('Section added as a draft. Open it to add the text and publish it.', 'ok');
      await loadCode();
    } catch (err) {
      setAddSectionError(err);
    }
  };

  return {
    addSectionError,
    addWarnings,
    newSecChapId,
    setNewSecChapId,
    newSecParentId,
    setNewSecParentId,
    newSecNum,
    setNewSecNum,
    newSecTitle,
    setNewSecTitle,
    handleSubmit,
  };
}

export default function AddSectionForm({ form, allChapters }) {
  const {
    addSectionError,
    addWarnings,
    newSecChapId,
    setNewSecChapId,
    newSecParentId,
    setNewSecParentId,
    newSecNum,
    setNewSecNum,
    newSecTitle,
    setNewSecTitle,
    handleSubmit,
  } = form;
  const selectedAddChapter = allChapters.find((c) => String(c.id) === String(newSecChapId));
  const parentCandidates = selectedAddChapter ? flattenTreeSections(selectedAddChapter.sections || [], selectedAddChapter, []) : [];

  return (
    <form
      className="row"
      data-no-unsaved
      style={{ alignItems: 'flex-end' }}
      onSubmit={handleSubmit}
    >
      <FormError error={addSectionError} />
      {addWarnings.length > 0 && (
        <div role="status" className="code-lib-notice" style={{ flexBasis: '100%' }}>
          <strong>Saved, but check these:</strong> {addWarnings.join(' ')}
        </div>
      )}
      <div className="field" style={{ minWidth: '175px' }}>
        <label htmlFor="codificationadminpage-chapter">Chapter</label>
        <select id="codificationadminpage-chapter" name="chapter_id" value={newSecChapId} onChange={(e) => { setNewSecChapId(e.target.value); setNewSecParentId(''); }}>
          {allChapters.map(c => <option key={c.id} value={c.id}>{c.code_prefix} — {c.title}</option>)}
        </select>
      </div>
      <div className="field" style={{ minWidth: '165px' }}>
        <label htmlFor="codificationadminpage-parent-section-optional">Parent Section (optional)</label>
        <select id="codificationadminpage-parent-section-optional" name="parent_id" value={newSecParentId} onChange={(e) => setNewSecParentId(e.target.value)}>
          <option value="">Top-level section</option>
          {parentCandidates.map((p) => (
            <option key={p.id} value={p.id}>
              {`${'— '.repeat(p.ancestors?.length || 0)}${p.section_number} ${p.title}`}
            </option>
          ))}
        </select>
      </div>
      <div className="field" style={{ minWidth: '100px' }}>
        <label htmlFor="codificationadminpage-section">Section # (required)</label>
        <input id="codificationadminpage-section" required placeholder="e.g. 101.010" name="section_number" value={newSecNum} onChange={(e) => setNewSecNum(e.target.value)} />
      </div>
      <div className="field" style={{ flex: 2, minWidth: '180px' }}>
        <label htmlFor="codificationadminpage-new-section-title">New Section Title (required)</label>
        <input id="codificationadminpage-new-section-title" required placeholder="e.g. Stormwater Runoff" name="title" value={newSecTitle} onChange={(e) => setNewSecTitle(e.target.value)} />
      </div>
      <button type="submit" className="btn sm primary">Add Section</button>
    </form>
  );
}
