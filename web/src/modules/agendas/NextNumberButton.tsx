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
import { api } from '../../core/api.js';
import BusyButton from '../../core/BusyButton.jsx';
import type { NextNumberOut } from '../../core/apiTypes/index.js';

interface NextNumberButtonProps {
  kind: 'ordinance' | 'resolution';
  /** The day of the meeting, whose year the number gets. Without one it is this year. */
  day?: string | null;
  onNumber: (number: string) => void;
  onError: (error: unknown) => void;
}

/** Fills in the number after the last one the city used. */
export default function NextNumberButton({ kind, day, onNumber, onError }: NextNumberButtonProps) {
  const [busy, setBusy] = useState(false);

  async function ask() {
    setBusy(true);
    onError(null);
    try {
      const year = day ? `&year=${day.slice(0, 4)}` : '';
      onNumber((await api<NextNumberOut>(`/api/agendas/next-number?kind=${kind}${year}`)).number);
    } catch (error) {
      onError(error);
    } finally {
      setBusy(false);
    }
  }

  return <BusyButton className="btn sm" busy={busy} onClick={ask}>Use Next Number</BusyButton>;
}
