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
import type { Ref } from 'react';
import type { TreeSection } from '../types.js';
import type { SectionForm } from './useSectionFields.js';

interface TextToolsProps {
  previewMode: boolean;
  setPreviewMode: (preview: boolean) => void;
  busy: boolean;
  body: string;
  onInsertImage: () => void;
  onReformat: () => void;
  onSplit: () => void;
}

function TextTools({ previewMode, setPreviewMode, busy, body, onInsertImage, onReformat, onSplit }: TextToolsProps) {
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
interface CodifiedTextProps extends Omit<TextToolsProps, 'body'> {
  section: TreeSection;
  allSectionsMap?: Map<string, TreeSection>;
  form: SectionForm;
  taRef: Ref<HTMLTextAreaElement>;
}

export default function CodifiedText({ section, allSectionsMap, form, busy, previewMode, setPreviewMode, taRef, onInsertImage, onReformat, onSplit }: CodifiedTextProps) {
  const { body, setBody } = form;
  return (
    <div className="field gap-below">
      <div className="between gap-below-sm">
        <label htmlFor="sectioneditor-codified-text" className="flush">Codified Text</label>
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
        <div className="panel box-pad">
          {body.trim() ? (
            <StructuredCodeBody
              text={body}
              sectionMap={allSectionsMap}
              currentSectionId={section.id}
              onSelectSection={() => {}}
            />
          ) : (
            <p className="muted flush">No body text yet.</p>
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
