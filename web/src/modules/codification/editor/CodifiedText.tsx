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


import React, { useRef, useState } from 'react';
import { useWatch } from 'react-hook-form';
import BusyButton from '../../../core/BusyButton.jsx';
import { StructuredCodeBody } from '../codeHelpers.jsx';
import ImageDialog from './ImageDialog.jsx';
import type { ShowToast } from '../../../core/toast.jsx';
import type { TreeSection } from '../types.js';
import type { SectionForm } from './sectionValues.js';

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

/** Where a picture goes: on lines of its own, in place of what is selected. */
function withPicture(text: string, start: number, end: number, { url, alt, caption }: { url: string; alt: string; caption: string }) {
  // No filler: an empty description is reported to staff by the accessibility check.
  const cleanAlt = alt.replace(/[[\]]/g, '').trim();
  const captionLine = caption.trim() ? `\n*${caption.trim()}*` : '';
  const before = start > 0 && text[start - 1] !== '\n' ? '\n\n' : (start > 1 && text[start - 2] !== '\n' ? '\n' : '');
  const picture = `${before}![${cleanAlt}](${url})${captionLine}\n\n`;
  return { text: `${text.slice(0, start)}${picture}${text.slice(end)}`, cursor: start + picture.length };
}

/** The section's text: the editor or the formatted preview, with the tools above it. */
interface CodifiedTextProps {
  section: TreeSection;
  allSectionsMap?: Map<string, TreeSection>;
  form: SectionForm;
  busy: boolean;
  onReformat: () => void;
  onSplit: () => void;
  showToast: ShowToast;
}

export default function CodifiedText({ section, allSectionsMap, form, busy, onReformat, onSplit, showToast }: CodifiedTextProps) {
  const [previewMode, setPreviewMode] = useState(false);
  const [addingPicture, setAddingPicture] = useState(false);
  const textRef = useRef<HTMLTextAreaElement>(null);
  const body = useWatch({ control: form.control, name: 'body' });
  const { ref, ...field } = form.register('body');

  const insertPicture = (url: string, alt: string, caption: string) => {
    const el = textRef.current;
    const src = form.getValues('body');
    const { text, cursor } = withPicture(src, el?.selectionStart ?? src.length, el?.selectionEnd ?? src.length, { url, alt, caption });
    form.set('body', text);
    setAddingPicture(false);
    requestAnimationFrame(() => {
      textRef.current?.focus();
      textRef.current?.setSelectionRange(cursor, cursor);
    });
  };

  return (
    <div className="field gap-below">
      <div className="between gap-below-sm">
        <label htmlFor="sectioneditor-codified-text" className="flush">Codified Text</label>
        <TextTools
          previewMode={previewMode}
          setPreviewMode={setPreviewMode}
          busy={busy}
          body={body}
          onInsertImage={() => { setPreviewMode(false); setAddingPicture(true); }}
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
          rows={12}
          placeholder="Enter full codified ordinance text here..."
          {...field}
          ref={(el) => { ref(el); textRef.current = el; }}
        />
      )}
      {addingPicture && <ImageDialog sectionId={section.id} onInsert={insertPicture} onClose={() => setAddingPicture(false)} showToast={showToast} />}
    </div>
  );
}
