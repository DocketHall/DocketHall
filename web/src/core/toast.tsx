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

import React, { createContext, useCallback, useContext, useEffect, useRef, useState } from 'react';
import type { ReactNode } from 'react';
import { announce } from './announce.js';
import { ConfirmDialogHost } from './ConfirmDialog.jsx';
import ReauthDialogHost from './ReauthDialog.jsx';
import { NOT_CONFIRMED } from './http.js';
import { URL_PUSHED_EVENT } from './router.js';

interface ToastAction {
  label: string;
  onClick: () => void;
}

/** Done; done, but look at something; or not done. The last two stay until they are closed. */
export type ToastKind = 'ok' | 'warning' | 'error';

export type ShowToast = (message: string, type?: ToastKind, action?: ToastAction | null) => void;

interface Toast {
  id: number;
  message: string;
  type: ToastKind;
  action: ToastAction | null;
  duration: number;
  /** Which of the person's actions it answered. */
  step: number;
}

const ToastContext = createContext<ShowToast>(() => {});

let nextToastId = 1;

function ToastItem({ toast, onDismiss }: { toast: Toast; onDismiss: (id: number) => void }) {
  const isError = toast.type === 'error';
  const stays = isError || toast.type === 'warning';
  const pausedRef = useRef(false);
  const remainingRef = useRef(toast.duration);
  const startRef = useRef(0);
  const timerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  const clearTimer = useCallback(() => {
    if (timerRef.current !== null) {
      clearTimeout(timerRef.current);
      timerRef.current = null;
    }
  }, []);

  const startTimer = useCallback(() => {
    clearTimer();
    if (pausedRef.current) return;
    startRef.current = Date.now();
    timerRef.current = setTimeout(() => {
      onDismiss(toast.id);
    }, Math.max(remainingRef.current, 250));
  }, [clearTimer, onDismiss, toast.id]);

  const pauseTimer = useCallback(() => {
    if (pausedRef.current) return;
    pausedRef.current = true;
    const elapsed = Date.now() - startRef.current;
    remainingRef.current = Math.max(remainingRef.current - elapsed, 1000);
    clearTimer();
  }, [clearTimer]);

  const resumeTimer = useCallback(() => {
    if (!pausedRef.current) return;
    pausedRef.current = false;
    if (!stays) startTimer();
  }, [startTimer, stays]);

  // Errors and warnings stay until dismissed: a timed message is gone before many people can read it.
  useEffect(() => {
    if (stays) return undefined;
    startTimer();
    return clearTimer;
  }, [stays, startTimer, clearTimer]);

  return (
    <div
      className={`toast ${toast.type}`}
      role={isError ? 'alert' : 'status'}
      aria-live={isError ? undefined : 'off'}
      aria-atomic="true"
      onMouseEnter={pauseTimer}
      onMouseLeave={resumeTimer}
      onFocus={pauseTimer}
      onBlur={(e) => {
        if (!e.currentTarget.contains(e.relatedTarget)) {
          resumeTimer();
        }
      }}
    >
      <span>{toast.message}</span>
      <span className="toast-actions">
        {toast.action?.label && typeof toast.action?.onClick === 'function' && (
          <button
            type="button"
            onClick={() => {
              onDismiss(toast.id);
              toast.action!.onClick(); // the button is drawn only with an action
            }}
          >
            {toast.action.label}
          </button>
        )}
        <button
          type="button"
          aria-label="Dismiss notification"
          onClick={() => onDismiss(toast.id)}
        >
          &times;
        </button>
      </span>
    </div>
  );
}

export function ToastProvider({ children }: { children?: ReactNode }) {
  const [toasts, setToasts] = useState<Toast[]>([]);

  // An error stays for the action that caused it. It goes once a later action has an answer, is another
  // attempt at a form, or leads elsewhere.
  const stepRef = useRef(0);
  const dropEarlierErrors = useCallback(() => {
    const now = stepRef.current;
    setToasts((prev) => (prev.some((t) => t.type === 'error' && t.step < now)
      ? prev.filter((t) => t.type !== 'error' || t.step >= now)
      : prev));
  }, []);
  useEffect(() => {
    const acted = () => { stepRef.current += 1; };
    const wentBack = () => { acted(); dropEarlierErrors(); };
    const moved = (e: MouseEvent) => {
      acted();
      if ((e.target as Element).closest?.('[role="tab"]')) dropEarlierErrors(); // a click's target is an element
    };
    document.addEventListener('click', moved, true);
    document.addEventListener('submit', dropEarlierErrors, true);
    window.addEventListener(URL_PUSHED_EVENT, dropEarlierErrors);
    window.addEventListener('popstate', wentBack);
    window.addEventListener('hashchange', dropEarlierErrors);
    return () => {
      document.removeEventListener('click', moved, true);
      document.removeEventListener('submit', dropEarlierErrors, true);
      window.removeEventListener(URL_PUSHED_EVENT, dropEarlierErrors);
      window.removeEventListener('popstate', wentBack);
      window.removeEventListener('hashchange', dropEarlierErrors);
    };
  }, [dropEarlierErrors]);

  const removeToast = useCallback((id: number) => {
    setToasts((prev) => prev.filter((t) => t.id !== id));
  }, []);

  const showToast = useCallback<ShowToast>((message, type = 'ok', action = null) => {
    if (message === NOT_CONFIRMED) return;
    // Errors use role="alert" on the toast; other messages go through the live region
    // that already exists, because a new region with content in it is often skipped.
    if (type !== 'error') announce(message);
    // The toast is outside any open dialog, where VoiceOver does not hear it.
    else if (document.querySelector('[aria-modal="true"]')) announce(message, { assertive: true });
    const id = nextToastId++;
    const duration = action ? 6500 : 4500;
    dropEarlierErrors();
    const step = stepRef.current;
    setToasts((prev) => [...prev, { id, message, type, action, duration, step }]);
  }, [dropEarlierErrors]);

  // Safety net: a failed request that no caller handled must never look like success.
  useEffect(() => {
    const onUnhandled = (e: PromiseRejectionEvent) => {
      const err = e.reason;
      const isNetwork = err instanceof TypeError && /fetch|network|load failed/i.test(err.message || '');
      if (err?.name !== 'ApiError' && err?.name !== 'NotConfirmed' && !isNetwork) return;
      e.preventDefault();
      showToast(isNetwork ? 'Unable to reach the server. Your change was not saved.' : err.message, 'error');
    };
    window.addEventListener('unhandledrejection', onUnhandled);
    return () => window.removeEventListener('unhandledrejection', onUnhandled);
  }, [showToast]);

  return (
    <ToastContext.Provider value={showToast}>
      {children}
      <div id="toast-container" className="toast-container">
        {toasts.map((t) => (
          <ToastItem key={t.id} toast={t} onDismiss={removeToast} />
        ))}
      </div>
      <ConfirmDialogHost />
      <ReauthDialogHost />
    </ToastContext.Provider>
  );
}

export function useToast() {
  return useContext(ToastContext);
}
