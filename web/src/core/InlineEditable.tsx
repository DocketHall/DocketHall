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
import type { CSSProperties, ElementType, KeyboardEvent, SyntheticEvent } from 'react';
import { useToast } from './toast.jsx';
import { announce } from './announce.js';
import { useUnsavedChanges } from './unsavedChanges.js';

/** The open field's accessible name, worked out from the control's `title`. */
function editorLabel(title: string, ariaLabel: string, placeholder: string) {
  const named = String(title || '').replace(/^click to (edit|add)\s+/i, '');
  return ariaLabel || named.charAt(0).toUpperCase() + named.slice(1) || placeholder || 'Edit value';
}

const editableClass = (empty: unknown, className: string) => `editable${empty ? ' editable-empty' : ''}${className ? ` ${className}` : ''}`;

interface EditorActions {
  multiline: boolean;
  commit: () => void;
  cancel: () => void;
}

/** Escape cancels; Enter saves, or Ctrl/Cmd+Enter in a multiline field. */
function handleEditorKey(e: KeyboardEvent, { multiline, commit, cancel }: EditorActions) {
  if (e.key === 'Escape') { e.preventDefault(); cancel(); }
  if (!multiline && e.key === 'Enter') { e.preventDefault(); commit(); }
  if (multiline && e.key === 'Enter' && (e.metaKey || e.ctrlKey)) { e.preventDefault(); commit(); }
}

interface InlineEditableProps {
  value?: string | null;
  placeholder?: string;
  required?: boolean;
  multiline?: boolean;
  listId?: string;
  title: string;
  ariaLabel?: string;
  className?: string;
  /** Any element name. */
  as?: ElementType;
  style?: CSSProperties;
  /** `was` is what the field held when the person opened it, for `opened` of the request that saves. */
  onSave: (next: string, was: string) => unknown;
}

/**
 * The words to show. What was typed stands in while it is being saved: focus returns at once, and a screen
 * reader must not read the old words then.
 */
function useShownWhileSaving(value: unknown) {
  const [saving, setSaving] = useState<string | null>(null);
  return { display: String(saving ?? value ?? '').trim(), setSaving };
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
  as: Tag = 'span',
  style = {},
  onSave,
}: InlineEditableProps) {
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState(value || '');
  // The one ref serves the input and the textarea.
  const inputRef = useRef<HTMLInputElement & HTMLTextAreaElement>(null);
  const triggerRef = useRef<HTMLElement>(null);
  const doneRef = useRef(false);
  const takeFocusRef = useRef(true);
  const openedRef = useRef('');
  const [refused, setRefused] = useState(false);
  const { display, setSaving } = useShownWhileSaving(value);
  const showToast = useToast();
  useUnsavedChanges(() => editing && draft.trim() !== openedRef.current);

  useEffect(() => {
    if (editing && takeFocusRef.current && inputRef.current) {
      inputRef.current.focus();
      if (!multiline) inputRef.current.select();
    }
  }, [editing, multiline]);

  const restoreFocus = () => {
    requestAnimationFrame(() => triggerRef.current?.focus?.());
  };

  const startEdit = (e?: SyntheticEvent) => {
    e?.stopPropagation?.();
    doneRef.current = false;
    takeFocusRef.current = true;
    setRefused(false);
    openedRef.current = display;
    setDraft(display);
    setEditing(true);
  };

  /** Open again with what was typed. Someone who has moved on to another control is left there. */
  const reopen = (text: string) => {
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
    if (next === display) { cancel(); return; }
    doneRef.current = true;
    setEditing(false);
    restoreFocus();
    setSaving(next);
    try {
      await onSave(next, openedRef.current);
      announce('Saved');
    } catch (err) {
      showToast((err as Error).message, 'error');
      reopen(next);
    } finally {
      // A later save may still be on its way; leave its words showing.
      setSaving((current) => (current === next ? null : current));
    }
  };

  if (editing) {
    const labelText = editorLabel(title, ariaLabel, placeholder);
    const commonProps = {
      ref: inputRef,
      value: draft,
      'aria-label': labelText,
      'aria-invalid': refused || undefined,
      onChange: (e: SyntheticEvent<HTMLInputElement | HTMLTextAreaElement>) => setDraft(e.currentTarget.value),
      onBlur: commit,
      onClick: (e: SyntheticEvent) => e.stopPropagation(),
      onKeyDown: (e: KeyboardEvent) => handleEditorKey(e, { multiline, commit, cancel }),
      style: { font: 'inherit', width: '100%', minWidth: '220px', padding: '.25rem .45rem' },
    };
    return multiline
      ? <textarea rows={2} {...commonProps} />
      : <input list={listId || undefined} {...commonProps} />;
  }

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
      onKeyDown={(e: KeyboardEvent) => {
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
