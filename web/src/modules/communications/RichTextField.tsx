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

import { useWatch } from 'react-hook-form';
import type { FieldValues, Path, PathValue } from 'react-hook-form';
import type { ComponentPropsWithoutRef } from 'react';
import type { AppForm } from '../../core/form.js';
import RichTextEditor from '../../core/RichTextEditor.jsx';

type RichTextFieldProps<T extends FieldValues> = Omit<ComponentPropsWithoutRef<typeof RichTextEditor>, 'value' | 'onChange'> & {
  form: AppForm<T>;
  name: Path<T>;
};

/** The rich text editor as a field of a form. */
export default function RichTextField<T extends FieldValues>({ form, name, ...rest }: RichTextFieldProps<T>) {
  const value: unknown = useWatch({ control: form.control, name });
  return <RichTextEditor {...rest} value={String(value ?? '')} onChange={(next) => form.set(name, next as PathValue<T, Path<T>>)} />;
}
