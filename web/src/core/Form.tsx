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
import type { FieldValues } from 'react-hook-form';
import FormError from './FormError.jsx';
import type { AppForm } from './form.js';

type FormProps<T extends FieldValues> = Omit<ComponentPropsWithoutRef<'form'>, 'onSubmit'> & {
  of: AppForm<T>;
  /** Ids of the controls that are not called what the API calls the field; see FormError. */
  fields?: Record<string, string>;
  /** False for a form that saves by itself, where an error must not take the person out of their typing. */
  takeFocus?: boolean;
};

/** The <form> of a `useAppForm`: sends it, and says at its top what went wrong. */
export default function Form<T extends FieldValues>({ of, fields, takeFocus, children, ...rest }: FormProps<T>) {
  const { attach, submit, error } = of;
  return (
    <form {...rest} ref={attach} onSubmit={submit}>
      <FormError error={error} fields={fields} takeFocus={takeFocus} />
      {children}
    </form>
  );
}
