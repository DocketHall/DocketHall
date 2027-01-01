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
import type { CSSProperties, KeyboardEvent, MouseEvent, ReactNode, RefObject } from 'react';
import { mergeProps } from 'react-aria/mergeProps';
import { Overlay } from 'react-aria/Overlay';
import { useDialog } from 'react-aria/useDialog';
import { useModalOverlay } from 'react-aria/useModalOverlay';
import { useOverlayTriggerState } from 'react-stately/useOverlayTriggerState';
import { addAnnouncer } from './announce.js';
import { focusWithin } from './a11y.js';

export interface DialogShellProps {
  onClose?: () => void;
  ariaLabelledBy?: string;
  ariaDescribedBy?: string;
  ariaLabel?: string;
  className?: string;
  style?: CSSProperties;
  /** False for a panel at the edge of the page, which a press anywhere on the page closes. */
  coversPage?: boolean;
  children?: ReactNode;
}

type ShellProps = DialogShellProps & {
  /** Given by ModalDialog: the element that its forms are in. */
  fieldsRef?: RefObject<HTMLDivElement | null>;
};

/** The longest that the two presses of a double click are apart. */
const DOUBLE_PRESS_MS = 500;

/**
 * A dialog over the page. React Aria keeps the focus inside, gives it back at the end, closes on Escape, and
 * hides the page behind from screen readers and from scrolling.
 *
 * It closes at once. Only a question uses it as it is, because what is typed there is an answer and
 * not work to lose. Everything else is a ModalDialog, which asks about changes first.
 */
export default function DialogShell(props: ShellProps) {
  return <Overlay><Shell {...props} /></Overlay>;
}

/**
 * Whoever clicks twice, or presses Enter twice, meant the button that opened the dialog. The second press lands
 * on a dialog they have not seen yet, so it neither closes it nor answers it.
 */
function useSkippedSecondPress() {
  const openedAt = useRef(0);
  useEffect(() => { openedAt.current = performance.now(); }, []);
  const justOpened = () => performance.now() - openedAt.current < DOUBLE_PRESS_MS;
  const seen = () => { openedAt.current = -Infinity; };
  const skipClick = (e: MouseEvent) => {
    if (e.detail < 2 || !justOpened()) return;
    e.preventDefault();
    e.stopPropagation();
  };
  return {
    onInputCapture: seen,
    onMouseDownCapture: skipClick,
    onClickCapture: skipClick,
    onKeyDownCapture: (e: KeyboardEvent) => {
      // Another key in between, such as Tab: whoever pressed it has seen the dialog.
      if (e.key !== 'Enter') seen();
      // A held key repeats. In a box of several lines Enter only makes a new line.
      if (e.key === 'Enter' && (e.repeat || justOpened()) && !(e.target as Element).matches('textarea')) e.preventDefault();
    },
  };
}

function Shell({
  onClose, ariaLabelledBy, ariaDescribedBy, ariaLabel, className, style, coversPage = true, children, fieldsRef,
}: ShellProps) {
  const own = useRef<HTMLDivElement>(null);
  const ref = fieldsRef || own;
  const pressStartedOnBackdrop = useRef(false);
  const close = () => onClose?.();
  const state = useOverlayTriggerState({ isOpen: true, onOpenChange: close });

  // Before React Aria looks, which would start at the dialog itself instead of its first field.
  useEffect(() => {
    if (!ref.current) return;
    addAnnouncer(ref.current);
    focusWithin(ref.current);
  }, [ref]);
  const { modalProps } = useModalOverlay({ isDismissable: !coversPage, isKeyboardDismissDisabled: !onClose }, state, ref);
  const { dialogProps } = useDialog({
    'aria-label': ariaLabel, 'aria-labelledby': ariaLabelledBy, 'aria-describedby': ariaDescribedBy,
  }, ref);
  const secondPress = useSkippedSecondPress();

  return (
    <div
      {...mergeProps(modalProps, dialogProps, secondPress)}
      ref={ref}
      aria-modal="true"
      className={className}
      style={style}
      // React passes these on to the page's form or dialog that this one was opened from.
      onSubmit={(e) => e.stopPropagation()}
      onMouseDown={(e) => {
        pressStartedOnBackdrop.current = e.target === e.currentTarget;
        // Pressing beside the card would take the focus out of the dialog.
        if (pressStartedOnBackdrop.current) e.preventDefault();
      }}
      onClick={(e) => {
        // Ignore a text selection that merely ended on the backdrop.
        if (coversPage && e.target === e.currentTarget && pressStartedOnBackdrop.current) close();
        pressStartedOnBackdrop.current = false;
      }}
    >
      {children}
    </div>
  );
}
