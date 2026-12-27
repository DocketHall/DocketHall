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

import React, { useEffect, useRef } from 'react';
import type { MouseEvent, ReactNode } from 'react';
import BusyButton from './BusyButton.jsx';
import { holdFocus } from './holdFocus.js';

interface LoadErrorProps {
  /** What was asked for, as in "Programs". Leave it out where the message says so itself. */
  what?: string;
  message?: ReactNode;
  busy?: boolean;
  onRetry?: (event: MouseEvent<HTMLButtonElement>) => unknown;
  /** What this means for the person, after the reason. */
  children?: ReactNode;
}

/** "Programs could not be loaded: …", and a way to try again. A failed load is never to be confused with an empty list. */
export default function LoadError({ what, message, busy = false, onRetry, children }: LoadErrorProps) {
  const restoreFocus = useRef<null | (() => unknown)>(null);
  // Trying again removes the button, so focus moves to the heading above it.
  useEffect(() => () => { restoreFocus.current?.(); }, []);
  const retry = (e: MouseEvent<HTMLButtonElement>) => {
    restoreFocus.current = holdFocus(e.currentTarget);
    onRetry?.(e);
  };
  const failed = what && `${what} could not be loaded`;
  // The reason may be the screen's own sentence, for a request that got no answer.
  const said = failed && message && !String(message).startsWith(failed) ? `${failed}: ${message}` : message || `${failed}.`;
  return (
    <div className="error-msg cluster-center gap-below" role="alert">
      <span>{said}{children && <> {children}</>}</span>
      <BusyButton className="btn sm" busy={busy} onClick={retry}>Try Again</BusyButton>
    </div>
  );
}
