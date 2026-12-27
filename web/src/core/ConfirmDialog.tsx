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
import type { FormEvent, ReactNode } from 'react';
import ModalDialog from './ModalDialog.jsx';
import { setQuestionHandler } from './http.js';
import type { ServerQuestion } from './http.js';

interface ConfirmOptions {
  title?: string;
  message?: ReactNode;
  confirmLabel?: string;
  cancelLabel?: string;
  extraLabel?: string;
  danger?: boolean;
  promptLabel?: string | null;
  promptDefault?: string;
  promptPlaceholder?: string;
  /** A blank answer is not accepted: the browser says so and the dialog stays open. */
  promptRequired?: boolean;
  promptMinLength?: number;
  promptMaxLength?: number;
}

/** True or false, or 'extra' for the third button. */
type Answer = boolean | 'extra';

/** A prompt gives what was typed, or null when cancelled. */
type ConfirmResult = Answer | string | null;

interface AskConfirm {
  (options: ConfirmOptions & { promptLabel: string }): Promise<string | null>;
  (options: ConfirmOptions & { promptLabel?: undefined }): Promise<Answer>;
}

type ConfirmDialogProps = ConfirmOptions & {
  open: boolean;
  onConfirm: (result: ConfirmResult) => void;
  onExtra: () => void;
  onCancel: () => void;
};

let _hostHandler: AskConfirm | null = null;

/**
 * Accessible replacement for native window.confirm() / window.prompt().
 */
