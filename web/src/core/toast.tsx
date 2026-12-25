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

interface ToastAction {
  label: string;
  onClick: () => void;
}

export type ShowToast = (message: string, type?: string | boolean, action?: ToastAction | null) => void;

interface Toast {
  id: number;
  message: string;
  type: string | boolean;
  action: ToastAction | null;
  duration: number;
}

const ToastContext = createContext<ShowToast>(() => {});

let nextToastId = 1;

function ToastItem({ toast, onDismiss }: { toast: Toast; onDismiss: (id: number) => void }) {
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
    if (toast.type !== 'error') startTimer();
  }, [startTimer, toast.type]);

  const isError = toast.type === 'error';

  // Errors stay until dismissed: a timed message is gone before many people can read it.
  useEffect(() => {
    if (isError) return undefined;
    startTimer();
    return clearTimer;
  }, [isError, startTimer, clearTimer]);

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

  const removeToast = useCallback((id: number) => {
    setToasts((prev) => prev.filter((t) => t.id !== id));
  }, []);

  const showToast = useCallback<ShowToast>((message, type = 'info', action = null) => {
    // Errors use role="alert" on the toast; other messages go through the live region
    // that already exists, because a new region with content in it is often skipped.
    if (type !== 'error') announce(message);
    // The toast is outside any open dialog, where VoiceOver does not hear it.
    else if (document.querySelector('[aria-modal="true"]')) announce(message, { assertive: true });
    const id = nextToastId++;
    const duration = action ? 6500 : 4500;
    setToasts((prev) => [...prev, { id, message, type, action, duration }]);
  }, []);

  // Safety net: a failed request that no caller handled must never look like success.
  useEffect(() => {
    const onUnhandled = (e: PromiseRejectionEvent) => {
      const err = e.reason;
      const isNetwork = err instanceof TypeError && /fetch|network|load failed/i.test(err.message || '');
      if (err?.name !== 'ApiError' && !isNetwork) return;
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
