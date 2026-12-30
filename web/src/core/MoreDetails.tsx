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

import React, { useState } from 'react';
import type { ReactNode } from 'react';
import { errorFields } from './FormError.jsx';

interface MoreDetailsProps {
  label: ReactNode;
  /** Whether something in it is filled in or changed. It opens when that begins, and the person can still close it. */
  open?: boolean;
  /** The form's error, and the names of the fields in here. It opens for every error that blames one of them. */
  error?: unknown;
  fields?: readonly string[];
  className?: string;
  children: ReactNode;
}

/** What most people can leave alone, closed until it is asked for. */
export default function MoreDetails({ label, open = false, error, fields = [], className = 'gap-below', children }: MoreDetailsProps) {
  const [shown, setShown] = useState(open);
  const [seen, setSeen] = useState({ open, error });
  // While rendering, so that a blamed field is on the page before FormError moves the focus to it.
  if (seen.open !== open || seen.error !== error) {
    setSeen({ open, error });
    const blamed = seen.error !== error && errorFields(error).some(({ name }) => fields.includes(name));
    if (blamed || (open && !seen.open)) setShown(true);
  }
  return (
    <details className={className} open={shown} onToggle={(e) => setShown(e.currentTarget.open)}>
      <summary className="gap-below-sm">{label}</summary>
      {children}
    </details>
  );
}
