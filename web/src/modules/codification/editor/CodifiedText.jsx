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
import { StructuredCodeBody } from '../codeHelpers.jsx';

function TextTools({ previewMode, setPreviewMode, busy, body, onInsertImage, onReformat, onSplit }) {
  return (
    <div className="actions">
      <button
        type="button"
        aria-pressed={!previewMode}
        className={`btn sm${!previewMode ? ' primary' : ''}`}
        onClick={() => setPreviewMode(false)}
      >
        Edit Text
      </button>
      <button
        type="button"
        aria-pressed={previewMode}
        className={`btn sm${previewMode ? ' primary' : ''}`}
        onClick={() => setPreviewMode(true)}
      >
        Formatted Preview
      </button>
      <BusyButton
        type="button"
        className="btn sm"
        busy={busy}
        onClick={onInsertImage}
      >
        Insert Image
      </BusyButton>
      <BusyButton
        type="button"
        className="btn sm"
        busy={busy || !body.trim()}
        onClick={onReformat}
      >
        Clean &amp; Format Text
      </BusyButton>
      <BusyButton
        type="button"
        className="btn sm"
        busy={busy || !body.trim()}
        onClick={onSplit}
      >
        Auto-Split Into Sub-Sections
      </BusyButton>
    </div>
  );
}

/** The section's text: the editor or the formatted preview, with the tools above it. */
export default function CodifiedText({ section, allSectionsMap, form, busy, previewMode, setPreviewMode, taRef, onInsertImage, onReformat, onSplit }) {
  const { body, setBody } = form;
  return (
    <div className="field" style={{ marginBottom: '.75rem' }}>
      <div className="between" style={{ marginBottom: '.3rem' }}>
        <label htmlFor="sectioneditor-codified-text" style={{ margin: 0 }}>Codified Text</label>
        <TextTools
          previewMode={previewMode}
          setPreviewMode={setPreviewMode}
          busy={busy}
          body={body}
          onInsertImage={onInsertImage}
          onReformat={onReformat}
          onSplit={onSplit}
        />
      </div>
      {previewMode ? (
        <div style={{ border: '1px solid var(--cd-slate-300)', borderRadius: 6, padding: '1rem 1.25rem', background: 'var(--cd-white)', minHeight: 220 }}>
          {body.trim() ? (
            <StructuredCodeBody
              text={body}
              sectionMap={allSectionsMap}
              currentSectionId={section.id}
              onSelectSection={() => {}}
            />
          ) : (
            <p className="muted" style={{ margin: 0 }}>No body text yet.</p>
          )}
        </div>
      ) : (
        <textarea
          id="sectioneditor-codified-text"
          ref={taRef}
          rows={12}
          placeholder="Enter full codified ordinance text here..."
          name="body" value={body}
          onChange={(e) => setBody(e.target.value)}
        />
      )}
    </div>
  );
}
