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


import { useState } from 'react';
import type { ApiError } from '../../../core/api.js';

export type SaveStatus = ReturnType<typeof useSaveStatus>;

/** Whether the editor is busy, and what the last save or PDF read had to say. */
export function useSaveStatus() {
  const [changeSummary, setChangeSummary] = useState('');
  const [emailSubscribers, setEmailSubscribers] = useState(true);
  const [busy, setBusy] = useState(false);
  const [saveErr, setSaveErr] = useState<{ message: string; stale: boolean } | null>(null);
  const [fieldError, setFieldError] = useState<unknown>(null);
  const [notices, setNotices] = useState<string[]>([]);
  const [saveWarnings, setSaveWarnings] = useState<string[]>([]);

  const showFailure = (err: unknown) => {
    // api() rejects with an ApiError; anything else has no status.
    const failure = err as ApiError | undefined;
    if (failure?.status === 409) {
      setSaveErr({ message: failure.message, stale: /after you opened it/i.test(failure.message) });
    } else {
      setFieldError(err);
    }
  };

  return {
    changeSummary, setChangeSummary, emailSubscribers, setEmailSubscribers, busy, setBusy, saveErr, setSaveErr, fieldError, setFieldError,
    notices, setNotices, saveWarnings, setSaveWarnings, showFailure,
  };
}
