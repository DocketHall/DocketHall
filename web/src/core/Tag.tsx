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
import type { ComponentPropsWithoutRef } from 'react';

/** Good, for information, needs a look, wrong, or nothing special. */
export type Tone = 'ok' | 'info' | 'warn' | 'danger' | 'neutral';

interface TagProps extends Omit<ComponentPropsWithoutRef<'span'>, 'style'> {
  tone?: Tone;
  /** A document's type, such as PDF, which has its own color. */
  fileType?: string | null;
}

/** A small label beside something: a category, a count, a warning. The status of a record is a StatusBadge. */
export default function Tag({ tone = 'neutral', fileType, className = '', ...rest }: TagProps) {
  return <span className={`badge ${fileType?.toLowerCase() ?? tone} ${className}`.trim()} {...rest} />;
}
