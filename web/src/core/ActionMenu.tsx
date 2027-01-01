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

import React, { useId, useRef, useState } from 'react';
import type { Key, ReactNode } from 'react';
import { flushSync } from 'react-dom';
import { Button, Menu, MenuItem, Popover } from 'react-aria-components';
import { useRowFocus } from './holdFocus.js';

/** What a choice is told about the control pressed. */
export interface MenuPress {
  currentTarget: HTMLButtonElement | null;
  preventDefault: () => void;
  stopPropagation: () => void;
}

export interface ActionMenuItem {
  key?: Key | null;
  label: ReactNode;
  ariaLabel?: string;
  href?: string;
  target?: string;
  rel?: string;
  download?: string | boolean;
  // Written as a method so that a handler taking a mouse event is accepted too.
  onClick?(press: MenuPress): void;
  disabled?: boolean;
  danger?: boolean;
  hidden?: boolean;
}

interface ActionMenuProps {
  items?: (ActionMenuItem | false | null | undefined)[];
  label?: string;
  focusGroup?: string;
}

/** The words of an item, for whoever types the first letters of one. */
const wordsOf = ({ label, ariaLabel }: ActionMenuItem) => ariaLabel || (typeof label === 'string' ? label : '');

/** Where the focus goes as the menu opens: to an item, or for a mouse to the menu itself. */
type Start = 'first' | 'last' | true;

/**
 * The "⋯" button of a row or a card, and the menu of what else can be done there.
 *
 * Without the library's MenuTrigger, which opens as soon as the mouse button goes down: whoever presses the wrong
 * button must be able to slide off it and let go (WCAG 2.5.2).
 */
export default function ActionMenu({ items = [], label = 'More actions', focusGroup }: ActionMenuProps) {
  const [open, setOpen] = useState(false);
  const [start, setStart] = useState<Start>('first');
  const menuId = useId();
  const btnRef = useRef<HTMLButtonElement>(null);
  const anchorRef = useRef<HTMLDivElement>(null);
  useRowFocus(anchorRef, '.action-menu-anchor');
  const shown = items.filter((it): it is ActionMenuItem => Boolean(it) && !(it as ActionMenuItem).hidden);
  if (shown.length === 0) return null;

  const openAt = (where: Start) => {
    btnRef.current?.focus(); // Safari leaves the focus where it was, and the menu gives it back to where it was
    setStart(where);
    setOpen(true);
  };

  const choose = (it: ActionMenuItem) => {
    // Closed first, so that a dialog it opens gives the focus back to the button.
    flushSync(() => setOpen(false));
    btnRef.current?.focus();
    // The button stands in for the control pressed, which is now gone.
    it.onClick?.({ currentTarget: btnRef.current, preventDefault() {}, stopPropagation() {} });
  };

  return (
    <div ref={anchorRef} className="action-menu-anchor">
      <Button
        ref={btnRef}
        className="btn sm"
        aria-label={label}
        aria-haspopup="menu"
        aria-expanded={open}
        aria-controls={open ? menuId : undefined}
        data-focus-group={focusGroup}
        onPress={(e) => openAt(e.pointerType === 'mouse' ? true : 'first')}
        onKeyDown={(e) => {
          if (e.key !== 'ArrowDown' && e.key !== 'ArrowUp') return;
          e.preventDefault(); // the page would scroll
          openAt(e.key === 'ArrowUp' ? 'last' : 'first');
        }}
      >
        <span aria-hidden="true">⋯</span>
      </Button>
      <Popover
        triggerRef={btnRef}
        isOpen={open}
        onOpenChange={setOpen}
        aria-label={label}
        placement="bottom end"
        offset={4}
        containerPadding={8}
        className="action-menu"
      >
        <Menu id={menuId} aria-label={label} autoFocus={start} onClose={() => setOpen(false)}>
          {shown.map((it, idx) => (
            <MenuItem
              // With the place: entries from two groups may have the same key.
              key={`${it.key}-${idx}`}
              id={`${it.key}-${idx}`}
              textValue={wordsOf(it)}
              aria-label={it.ariaLabel}
              className={`menu-item${it.danger ? ' danger' : ''}`}
              isDisabled={Boolean(it.disabled)}
              href={it.href}
              target={it.target}
              rel={it.rel}
              download={it.download}
              onAction={() => choose(it)}
            >
              {it.label}
            </MenuItem>
          ))}
        </Menu>
      </Popover>
    </div>
  );
}
