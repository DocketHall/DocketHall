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

import React, { useCallback, useEffect, useId, useRef, useState } from 'react';
import ModalDialog from './ModalDialog.jsx';

let _hostHandler = null;

/**
 * Accessible replacement for native window.confirm() / window.prompt().
 */
export function ConfirmDialog({
  open,
  title = 'Confirm action',
  message,
  confirmLabel = 'Confirm',
  cancelLabel = 'Cancel',
  extraLabel,
  danger = false,
  promptLabel,
  promptDefault = '',
  promptPlaceholder = '',
  onConfirm,
  onExtra,
  onCancel,
}) {
  const titleId = useId();
  const descId = useId();
  const inputId = useId();
  const [value, setValue] = useState(promptDefault);

  if (!open) return null;

  const isPrompt = Boolean(promptLabel);
  const handleSubmit = (e) => {
    e.preventDefault();
    onConfirm(isPrompt ? value : true);
  };

  return (
    <ModalDialog
      onClose={onCancel}
      ariaLabelledBy={titleId}
      ariaDescribedBy={message ? descId : undefined}
      className="modal-backdrop top"
    >
      <div className="modal-card sm">
        <div className="modal-header"><h2 id={titleId}>{title}</h2></div>
        {message && (
          <p id={descId} style={{ margin: '0 0 1rem', lineHeight: 1.5 }}>
            {message}
          </p>
        )}
        <form onSubmit={handleSubmit}>
          {isPrompt && (
            <div className="field" style={{ marginBottom: '1rem' }}>
              <label htmlFor={inputId}>{promptLabel}</label>
              <input
                id={inputId}
                type="text"
                value={value}
                placeholder={promptPlaceholder}
                onChange={(e) => setValue(e.target.value)}
                autoFocus
              />
            </div>
          )}
          <div className="modal-footer">
            <button type="button" className="btn" onClick={onCancel}>
              {cancelLabel}
            </button>
            {extraLabel && (
              <button type="button" className="btn danger" onClick={onExtra}>
                {extraLabel}
              </button>
            )}
            <button type="submit" className={`btn ${danger ? 'danger' : 'primary'}`}>
              {confirmLabel}
            </button>
          </div>
        </form>
      </div>
    </ModalDialog>
  );
}

export function useConfirmDialog() {
  const [state, setState] = useState(null);
  const resolverRef = useRef(null);

  const askConfirm = useCallback((options) => {
    return new Promise((resolve) => {
      resolverRef.current = resolve;
      setState({
        title: options.title || 'Confirm action',
        message: options.message || '',
        confirmLabel: options.confirmLabel || 'Confirm',
        cancelLabel: options.cancelLabel || 'Cancel',
        extraLabel: options.extraLabel || '',
        danger: Boolean(options.danger),
        promptLabel: options.promptLabel || null,
        promptDefault: options.promptDefault || '',
        promptPlaceholder: options.promptPlaceholder || '',
      });
    });
  }, []);

  const handleClose = useCallback((result) => {
    const resolve = resolverRef.current;
    resolverRef.current = null;
    setState(null);
    if (resolve) resolve(result);
  }, []);

  const dialog = state ? (
    <ConfirmDialog
      key={state.title + state.message}
      open
      {...state}
      onConfirm={(val) => handleClose(val)}
      onExtra={() => handleClose('extra')}
      onCancel={() => handleClose(state.promptLabel ? null : false)}
    />
  ) : null;

  return { askConfirm, confirmDialog: dialog };
}

/**
 * Mounted once at app root (inside ToastProvider) so confirmAction() always renders
 * an accessible modal dialog with focus trapping, Escape handling, and focus restoration.
 */
export function ConfirmDialogHost() {
  const { askConfirm, confirmDialog } = useConfirmDialog();
  useEffect(() => {
    _hostHandler = askConfirm;
    return () => {
      if (_hostHandler === askConfirm) _hostHandler = null;
    };
  }, [askConfirm]);
  return confirmDialog;
}

/**
 * Promise-based accessible replacement for window.confirm(). With `extraLabel` the dialog
 * has a third button, which resolves to 'extra'.
 * Falls back to window.confirm() only if called outside a mounted ConfirmDialogHost
 * (e.g. isolated component unit tests).
 */
export function confirmAction(messageOrOptions) {
  const opts = typeof messageOrOptions === 'string'
    ? { message: messageOrOptions }
    : (messageOrOptions || {});
  const msg = String(opts.message || '');
  const isDestructive = opts.danger ?? /\b(delete|remove|permanently|restore|replace|disable)\b/i.test(msg);
  // "Delete permit 12?" gets a Delete button, "Remove this step?" a Remove button.
  const found = msg.match(/\b(permanently delete|delete|remove|restore|replace|disable)\b/i)?.[1] || '';
  const verb = found && found[0].toUpperCase() + found.slice(1).toLowerCase();
  // A short question makes the best heading: "Delete permit PRM-12?", then the consequence.
  const question = msg.match(/^([^?]{1,110}\?)\s*([\s\S]*)$/);
  const consequence = question?.[2] || (/^(permanently )?delete$/i.test(verb) ? 'This cannot be undone.' : '');
  if (_hostHandler) {
    return _hostHandler({
      title: opts.title || question?.[1] || (verb ? `${verb}?` : 'Please confirm'),
      message: opts.title || !question ? msg : consequence,
      confirmLabel: opts.confirmLabel || verb || 'Confirm',
      cancelLabel: opts.cancelLabel || 'Cancel',
      extraLabel: opts.extraLabel,
      danger: isDestructive,
    });
  }
  if (typeof window !== 'undefined' && typeof window.confirm === 'function') {
    return Promise.resolve(Boolean(window.confirm(msg)));
  }
  return Promise.resolve(false);
}
