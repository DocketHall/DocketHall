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
import type { CSSProperties, ReactNode } from 'react';

interface ModalDialogProps {
  onClose?: () => void;
  ariaLabelledBy?: string;
  ariaDescribedBy?: string;
  ariaLabel?: string;
  className?: string;
  style?: CSSProperties;
  children?: ReactNode;
}
import { createPortal } from 'react-dom';
import { attachDialogA11y } from './a11y.js';

/**
 * Accessible modal dialog overlay providing focus entry, Tab focus trapping,
 * Escape-to-close, focus restoration on unmount, and backdrop dismissal.
 *
 * Rendered through a portal so a dialog opened inside a page <form> is not nested in
 * it, and submit events are stopped here because React bubbles them through portals.
 */
export default function ModalDialog({
  onClose,
  ariaLabelledBy,
  ariaDescribedBy,
  ariaLabel = undefined,
  className,
  style = undefined,
  children,
}: ModalDialogProps) {
  const ref = useRef<HTMLDivElement>(null);
  const onCloseRef = useRef(onClose);
  const pressStartedOnBackdrop = useRef(false);

  useEffect(() => {
    onCloseRef.current = onClose;
  }, [onClose]);

  useEffect(() => {
    return attachDialogA11y(ref.current, () => onCloseRef.current?.());
  }, []);

  return createPortal(
    <div
      ref={ref}
      role="dialog"
      aria-modal="true"
      aria-labelledby={ariaLabelledBy}
      aria-describedby={ariaDescribedBy}
      aria-label={ariaLabel}
      className={className}
      style={style}
      onSubmit={(e) => e.stopPropagation()}
      onMouseDown={(e) => { pressStartedOnBackdrop.current = e.target === e.currentTarget; }}
      onClick={(e) => {
        // Ignore a text selection that merely ended on the backdrop.
        if (e.target === e.currentTarget && pressStartedOnBackdrop.current) onCloseRef.current?.();
        pressStartedOnBackdrop.current = false;
      }}
    >
      {children}
    </div>,
    document.body,
  );
}