function ConfirmDialog({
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
  promptRequired = false,
  promptMinLength,
  promptMaxLength,
  onConfirm,
  onExtra,
  onCancel,
}: ConfirmDialogProps) {
  const titleId = useId();
  const descId = useId();
  const inputId = useId();
  const [value, setValue] = useState(promptDefault);

  if (!open) return null;

  const isPrompt = Boolean(promptLabel);
  // VoiceOver never reads a dialog's own description, so the control that gets the focus carries the message.
  const describedBy = message ? descId : undefined;
  const handleSubmit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    // The browser counts spaces, and the server does not.
    const box = e.currentTarget.querySelector('input');
    if (box && promptMinLength && value.trim().length < promptMinLength) {
      box.setCustomValidity(`Write at least ${promptMinLength} characters.`);
      box.reportValidity();
      return;
    }
    onConfirm(isPrompt ? value : true);
  };

  return (
    <ModalDialog
      onClose={onCancel}
      ariaLabelledBy={titleId}
      className="modal-backdrop top"
    >
      <div className="modal-card sm">
        <div className="modal-header"><h2 id={titleId}>{title}</h2></div>
        {message && (
          <div id={descId} className="gap-below flush-top">
            {message}
          </div>
        )}
        <form onSubmit={handleSubmit}>
          {isPrompt && (
            <div className="field gap-below">
              <label htmlFor={inputId}>{promptLabel}</label>
              <input
                id={inputId}
                type="text"
                aria-describedby={describedBy}
                value={value}
                placeholder={promptPlaceholder}
                required={promptRequired}
                pattern={promptRequired ? '.*\\S.*' : undefined}
                maxLength={promptMaxLength}
                onChange={(e) => { e.target.setCustomValidity(''); setValue(e.target.value); }}
              />
            </div>
          )}
          <div className="modal-footer">
            <button type="button" className="btn" aria-describedby={isPrompt ? undefined : describedBy} onClick={onCancel}>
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
  const [state, setState] = useState<(ConfirmOptions & { title: string; message: ReactNode }) | null>(null);
  const resolverRef = useRef<((result: ConfirmResult) => void) | null>(null);

  const ask = useCallback((options: ConfirmOptions) => {
    return new Promise<ConfirmResult>((resolve) => {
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
        promptRequired: Boolean(options.promptRequired),
        promptMinLength: options.promptMinLength,
        promptMaxLength: options.promptMaxLength,
      });
    });
  }, []);

  // What comes back depends on whether there is a prompt: see AskConfirm.
  const askConfirm = ask as AskConfirm;

  const handleClose = useCallback((result: ConfirmResult) => {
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

/** The server's question as this dialog shows it. Every reason is asked for, and refused, in the same words. */
function serverQuestionOptions(q: ServerQuestion): ConfirmOptions {
  return {
    title: q.title,
    message: q.because.length > 1 ? <ul>{q.because.map((line) => <li key={line}>{line}</li>)}</ul> : q.because[0],
    confirmLabel: q.button,
    danger: q.danger,
    ...(q.reason && {
      promptLabel: `${q.reason} (at least ${q.min_reason} characters, kept in the log)`,
      promptRequired: true,
      promptMinLength: q.min_reason,
      promptMaxLength: q.max_reason,
    }),
  };
}

/**
 * Mounted once at app root (inside ToastProvider) so confirmAction() always renders
 * an accessible modal dialog with focus trapping, Escape handling, and focus restoration.
 * It also shows what the server asks before it goes on (see `ask_first.py`).
 */
export function ConfirmDialogHost() {
  const { askConfirm, confirmDialog } = useConfirmDialog();
  useEffect(() => {
    _hostHandler = askConfirm;
    const ask = askConfirm as (options: ConfirmOptions) => Promise<ConfirmResult>;
    const unregister = setQuestionHandler(async (question) => {
      const answer = await ask(serverQuestionOptions(question));
      if (answer === null || answer === false) return null;
      return typeof answer === 'string' ? answer.trim() : '';
    });
    return () => {
      unregister();
      if (_hostHandler === askConfirm) _hostHandler = null;
    };
  }, [askConfirm]);
  return confirmDialog;
}

/** The dialog for a yes-or-no question, worded from its message where the caller gave no words. */
function questionOptions(opts: ConfirmOptions, msg: string) {
  const isDestructive = opts.danger ?? /\b(delete|remove|permanently|restore|replace|disable)\b/i.test(msg);
  // "Delete permit 12?" gets a Delete button, "Remove this step?" a Remove button.
  const found = msg.match(/\b(permanently delete|delete|remove|restore|replace|disable)\b/i)?.[1] || '';
  const verb = found && found[0].toUpperCase() + found.slice(1).toLowerCase();
  // A short question makes the best heading: "Delete permit PRM-12?", then the consequence.
  // A question mark inside quotes belongs to the name of what is deleted.
  const asked = msg.match(/^((?:"[^"]*"|[^?"])+\?)\s*([\s\S]*)$/);
  const question = asked && asked[1].length <= 111 ? asked : null;
  const forGood = /^(permanently )?delete$/i.test(verb) ? 'This cannot be undone.' : '';
  const consequence = question?.[2] || forGood;
  return {
    title: opts.title || question?.[1] || (verb ? `${verb}?` : 'Please confirm'),
    message: opts.title ? msg : (question ? consequence : `${msg} ${msg.endsWith('?') ? forGood : ''}`.trim()),
    confirmLabel: opts.confirmLabel || verb || 'Confirm',
    cancelLabel: opts.cancelLabel || 'Cancel',
    extraLabel: opts.extraLabel,
    danger: isDestructive,
    promptLabel: opts.promptLabel,
    promptRequired: opts.promptRequired,
    promptMaxLength: opts.promptMaxLength,
  };
}

/**
 * Promise-based accessible replacement for window.confirm(). With `extraLabel` the dialog
 * has a third button, which resolves to 'extra'. With `promptLabel` it has a text box, and
 * resolves to what was typed, or null when cancelled.
 * Falls back to window.confirm() only if called outside a mounted ConfirmDialogHost
 * (e.g. isolated component unit tests).
 */
export function confirmAction(options: ConfirmOptions & { promptLabel: string }): Promise<string | null>;
export function confirmAction(messageOrOptions?: string | (ConfirmOptions & { promptLabel?: undefined }) | null): Promise<Answer>;
export function confirmAction(messageOrOptions?: string | ConfirmOptions | null): Promise<ConfirmResult> {
  const opts: ConfirmOptions = typeof messageOrOptions === 'string'
    ? { message: messageOrOptions }
    : (messageOrOptions || {});
  const msg = String(opts.message || '');
  // What comes back depends on whether there is a prompt: see AskConfirm.
  if (_hostHandler) return (_hostHandler as (options: ConfirmOptions) => Promise<ConfirmResult>)(questionOptions(opts, msg));
  if (typeof window !== 'undefined' && typeof window.confirm === 'function') {
    const agreed = window.confirm(msg);
    return Promise.resolve(opts.promptLabel ? (agreed ? '' : null) : agreed);
  }
  return Promise.resolve(false);
}
