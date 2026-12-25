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

import React, { useRef, useState } from 'react';
import type { ComponentPropsWithoutRef, ReactNode } from 'react';

type SelectThenApplyProps = {
  label: string;
  action: string;
  value?: string;
  showLabel?: boolean;
  onApply: (picked: string, select: HTMLSelectElement | null) => unknown;
  children: ReactNode;
} & Omit<ComponentPropsWithoutRef<'select'>, 'onChange' | 'value'>;

/**
 * A menu that acts only when its button is pressed. Arrow keys change a closed menu one choice
 * at a time in some browsers, so acting on the change itself would act on the first one (WCAG 3.2.2).
 *
 * `label` names the menu for screen readers and `action` is the button's words. `showLabel` also puts the label
 * beside the menu, for a place where nothing else says what it is.
 */
export default function SelectThenApply({ label, action, value = '', showLabel = false, onApply, children, ...rest }: SelectThenApplyProps) {
  const [picked, setPicked] = useState(value);
  const [from, setFrom] = useState(value);
  if (from !== value) { setFrom(value); setPicked(value); }  // it was changed somewhere else
  const selectRef = useRef<HTMLSelectElement>(null);

  const menu = (
    <select {...rest} ref={selectRef} aria-label={showLabel ? undefined : label} value={picked} onChange={(e) => setPicked(e.target.value)}>
      {children}
    </select>
  );

  return (
    <>
      {showLabel ? <label className="cluster-center">{label} {menu}</label> : menu}
      {picked !== value && (
        <button
          type="button"
          className="btn sm primary"
          aria-label={`${action}: ${label}`}
          onClick={async () => {
            await onApply(picked, selectRef.current);
            selectRef.current?.focus();  // the button is about to go
            setPicked(value);
          }}
        >
          {action}
        </button>
      )}
    </>
  );
}
