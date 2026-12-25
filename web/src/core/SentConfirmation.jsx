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

/**
 * What a form shows once it has been sent. Its heading, which has the number people need later, takes the
 * focus, so that a screen reader reads it because the person is there. A spoken message could be lost: the
 * focus is moving at the same moment. Give it the number as its `key`, so that the next one takes the focus too.
 * @param {{ heading: import('react').ReactNode, children?: import('react').ReactNode }} props
 */
export default function SentConfirmation({ heading, children }) {
  const ref = useRef(/** @type {HTMLHeadingElement | null} */ (null));
  useEffect(() => {
    // Somebody who has gone on to type somewhere stays there.
    if (!document.activeElement?.matches('input, select, textarea')) ref.current?.focus();
  }, []);
  return (
    <div className="form-success">
      <h3 ref={ref} tabIndex={-1}>{heading}</h3>
      {children}
    </div>
  );
}
