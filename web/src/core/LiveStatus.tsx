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


import React, { useEffect, useState } from 'react';
import type { CSSProperties, ReactNode } from 'react';

interface LiveStatusProps {
  children?: ReactNode;
  className?: string;
  style?: CSSProperties;
  id?: string;
}

/**
 * A status message that screen readers announce (WCAG 4.1.3). They skip a live region that
 * arrives with its text already in it, so the region is drawn empty and the text follows.
 * Leave it mounted with no children while there is nothing to say; `className` and `style`
 * apply to the message, so an empty region takes no room.
 */
export default function LiveStatus({ children, className, style, id }: LiveStatusProps) {
  const [mounted, setMounted] = useState(false);
  useEffect(() => { setMounted(true); }, []);
  const empty = children === null || children === undefined || children === false || children === '';
  return (
    <div role="status" id={id}>
      {mounted && !empty && <div className={className} style={style}>{children}</div>}
    </div>
  );
}
