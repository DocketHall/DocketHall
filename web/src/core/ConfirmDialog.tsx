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
import RequiredMark from './RequiredMark.jsx';
import type { FormEvent, ReactNode } from 'react';
import DialogShell from './DialogShell.jsx';
import { setQuestionHandler } from './http.js';
import type { ServerQuestion } from './http.js';

/** What is asked. The rules are in docs/decisions/0004-one-owner-per-rule.md, "Asking before going on". */
export interface Question {
  /** The question itself, naming the record: "Delete permit PRM-12?". */
  title: string;
  /** What will happen. It says "This cannot be undone." only when that is true. */
  message: ReactNode;
  /** What is done, never "OK" or "Confirm". */
  confirmLabel: string;
  cancelLabel?: string;
  extraLabel?: string;
  /** Red: it destroys something or cannot be taken back. */
  danger?: boolean;
}

interface ConfirmOptions extends Omit<Question, 'message'> {
  message?: ReactNode;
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
  title,
  message,
  confirmLabel,
  // "Cancel" beside "Cancel Inspection" would read as the same thing.
  cancelLabel = confirmLabel.startsWith('Cancel') ? 'Go Back' : 'Cancel',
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
    <DialogShell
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
              <label htmlFor={inputId}>{promptLabel}{promptRequired && <RequiredMark />}</label>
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
    </DialogShell>
  );
}

interface Waiting { id: number; options: ConfirmOptions; resolve: (result: ConfirmResult) => void }

export function useConfirmDialog() {
  // One question at a time. One that comes while another is open waits for its turn, so that each gets its own answer.
  const [waiting, setWaiting] = useState<Waiting[]>([]);
  const lastIdRef = useRef(0);

  const ask = useCallback((options: ConfirmOptions) => {
    return new Promise<ConfirmResult>((resolve) => {
      lastIdRef.current += 1;
      const question = { id: lastIdRef.current, options, resolve };
      setWaiting((earlier) => [...earlier, question]);
    });
  }, []);

  // What comes back depends on whether there is a prompt: see AskConfirm.
  const askConfirm = ask as AskConfirm;

  const [asked] = waiting;
  const handleClose = (result: ConfirmResult) => {
    setWaiting((all) => all.filter((question) => question !== asked));
    asked.resolve(result);
  };

  const dialog = asked ? (
    <ConfirmDialog
      key={asked.id}
      open
      {...asked.options}
      onConfirm={(val) => handleClose(val)}
      onExtra={() => handleClose('extra')}
      onCancel={() => handleClose(asked.options.promptLabel ? null : false)}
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

/**
 * Ask a yes-or-no question before something that this screen alone knows about. What depends on the records, such as
 * a balance or a number of people, is asked by the server: see `ask_first.py`.
 * With `extraLabel` the dialog has a third button, which resolves to 'extra'. With `promptLabel` it has a text box, and
 * resolves to what was typed, or null when cancelled.
 * Falls back to window.confirm() only outside a mounted ConfirmDialogHost, as in the test of one component.
 */
export function confirmAction(question: Question & { promptLabel: string; promptRequired?: boolean; promptMaxLength?: number }): Promise<string | null>;
export function confirmAction(question: Question): Promise<Answer>;
export function confirmAction(question: Question & { promptLabel?: string }): Promise<ConfirmResult> {
  // What comes back depends on whether there is a prompt: see AskConfirm.
  if (_hostHandler) return (_hostHandler as (options: ConfirmOptions) => Promise<ConfirmResult>)(question);
  const agreed = window.confirm(`${question.title}\n${typeof question.message === 'string' ? question.message : ''}`);
  return Promise.resolve(question.promptLabel ? (agreed ? '' : null) : agreed);
}
