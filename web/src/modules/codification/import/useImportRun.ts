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
import type { ImportPreview, ImportSummary } from '../types.js';

export interface ProgressInfo { label: string; done: number; total: number }

/** Sections that are not saved yet. `batches` are the uploads behind them, or null when they came from web addresses. */
export interface Preview { tree: ImportPreview; batches: File[][] | null }

export type ImportRun = ReturnType<typeof useImportRun>;

/** What an import is doing and what it has produced, shared by every import method. */
export function useImportRun() {
  const [preview, setPreview] = useState<Preview | null>(null);
  const [busy, setBusy] = useState(false);
  const [progress, setProgress] = useState<ProgressInfo | null>(null);
  const [summary, setSummary] = useState<ImportSummary | null>(null);
  const [error, setError] = useState<unknown>(null);

  /** Do one import, or a step of it, and say what went wrong. */
  const perform = async (work: () => Promise<unknown>) => {
    setBusy(true);
    setError(null);
    try {
      await work();
    } catch (err) {
      setError(err);
    } finally {
      setProgress(null);
      setBusy(false);
    }
  };

  return { preview, setPreview, busy, progress, setProgress, summary, setSummary, error, setError, perform };
}
