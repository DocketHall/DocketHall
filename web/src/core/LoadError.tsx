export function hasControlChars(s: string) {
  for (let i = 0; i < s.length; i++) {
    const code = s.charCodeAt(i);
    if (code < 32 || code === 127) return true;
  }
  return false;
}

/**
 * Validate a post-login `/app` redirect path using `safeHttpUrl` and an `/app`
 * path-boundary check (`^/app(?:$|[/?#])`). Returns `fallback` if invalid.
 */

import React, { useEffect, useRef } from 'react';
import type { MouseEvent, ReactNode } from 'react';
import { holdFocus } from './holdFocus.js';

/** A failed load, never to be confused with an empty list. */
interface LoadErrorProps {
  message?: ReactNode;
  onRetry?: (event: MouseEvent<HTMLButtonElement>) => unknown;
}

export default function LoadError({ message, onRetry }: LoadErrorProps) {
  const restoreFocus = useRef<null | (() => unknown)>(null);
  // Trying again removes the button, so focus moves to the heading above it.
  useEffect(() => () => { restoreFocus.current?.(); }, []);
  const retry = (e: MouseEvent<HTMLButtonElement>) => {
    restoreFocus.current = holdFocus(e.currentTarget);
    onRetry?.(e);
  };
  return (
    <div className="error-msg cluster-center gap-below" role="alert">
      <span>{message}</span>
      <button type="button" className="btn sm" onClick={retry}>Try again</button>
    </div>
  );
}
