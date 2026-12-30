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

import React from 'react';
import type { ReactNode } from 'react';

interface MoreDetailsProps {
  label: ReactNode;
  /** Open from the start, or once something in it needs attention. The person can still close it. */
  open?: boolean;
  className?: string;
  children: ReactNode;
}

/** What most people can leave alone, closed until it is asked for. */
export default function MoreDetails({ label, open = false, className = 'gap-above-sm', children }: MoreDetailsProps) {
  return (
    <details className={className} open={open}>
      <summary className="disclosure text-link">{label}</summary>
      {children}
    </details>
  );
}
