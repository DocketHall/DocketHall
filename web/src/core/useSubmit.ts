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

import { useRef, useState } from 'react';
import type { FormEvent } from 'react';

/**
 * What a form does when it is sent, once at a time. Give `busy` to its BusyButton.
 * @param send Sends the form and shows its own errors
 */
export function useSubmit<Form extends HTMLElement = HTMLFormElement>(send: (e: FormEvent<Form>) => Promise<unknown>) {
  const [busy, setBusy] = useState(false);
  const sending = useRef(false);
  const onSubmit = async (e: FormEvent<Form>) => {
    e.preventDefault();
    if (sending.current) return;
    sending.current = true;
    setBusy(true);
    try {
      await send(e);
    } finally {
      sending.current = false;
      setBusy(false);
    }
  };
  return [busy, onSubmit] as const;
}
