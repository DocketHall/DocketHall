export function hasControlChars(s) {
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

import React from 'react';

/** A failed load, never to be confused with an empty list. */
export default function LoadError({ message, onRetry }) {
  return (
    <div className="error-msg u-display-flex u-align-items-center u-gap-0p6rem u-flex-wrap-wrap u-margin-bottom-0p75rem" role="alert">
      <span>{message}</span>
      <button type="button" className="btn sm" onClick={onRetry}>Try again</button>
    </div>
  );
}
