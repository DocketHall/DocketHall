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

import React, { useId, useState } from 'react';
import RequiredMark from './RequiredMark.jsx';
import type { ReactNode, RefObject } from 'react';
import type { ApplyEdit, TextEditing } from './componentTypes.js';
import { getRichTextIssues } from './richTextA11y.js';
import RichTextContent from './RichTextContent.jsx';
import AccessibilityIssues from './richText/AccessibilityIssues.jsx';
import FormattingToolbar from './richText/FormattingToolbar.jsx';
import ImageUrlDialog from './richText/ImageUrlDialog.jsx';
import LinkDialog from './richText/LinkDialog.jsx';
import PhotoPickerDialog from './richText/PhotoPickerDialog.jsx';
import { useTextEditing } from './richText/useTextEditing.js';

interface RichTextEditorProps {
  id?: string;
  label?: ReactNode;
  value?: string | null;
  onChange: (value: string) => void;
  rows?: number;
  placeholder?: string;
  helpText?: ReactNode;
  required?: boolean;
}

export default function RichTextEditor({
  id,
  label,
  value,
  onChange,
  rows = 8,
  placeholder = '',
  helpText = '',
  required = false,
}: RichTextEditorProps) {
  const autoId = useId();
  const fieldId = id || autoId;
  const [mode, setMode] = useState('write');
  const [colorMenuOpen, setColorMenuOpen] = useState(false);
  const [selectedColor, setSelectedColor] = useState('#1d4ed8');
  // The text selected when the link dialog was opened; null while it is closed.
  const [linkSelection, setLinkSelection] = useState<string | null>(null);
  const [pickerOpen, setPickerOpen] = useState(false);
  const [photoQuery, setPhotoQuery] = useState('');
  const [imageUrlModalOpen, setImageUrlModalOpen] = useState(false);
  const [langMenuOpen, setLangMenuOpen] = useState(false);
  const [toolIndex, setToolIndex] = useState(0);
  const current = String(value || '');
  // The hook starts from null, which strict checking reads as never holding anything.
  const editing = useTextEditing(current, onChange) as TextEditing & {
    taRef: RefObject<HTMLTextAreaElement | null>;
    applyEdit: ApplyEdit;
    insertImageMarkdown: (url: string, alt?: string, caption?: string) => void;
  };
  const { taRef, applyEdit, insertImageMarkdown } = editing;

  const openLinkModal = () => {
    const el = taRef.current;
    const selected = el ? current.slice(el.selectionStart, el.selectionEnd) : '';
    setLinkSelection(selected || '');
  };

  const issues = getRichTextIssues(current);

  return (
    <div className="field">
      <div className="between label-line">
        {label ? <label htmlFor={fieldId}>{label}{required && <RequiredMark />}</label> : <span />}
        <div className="actions">
          <button
            type="button"
            className={`btn sm${mode === 'write' ? ' primary' : ''}`}
            aria-pressed={mode === 'write'}
            onClick={() => setMode('write')}
          >
            Write
          </button>
          <button
            type="button"
            className={`btn sm${mode === 'preview' ? ' primary' : ''}`}
            aria-pressed={mode === 'preview'}
            onClick={() => {
              setColorMenuOpen(false);
              setMode('preview');
            }}
          >
            Preview
          </button>
        </div>
      </div>

      {mode === 'write' ? (
        <>
          <FormattingToolbar
            fieldId={fieldId}
            editing={editing}
            color={{ open: colorMenuOpen, setOpen: setColorMenuOpen, selected: selectedColor, setSelected: setSelectedColor }}
            language={{ open: langMenuOpen, setOpen: setLangMenuOpen }}
            toolIndex={toolIndex}
            setToolIndex={setToolIndex}
            onLink={openLinkModal}
            onPhoto={() => setPickerOpen(true)}
          />
          <textarea
            ref={taRef}
            id={fieldId}
            rows={rows}
            required={required}
            placeholder={placeholder}
            value={current}
            onChange={(e) => onChange(e.target.value)}
          />
        </>
      ) : (
        <div className="panel box-pad rich-content">
          {current.trim()
            ? <RichTextContent text={current} />
            : <p className="muted flush">Nothing to preview yet.</p>}
        </div>
      )}

      {helpText && (
        <div className="muted help-text">{helpText}</div>
      )}
      <AccessibilityIssues issues={issues} />

      {linkSelection !== null && (
        <LinkDialog fieldId={fieldId} initialText={linkSelection} applyEdit={applyEdit} onClose={() => setLinkSelection(null)} />
      )}

      {imageUrlModalOpen && (
        <ImageUrlDialog
          fieldId={fieldId}
          onInsert={insertImageMarkdown}
          onClose={() => setImageUrlModalOpen(false)}
        />
      )}

      {pickerOpen && (
        <PhotoPickerDialog
          fieldId={fieldId}
          query={photoQuery}
          setQuery={setPhotoQuery}
          onPick={(photo) => {
            insertImageMarkdown(photo.image_url, photo.alt_text, photo.caption);
            setPickerOpen(false);
          }}
          onUseUrl={() => {
            setPickerOpen(false);
            setImageUrlModalOpen(true);
          }}
          onClose={() => setPickerOpen(false)}
        />
      )}
    </div>
  );
}
