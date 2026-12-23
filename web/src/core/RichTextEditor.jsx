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
import { getRichTextIssues } from './richTextA11y.js';
import RichTextContent from './RichTextContent.jsx';
import AccessibilityIssues from './richText/AccessibilityIssues.jsx';
import FormattingToolbar from './richText/FormattingToolbar.jsx';
import ImageUrlDialog from './richText/ImageUrlDialog.jsx';
import LinkDialog from './richText/LinkDialog.jsx';
import PhotoPickerDialog from './richText/PhotoPickerDialog.jsx';
import { useGalleryPicker } from './richText/useGalleryPicker.js';
import { useTextEditing } from './richText/useTextEditing.js';

export default function RichTextEditor({
  id,
  label,
  value,
  onChange,
  rows = 8,
  placeholder = '',
  helpText = '',
  required = false,
}) {
  const autoId = useId();
  const fieldId = id || autoId;
  const [mode, setMode] = useState('write');
  const [colorMenuOpen, setColorMenuOpen] = useState(false);
  const [selectedColor, setSelectedColor] = useState('#1d4ed8');
  // The text selected when the link dialog was opened; null while it is closed.
  const [linkSelection, setLinkSelection] = useState(null);
  const [imageUrlModalOpen, setImageUrlModalOpen] = useState(false);
  const [langMenuOpen, setLangMenuOpen] = useState(false);
  const [toolIndex, setToolIndex] = useState(0);
  const current = String(value || '');
  const editing = useTextEditing(current, onChange);
  const { taRef, applyEdit, insertImageMarkdown } = editing;
  const picker = useGalleryPicker(insertImageMarkdown);

  const openLinkModal = () => {
    const el = taRef.current;
    const selected = el ? current.slice(el.selectionStart, el.selectionEnd) : '';
    setLinkSelection(selected || '');
  };

  const issues = getRichTextIssues(current);

  return (
    <div className="field">
      <div className="between" style={{ gap: '.5rem', marginBottom: '.2rem' }}>
        {label ? <label htmlFor={fieldId}>{label}{required ? ' *' : ''}</label> : <span />}
        <div className="actions" style={{ gap: '.3rem' }}>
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
            onPhoto={picker.openPhotoPicker}
          />
          <textarea
            ref={taRef}
            id={fieldId}
            rows={rows}
            required={required}
            placeholder={placeholder}
            value={current}
            onChange={(e) => onChange(e.target.value)}
            style={{ borderTopLeftRadius: 0, borderTopRightRadius: 0 }}
          />
        </>
      ) : (
        <div className="rte-preview">
          {current.trim()
            ? <RichTextContent text={current} />
            : <p className="muted" style={{ margin: 0 }}>Nothing to preview yet.</p>}
        </div>
      )}

      {helpText && (
        <div className="muted" style={{ fontSize: '.78rem', marginTop: '.2rem' }}>{helpText}</div>
      )}
      <AccessibilityIssues issues={issues} />

      {linkSelection !== null && (
        <LinkDialog fieldId={fieldId} initialText={linkSelection} applyEdit={applyEdit} onClose={() => setLinkSelection(null)} />
      )}

      {imageUrlModalOpen && (
        <ImageUrlDialog
          fieldId={fieldId}
          onInsert={(url, alt) => {
            picker.setPickerOpen(false);
            insertImageMarkdown(url, alt);
          }}
          onClose={() => setImageUrlModalOpen(false)}
        />
      )}

      {picker.pickerOpen && (
        <PhotoPickerDialog
          fieldId={fieldId}
          picker={picker}
          insertImageMarkdown={insertImageMarkdown}
          onUseUrl={() => setImageUrlModalOpen(true)}
        />
      )}
    </div>
  );
}
