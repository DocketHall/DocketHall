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

/**
 * "(required)" after a label: the one way to say it, in words, so that no form has to explain a sign. Screen readers
 * already announce a control's `required`. For a group of checkboxes, which has no such attribute, say `spoken`.
 */
export default function RequiredMark({ spoken = false }: { spoken?: boolean }) {
  return <span aria-hidden={!spoken || undefined} className="required-mark"> (required)</span>;
}
