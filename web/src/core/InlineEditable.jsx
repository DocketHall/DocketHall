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

import React, { useEffect, useRef, useState } from 'react';
import { useToast } from './toast.jsx';

/** The open field's accessible name, worked out from the control's `title`. */
function editorLabel(title, ariaLabel, placeholder) {
  const named = String(title || '').replace(/^click to (edit|add)\s+/i, '');
  return ariaLabel || named.charAt(0).toUpperCase() + named.slice(1) || placeholder || 'Edit value';
}

const editableClass = (empty, className) => `editable${empty ? ' editable-empty' : ''}${className ? ` ${className}` : ''}`;

/** Escape cancels; Enter saves, or Ctrl/Cmd+Enter in a multiline field. */
function handleEditorKey(e, { multiline, commit, cancel }) {
  if (e.key === 'Escape') { e.preventDefault(); cancel(); }
  if (!multiline && e.key === 'Enter') { e.preventDefault(); commit(); }
  if (multiline && e.key === 'Enter' && (e.metaKey || e.ctrlKey)) { e.preventDefault(); commit(); }
}

/**
 * Click-to-edit text. `title` is required: it names the control, and the input once open
 * ("Click to edit item title 3" opens a field named "Item title 3").
 */
export function InlineEditable({
  value,
  placeholder = '',
  required = false,
  multiline = false,
  listId = '',
  title,
  ariaLabel = '',
  className = '',
  as: Tag = /** @type {any} */ ('span'), // any element name; `any` keeps the ref assignable
  style = {},
  onSave,
}) {
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState(value || '');
  const inputRef = useRef(null);
  const triggerRef = useRef(null);
  const doneRef = useRef(false);
  const takeFocusRef = useRef(true);
  const [refused, setRefused] = useState(false);
  const showToast = useToast();

  useEffect(() => {
    if (editing && takeFocusRef.current && inputRef.current) {
      inputRef.current.focus();
      if (!multiline) inputRef.current.select();
    }
  }, [editing, multiline]);

  const restoreFocus = () => {
    requestAnimationFrame(() => triggerRef.current?.focus?.());
  };

  const startEdit = (e) => {
    e?.stopPropagation?.();
    doneRef.current = false;
    takeFocusRef.current = true;
    setRefused(false);
    setDraft(value || '');
    setEditing(true);
  };

  /** Open again with what was typed. Someone who has moved on to another control is left there. */
  const reopen = (text) => {
    const at = document.activeElement;
    takeFocusRef.current = !at || at === document.body || at === triggerRef.current;
    doneRef.current = false;
    setDraft(text);
    setRefused(true);
    setEditing(true);
  };

  const cancel = () => {
    if (doneRef.current) return;
    doneRef.current = true;
    setEditing(false);
    restoreFocus();
  };

  const commit = async () => {
    if (doneRef.current) return;
    const next = draft.trim();
    if (required && !next) { cancel(); return; }
    if (next === (value || '').trim()) { cancel(); return; }
    doneRef.current = true;
    setEditing(false);
    restoreFocus();
    try {
      await onSave(next);
    } catch (err) {
      showToast(err.message, 'error');
      reopen(next);
    }
  };

  if (editing) {
    const labelText = editorLabel(title, ariaLabel, placeholder);
    const commonProps = {
      ref: inputRef,
      value: draft,
      'aria-label': labelText,
      'aria-invalid': refused || undefined,
      onChange: (e) => setDraft(e.target.value),
      onBlur: commit,
      onClick: (e) => e.stopPropagation(),
      onKeyDown: (e) => handleEditorKey(e, { multiline, commit, cancel }),
      style: { font: 'inherit', width: '100%', minWidth: '220px', padding: '.25rem .45rem' },
    };
    return multiline
      ? <textarea rows={2} {...commonProps} />
      : <input list={listId || undefined} {...commonProps} />;
  }

  const display = (value || '').trim();
  const triggerLabel = ariaLabel || `${display || placeholder || 'Empty'}. ${title}`;
  return (
    <Tag
      ref={triggerRef}
      role="button"
      tabIndex={0}
      aria-label={triggerLabel}
      className={editableClass(!display && placeholder, className)}
      title={title}
      style={style}
      onClick={startEdit}
      onKeyDown={(e) => {
        if (e.key === 'Enter' || e.key === ' ') {
          e.preventDefault();
          startEdit(e);
        }
      }}
    >
      {display || placeholder}
    </Tag>
  );
}
